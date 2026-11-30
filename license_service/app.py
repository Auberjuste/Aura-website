import base64
import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import time
import uuid
from pathlib import Path
from urllib.parse import urlparse

import stripe
import click
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from flask import Flask, jsonify, request
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from sqlalchemy import Column, Integer, String, create_engine, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import declarative_base, sessionmaker
from werkzeug.middleware.proxy_fix import ProxyFix
from license_service.launch import LaunchBlocked, validate_launch

Base = declarative_base()
LEASE_SECONDS = 3 * 86400
# Stripe receipts are not the complete customer contract. Keep orders closed
# until the versioned, retainable customer-copy workflow is actually implemented.
CONTRACT_COPY_DELIVERY_IMPLEMENTED = False
logger = logging.getLogger(__name__)


class Order(Base):
    __tablename__ = "license_orders"
    id = Column(String(36), primary_key=True)
    receipt_hash = Column(String(64), nullable=False)
    session_id = Column(String(255), unique=True)
    payment_id = Column(String(255), unique=True)
    key_hash = Column(String(64), unique=True)
    state = Column(String(20), nullable=False, default="pending")
    device = Column(String(69))
    customer = Column(String(200))


class Event(Base):
    __tablename__ = "license_events"
    id = Column(String(255), primary_key=True)
    received_at = Column(Integer, nullable=False)


class Acceptance(Base):
    __tablename__ = "license_acceptances"
    order_id = Column(String(36), primary_key=True)
    accepted_at = Column(Integer, nullable=False)
    language = Column(String(2), nullable=False)
    documents = Column(String(4096), nullable=False)


class Revocation(Base):
    __tablename__ = "license_revocations"
    payment_id = Column(String(255), primary_key=True)


def digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")


def create_app(config=None):
    app = Flask(__name__)
    app.config.update(
        DATABASE_URL=os.getenv("AURA_DATABASE_URL", ""),
        SITE_URL=os.getenv("AURA_SITE_URL", ""),
        STRIPE_SECRET_KEY=os.getenv("AURA_STRIPE_SECRET_KEY", ""),
        STRIPE_WEBHOOK_SECRET=os.getenv("AURA_STRIPE_WEBHOOK_SECRET", ""),
        STRIPE_PRICE_ID=os.getenv("AURA_STRIPE_PRICE_ID", ""),
        ISSUANCE_SECRET=os.getenv("AURA_ISSUANCE_SECRET", ""),
        SIGNING_KEY_PATH=os.getenv("AURA_SIGNING_KEY_PATH", ""),
        SIGNING_KEY_PASSWORD=os.getenv("AURA_SIGNING_KEY_PASSWORD", ""),
        RATE_STORAGE=os.getenv("AURA_RATE_STORAGE", ""),
        SALES_ENABLED=os.getenv("AURA_SALES_ENABLED", "false").lower() == "true",
        LAUNCH_FILE=os.getenv("AURA_LAUNCH_FILE", ""),
        ADMIN_API_TOKEN=os.getenv("AURA_ADMIN_API_TOKEN", ""),
        MAX_CONTENT_LENGTH=65536,
    )
    if config:
        app.config.update(config)
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1)
    for field in ("DATABASE_URL", "SITE_URL", "STRIPE_SECRET_KEY", "STRIPE_WEBHOOK_SECRET",
                  "STRIPE_PRICE_ID", "ISSUANCE_SECRET", "SIGNING_KEY_PATH",
                  "SIGNING_KEY_PASSWORD", "RATE_STORAGE"):
        if not app.config[field]:
            raise ValueError(f"Configuration manquante : {field}")
    site = urlparse(app.config["SITE_URL"])
    if site.scheme != "https" or not site.netloc or site.query or site.fragment or site.path not in ("", "/"):
        raise ValueError("SITE_URL doit etre une origine HTTPS sans chemin.")
    if len(app.config["ISSUANCE_SECRET"]) < 43:
        raise ValueError("ISSUANCE_SECRET doit contenir au moins 32 octets aleatoires encodes en base64.")
    if not app.testing and not app.config["DATABASE_URL"].startswith("postgresql"):
        raise ValueError("PostgreSQL est requis en production.")
    if not app.testing and not app.config["RATE_STORAGE"].startswith(("redis://", "rediss://")):
        raise ValueError("Redis est requis pour les limites partagees entre processus.")
    private = serialization.load_pem_private_key(
        Path(app.config["SIGNING_KEY_PATH"]).read_bytes(),
        password=app.config["SIGNING_KEY_PASSWORD"].encode("utf-8"),
    )
    if not isinstance(private, Ed25519PrivateKey):
        raise ValueError("Cle de signature Ed25519 requise.")
    public = private.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    key_id = hashlib.sha256(public).hexdigest()
    engine = create_engine(app.config["DATABASE_URL"], pool_pre_ping=True)
    sessions = sessionmaker(engine, expire_on_commit=False)
    app.extensions["license_sessions"] = sessions
    app.extensions["license_engine"] = engine
    limiter = Limiter(get_remote_address, app=app, storage_uri=app.config["RATE_STORAGE"],
                      default_limits=["120 per minute"])
    app.extensions["aura_limiter"] = limiter
    api = stripe.StripeClient(app.config["STRIPE_SECRET_KEY"], max_network_retries=2)
    app.extensions["stripe_client"] = api

    def authorized_admin():
        token = app.config["ADMIN_API_TOKEN"]
        supplied = request.headers.get("Authorization", "")
        if supplied.startswith("Bearer "):
            supplied = supplied[7:]
        if not token or len(token) < 32 or not hmac.compare_digest(supplied, token):
            return False
        return True

    def require_admin():
        if not authorized_admin():
            return jsonify(error="Acces administrateur requis."), 403

    def activation_key(order_id):
        raw = hmac.new(app.config["ISSUANCE_SECRET"].encode(), order_id.encode(), hashlib.sha256).digest()
        return "AURA-" + base64.urlsafe_b64encode(raw).decode().rstrip("=")

    def lock_payment(db, payment_id):
        if engine.dialect.name == "postgresql":
            from sqlalchemy import text
            db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:id, 0))"), {"id": payment_id})

    def body():
        value = request.get_json(silent=True)
        if not isinstance(value, dict):
            raise ValueError("Corps JSON requis.")
        return value

    @app.errorhandler(ValueError)
    def bad_input(exc):
        logger.warning("Requete de licence refusee : %s", exc)
        return jsonify(error=str(exc)), 400

    @app.errorhandler(SQLAlchemyError)
    def database_error(exc):
        logger.error("Stockage de licences indisponible (%s).", type(exc).__name__)
        return jsonify(error="Service temporairement indisponible. Reessayez plus tard."), 503

    @app.errorhandler(stripe.StripeError)
    def payment_error(exc):
        logger.error("Prestataire de paiement indisponible (%s).", type(exc).__name__)
        return jsonify(error="Verification du paiement indisponible. Reessayez plus tard."), 503

    @app.errorhandler(429)
    def too_many_requests(exc):
        return jsonify(error="Trop de tentatives. Patientez avant de recommencer."), 429

    @app.errorhandler(413)
    def payload_too_large(exc):
        return jsonify(error="Requete trop volumineuse."), 413

    @app.after_request
    def headers(response):
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @app.before_request
    def check_origin():
        if request.path in {"/api/checkout", "/api/receipt"}:
            if request.headers.get("Origin") != app.config["SITE_URL"].rstrip("/"):
                return jsonify(error="Origine non autorisee."), 403

    @app.get("/api/health")
    def health():
        with engine.connect() as connection:
            connection.execute(select(1))
        return jsonify(status="ok")

    @app.post("/api/checkout")
    @limiter.limit("5 per minute")
    def checkout():
        if not app.config["SALES_ENABLED"]:
            return jsonify(error="Les ventes ne sont pas encore ouvertes."), 503
        if not CONTRACT_COPY_DELIVERY_IMPLEMENTED:
            logger.error("Ouverture commerciale bloquee : remise du contrat complet non implementee.")
            return jsonify(error="Les ventes sont suspendues jusqu'a la mise en place de la remise du contrat complet."), 503
        try:
            launch = validate_launch(
                app.config["LAUNCH_FILE"], app.config["SITE_URL"], app.config["STRIPE_PRICE_ID"],
            )
        except LaunchBlocked as exc:
            logger.error("Ouverture commerciale bloquee : %s", exc)
            return jsonify(error="Ventes suspendues : les prerequisites de commercialisation ne sont pas valides."), 503
        data = body()
        if data.get("accept_terms") is not True:
            raise ValueError("L'acceptation des conditions de vente est requise.")
        if data.get("language") != "fr":
            raise ValueError("Le parcours de vente en anglais n'est pas ouvert : consultez d'abord le contrat français.")
        order_id, receipt = str(uuid.uuid4()), secrets.token_urlsafe(32)
        with sessions.begin() as db:
            db.add(Order(id=order_id, receipt_hash=digest(receipt)))
            db.add(Acceptance(
                order_id=order_id, accepted_at=int(time.time()), language=data["language"],
                documents=json.dumps(launch["documents"], sort_keys=True),
            ))
        origin = app.config["SITE_URL"].rstrip("/")
        checkout_session = api.v1.checkout.sessions.create(
            params={
                "mode": "payment",
                "automatic_tax": {"enabled": True},
                "billing_address_collection": "required",
                "invoice_creation": {"enabled": True},
                "consent_collection": {"terms_of_service": "required"},
                "locale": "fr",
                "custom_text": {"submit": {"message":
                    "Canada seulement / Canada only. Un poste, renouvellement manuel sous 72 h. "
                    "One device; manual renewal within 72 hours. Proprietary software terms apply; third-party licenses remain separate."}},
                "line_items": [{"price": app.config["STRIPE_PRICE_ID"], "quantity": 1}],
                "success_url": origin + "/activate.html?payment=return",
                "cancel_url": origin + "/activate.html?payment=cancel",
                "client_reference_id": order_id,
                "metadata": {"aura_order": order_id, "terms_version": launch["documents"]["terms"]["version"]},
            },
            options={"idempotency_key": "aura-order-" + order_id},
        )
        with sessions.begin() as db:
            db.get(Order, order_id).session_id = checkout_session.id
        return jsonify(url=checkout_session.url, order_id=order_id, receipt=receipt)

    @app.post("/api/stripe/webhook")
    @limiter.exempt
    def webhook():
        try:
            event = stripe.Webhook.construct_event(
                request.get_data(), request.headers.get("Stripe-Signature", ""),
                app.config["STRIPE_WEBHOOK_SECRET"],
            )
        except (ValueError, stripe.SignatureVerificationError):
            logger.warning("Webhook Stripe : signature ou contenu invalide.")
            return jsonify(error="Signature invalide."), 400
        obj = event["data"]["object"]
        with sessions.begin() as db:
            # Lock the affected order before deduplicating concurrent deliveries.
            if event["type"] in {"checkout.session.completed", "checkout.session.async_payment_succeeded"}:
                payment_id = obj.get("payment_intent")
                if obj.get("payment_status") == "paid":
                    if not isinstance(payment_id, str) or not payment_id.startswith("pi_"):
                        raise ValueError("Paiement Stripe absent.")
                    lock_payment(db, payment_id)
                order = db.scalar(select(Order).where(Order.session_id == obj["id"]).with_for_update())
                if order is None:
                    # Stripe can notify before checkout() records the session ID.
                    logger.warning("Webhook : commande non encore associee.")
                    return jsonify(error="Commande non associee ; nouvelle livraison requise."), 503
                if db.get(Event, event["id"]):
                    return jsonify(received=True)
                if obj.get("payment_status") == "paid":
                    if obj.get("client_reference_id") != order.id or obj.get("mode") != "payment":
                        raise ValueError("Commande Stripe incoherente.")
                    items = api.v1.checkout.sessions.line_items.list(obj["id"], params={"limit": 2})
                    if (len(items.data) != 1 or items.data[0].price.id != app.config["STRIPE_PRICE_ID"]
                            or items.data[0].quantity != 1):
                        raise ValueError("Produit Stripe incoherent.")
                    order.payment_id = payment_id
                    if db.get(Revocation, payment_id) or order.state == "revoked":
                        order.state = "revoked"
                    else:
                        order.state = "paid"
                        order.key_hash = digest(activation_key(order.id))
                        details = obj.get("customer_details") or {}
                        order.customer = str(details.get("name") or "Client Aura")[:200]
            elif event["type"] in {"charge.refunded", "charge.dispute.created"}:
                payment_id = obj.get("payment_intent")
                if not isinstance(payment_id, str) or not payment_id.startswith("pi_"):
                    raise ValueError("Paiement du remboursement absent.")
                lock_payment(db, payment_id)
                order = db.scalar(select(Order).where(Order.payment_id == payment_id).with_for_update())
                if db.get(Event, event["id"]):
                    return jsonify(received=True)
                if not db.get(Revocation, payment_id):
                    db.add(Revocation(payment_id=payment_id))
                if order:
                    order.state = "revoked"
            else:
                return jsonify(received=True)
            db.add(Event(id=event["id"], received_at=int(time.time())))
        return jsonify(received=True)

    @app.post("/api/receipt")
    @limiter.limit("20 per minute")
    def receipt():
        data = body()
        order_id, token = data.get("order_id"), data.get("receipt")
        if not isinstance(order_id, str) or not isinstance(token, str) or len(token) > 100:
            raise ValueError("Recu invalide.")
        with sessions() as db:
            order = db.get(Order, order_id)
            if not order or not hmac.compare_digest(order.receipt_hash, digest(token)):
                return jsonify(error="Recu invalide."), 403
            if order.state != "paid":
                return jsonify(state=order.state), 202 if order.state == "pending" else 403
            key = activation_key(order.id)
            if not hmac.compare_digest(order.key_hash or "", digest(key)):
                logger.error("Secret d'emission incompatible avec une commande existante.")
                return jsonify(error="Restitution de cle indisponible. Contactez l'editeur."), 503
            return jsonify(state="paid", activation_key=key)

    @app.post("/api/activate")
    @app.post("/api/reactivate")
    @limiter.limit("10 per minute")
    def activate():
        data = body()
        key, device = data.get("key"), data.get("device")
        if not isinstance(key, str) or not re.fullmatch(r"AURA-[A-Za-z0-9_-]{43}", key):
            raise ValueError("Cle d'activation invalide.")
        if not isinstance(device, str) or not re.fullmatch(r"AURA-[A-F0-9]{64}", device):
            raise ValueError("Code de poste invalide.")
        with sessions.begin() as db:
            order = db.scalar(select(Order).where(Order.key_hash == digest(key)).with_for_update())
            if not order or order.state != "paid":
                return jsonify(error="Licence inconnue ou revoquee."), 403
            if order.device and order.device != device:
                return jsonify(error="Cette cle est deja liee a un autre poste. Contactez l'editeur."), 409
            order.device = device
            now = int(time.time())
            payload = {
                "version": 2, "product": "aura-desktop", "license_id": order.id,
                "key_id": key_id, "customer": order.customer, "device": device,
                "issued_at": now, "expires_at": now + LEASE_SECONDS,
            }
            return jsonify(
                payload=payload,
                signature=base64.b64encode(private.sign(canonical(payload))).decode("ascii"),
            )

    @app.get("/api/admin/dashboard")
    def admin_dashboard():
        denied = require_admin()
        if denied:
            return denied
        with sessions() as db:
            orders = db.scalars(select(Order).order_by(Order.id)).all()
            return jsonify({
                "totals": {
                    "orders": len(orders),
                    "paid": sum(order.state == "paid" for order in orders),
                    "pending": sum(order.state == "pending" for order in orders),
                    "revoked": sum(order.state == "revoked" for order in orders),
                    "activated": sum(bool(order.device) for order in orders),
                },
                "clients": [{
                    "id": order.id,
                    "customer": order.customer,
                    "state": order.state,
                    "device": order.device,
                } for order in orders],
            })

    @app.post("/api/admin/licenses/<order_id>/<action>")
    def admin_license_action(order_id, action):
        denied = require_admin()
        if denied:
            return denied
        if action not in {"reset-device", "revoke", "reactivate"}:
            raise ValueError("Action administrateur invalide.")
        if not re.fullmatch(r"[A-Za-z0-9-]{36}", order_id):
            raise ValueError("Commande invalide.")
        with sessions.begin() as db:
            order = db.scalar(select(Order).where(Order.id == order_id).with_for_update())
            if not order:
                raise ValueError("Commande inconnue.")
            if action == "reactivate":
                action = "reset-device"
            if action == "reset-device":
                if order.state != "paid":
                    raise ValueError("Cette commande ne peut pas etre reactiver.")
                order.device = None
            else:
                order.state = "revoked"
        return jsonify(id=order_id, action=action, state=order.state)

    @app.cli.command("init-db")
    def init_db():
        Base.metadata.create_all(engine)
        print("Tables du service de licences initialisees.")

    @app.cli.command("check-launch")
    def check_launch():
        try:
            validate_launch(app.config["LAUNCH_FILE"], app.config["SITE_URL"], app.config["STRIPE_PRICE_ID"])
        except LaunchBlocked as exc:
            raise click.ClickException(str(exc)) from exc
        print("Dossier technique coherent. Ceci n'est pas un avis juridique ni un certificat de conformite.")

    @app.cli.command("manage-license")
    @click.option("--order-id", required=True)
    @click.option("--action", type=click.Choice(["show-key", "revoke", "reset-device"]), required=True)
    def manage_license(order_id, action):
        with sessions.begin() as db:
            order = db.scalar(select(Order).where(Order.id == order_id).with_for_update())
            if not order:
                raise click.ClickException("Commande inconnue.")
            if action == "revoke":
                order.state = "revoked"
                print("Licence revoquee. Les baux deja emis expirent sous trois jours.")
            elif order.state != "paid":
                raise click.ClickException("Cette commande n'est pas payee ou sa licence est revoquee.")
            elif action == "reset-device":
                order.device = None
                print("Poste libere. Un ancien bail peut rester valide trois jours.")
            else:
                key = activation_key(order.id)
                if not hmac.compare_digest(order.key_hash or "", digest(key)):
                    raise click.ClickException("Secret d'emission incompatible avec cette commande.")
                print(key)

    return app
