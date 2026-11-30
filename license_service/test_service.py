import base64
import hashlib
import hmac
import json
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from license_service import app as service_app
from license_service.app import (
    Acceptance, Base, Event, Order, Revocation, create_app, canonical,
)
from license_service.launch import DOCUMENTS, REVIEWS, ROOT, LaunchBlocked, validate_launch

ORIGIN = "https://aura.example"
DEVICE = "AURA-" + "A" * 64


class ServiceTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.private = Ed25519PrivateKey.generate()
        key = self.root / "private.pem"
        key.write_bytes(self.private.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
            serialization.BestAvailableEncryption(b"test-only-encrypted-password"),
        ))
        self.launch_file = self.root / "launch.json"
        self.launch = {
            "schema": 1, "site_url": ORIGIN, "stripe_price_id": "price_test",
            "country": "CA",
            "regions": ["AB", "BC", "MB", "NB", "NL", "NS", "NT", "NU", "ON", "PE", "QC", "SK", "YT"],
            "approved_by": "Test fixture only", "approved_at": "2026-10-26",
            "offer_reference": "Test fixture; no legal approval",
            "documents": {
                name: {"version": "test-v1", "sha256": hashlib.sha256((ROOT / path).read_bytes()).hexdigest()}
                for name, path in DOCUMENTS.items()
            },
            "reviews": {name: {"approved": True, "evidence": "Test fixture only"} for name in REVIEWS},
        }
        self.launch_file.write_text(json.dumps(self.launch), encoding="utf-8")
        self.app = create_app({
            "TESTING": True, "DATABASE_URL": "sqlite:///" + str(self.root / "test.db"),
            "SITE_URL": ORIGIN, "STRIPE_SECRET_KEY": "sk_test_not_a_real_key",
            "STRIPE_WEBHOOK_SECRET": "whsec_test_only",
            "STRIPE_PRICE_ID": "price_test", "ISSUANCE_SECRET": "test-only-" + "x" * 50,
            "SIGNING_KEY_PATH": str(key), "SIGNING_KEY_PASSWORD": "test-only-encrypted-password",
            "RATE_STORAGE": "memory://",
            "SALES_ENABLED": True,
            "LAUNCH_FILE": str(self.launch_file),
            "ADMIN_API_TOKEN": "test-admin-token-" + "x" * 32,
        })
        delivery_patch = patch.object(service_app, "CONTRACT_COPY_DELIVERY_IMPLEMENTED", True)
        delivery_patch.start()
        self.addCleanup(delivery_patch.stop)
        self.engine = self.app.extensions["license_engine"]
        self.addCleanup(self.engine.dispose)
        Base.metadata.create_all(self.engine)
        self.db = self.app.extensions["license_sessions"]
        self.stripe = self.app.extensions["stripe_client"]
        self.client = self.app.test_client()
        self.checkout_api = self.stripe.v1.checkout.sessions
        self.checkout_create = patch.object(self.checkout_api, "create", return_value=SimpleNamespace(
            id="cs_test", url="https://checkout.stripe.com/c/pay/test",
        ))
        self.checkout_create.start()
        self.addCleanup(self.checkout_create.stop)
        self.line_items = patch.object(self.checkout_api.line_items, "list", return_value=SimpleNamespace(
            data=[SimpleNamespace(price=SimpleNamespace(id="price_test"), quantity=1)],
        ))
        self.line_items.start()
        self.addCleanup(self.line_items.stop)

    def purchase(self):
        response = self.client.post("/api/checkout", json={"accept_terms": True, "language": "fr"},
                                    headers={"Origin": ORIGIN})
        self.assertEqual(response.status_code, 200, response.json)
        self.receipt = {k: response.json[k] for k in ("order_id", "receipt")}
        return self.receipt

    def notify(self, event):
        raw = json.dumps(event).encode()
        timestamp = int(time.time())
        signature = hmac.new(b"whsec_test_only", str(timestamp).encode() + b"." + raw, hashlib.sha256).hexdigest()
        return self.client.post("/api/stripe/webhook", data=raw,
                                headers={"Stripe-Signature": f"t={timestamp},v1={signature}"})

    def paid_event(self, event_id="evt_paid", status="paid"):
        return {
            "id": event_id, "object": "event", "type": "checkout.session.completed",
            "data": {"object": {
                "id": "cs_test", "object": "checkout.session", "mode": "payment",
                "client_reference_id": self.receipt["order_id"], "payment_status": status,
                "payment_intent": "pi_test", "customer_details": {"name": "Test Customer"},
            }},
        }

    def paid_key(self):
        self.purchase()
        response = self.notify(self.paid_event())
        self.assertEqual(response.status_code, 200, response.json)
        response = self.client.post("/api/receipt", json=self.receipt, headers={"Origin": ORIGIN})
        self.assertEqual(response.status_code, 200)
        self.key = response.json["activation_key"]
        return self.key

    def activate(self, device=DEVICE):
        return self.client.post("/api/activate", json={"key": self.key, "device": device})

    def test_only_signed_paid_webhook_delivers_key(self):
        self.purchase()
        response = self.client.post("/api/receipt", json=self.receipt, headers={"Origin": ORIGIN})
        self.assertEqual(response.status_code, 202)
        self.assertNotIn("activation_key", response.json)
        self.assertEqual(self.client.post("/api/stripe/webhook", data=b"{}").status_code, 400)
        self.assertEqual(self.notify(self.paid_event(status="unpaid")).status_code, 200)
        self.assertEqual(self.notify(self.paid_event("evt_async")).status_code, 200)
        self.assertEqual(self.client.post("/api/receipt", json=self.receipt, headers={"Origin": ORIGIN}).status_code, 200)

    def test_webhook_replay_is_idempotent(self):
        key = self.paid_key()
        self.assertEqual(self.notify(self.paid_event()).status_code, 200)
        response = self.client.post("/api/receipt", json=self.receipt, headers={"Origin": ORIGIN})
        self.assertEqual(key, response.json["activation_key"])
        with self.db() as db:
            self.assertEqual(len(db.query(Event).all()), 1)

    def test_three_day_signed_lease_one_device_and_renewal(self):
        self.paid_key()
        response = self.activate()
        self.assertEqual(response.status_code, 200)
        envelope = response.json
        payload = envelope["payload"]
        self.assertEqual(payload["expires_at"] - payload["issued_at"], 3 * 86400)
        self.assertEqual(payload["version"], 2)
        self.assertEqual(payload["device"], DEVICE)
        self.private.public_key().verify(base64.b64decode(envelope["signature"]), canonical(payload))
        self.assertEqual(self.activate().status_code, 200)
        self.assertEqual(self.activate("AURA-" + "B" * 64).status_code, 409)
        with self.db() as db:
            order = db.get(Order, self.receipt["order_id"])
            self.assertEqual(order.key_hash, hashlib.sha256(self.key.encode()).hexdigest())
            self.assertNotIn(self.key, repr(order.__dict__))

    def test_refund_and_dispute_block_delivery_and_renewal(self):
        for event_type in ("charge.refunded", "charge.dispute.created"):
            with self.subTest(event_type=event_type):
                # A single paid order is enough; either event must keep it revoked.
                if not hasattr(self, "key"):
                    self.paid_key()
                response = self.notify({
                    "id": "evt_" + event_type, "object": "event", "type": event_type,
                    "data": {"object": {"id": "ch_test", "payment_intent": "pi_test"}},
                })
                self.assertEqual(response.status_code, 200)
                self.assertEqual(self.activate().status_code, 403)
                self.assertEqual(self.client.post("/api/receipt", json=self.receipt, headers={"Origin": ORIGIN}).status_code, 403)

    def test_out_of_order_refund_prevents_later_fulfillment(self):
        self.purchase()
        self.assertEqual(self.notify({
            "id": "evt_refund_first", "object": "event", "type": "charge.refunded",
            "data": {"object": {"payment_intent": "pi_test"}},
        }).status_code, 200)
        self.assertEqual(self.notify(self.paid_event()).status_code, 200)
        with self.db() as db:
            self.assertEqual(db.get(Order, self.receipt["order_id"]).state, "revoked")
            self.assertIsNotNone(db.get(Revocation, "pi_test"))

    def test_unknown_checkout_retries_instead_of_losing_delivery(self):
        self.receipt = {"order_id": "unknown"}
        self.assertEqual(self.notify(self.paid_event()).status_code, 503)
        with self.db() as db:
            self.assertIsNone(db.get(Event, "evt_paid"))

    def test_mismatched_order_or_product_cannot_issue_key(self):
        self.purchase()
        event = self.paid_event()
        event["data"]["object"]["client_reference_id"] = "wrong"
        self.assertEqual(self.notify(event).status_code, 400)
        with patch.object(self.checkout_api.line_items, "list", return_value=SimpleNamespace(
            data=[SimpleNamespace(price=SimpleNamespace(id="wrong"), quantity=1)],
        )):
            self.assertEqual(self.notify(self.paid_event()).status_code, 400)

    def test_receipt_and_origin_are_required(self):
        self.paid_key()
        self.assertEqual(self.client.post("/api/receipt", json=self.receipt).status_code, 403)
        invalid = {**self.receipt, "receipt": "guessed"}
        self.assertEqual(self.client.post("/api/receipt", json=invalid, headers={"Origin": ORIGIN}).status_code, 403)
        self.assertEqual(self.client.post("/api/checkout", json={"accept_terms": False}, headers={"Origin": ORIGIN}).status_code, 400)

    def test_bad_keys_and_requests_fail_explicitly(self):
        for value in (None, [], {}, {"key": "AURA-bad", "device": DEVICE}):
            self.assertEqual(self.client.post("/api/activate", json=value).status_code, 400)
        self.key = "AURA-" + "x" * 43
        self.assertEqual(self.activate().status_code, 403)

    def test_private_configuration_is_required(self):
        with self.assertRaises(ValueError):
            create_app({"TESTING": True, "DATABASE_URL": "sqlite://", "SITE_URL": "http://unsafe"})

    def test_disabled_sales_block_direct_api_calls(self):
        self.app.config["SALES_ENABLED"] = False
        self.assertEqual(self.client.post("/api/checkout", json={"accept_terms": True},
                                         headers={"Origin": ORIGIN}).status_code, 503)

    def test_rate_limit_blocks_repeated_guesses(self):
        self.key = "AURA-" + "x" * 43
        for _ in range(10):
            self.assertEqual(self.activate().status_code, 403)
        self.assertEqual(self.activate().status_code, 429)

    def test_support_can_recover_key_reset_post_and_revoke(self):
        self.paid_key()
        runner = self.app.test_cli_runner()
        args = ["manage-license", "--order-id", self.receipt["order_id"], "--action"]
        result = runner.invoke(args=args + ["show-key"])
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertIn(self.key, result.output)
        self.assertEqual(self.activate().status_code, 200)
        self.assertEqual(runner.invoke(args=args + ["reset-device"]).exit_code, 0)
        self.assertEqual(self.activate("AURA-" + "B" * 64).status_code, 200)
        self.assertEqual(runner.invoke(args=args + ["revoke"]).exit_code, 0)
        self.assertEqual(self.activate("AURA-" + "B" * 64).status_code, 403)

    def test_admin_dashboard_and_client_management(self):
        self.paid_key()
        headers = {"Authorization": "Bearer " + "test-admin-token-" + "x" * 32}
        response = self.client.get("/api/admin/dashboard")
        self.assertEqual(response.status_code, 403)
        response = self.client.get("/api/admin/dashboard", headers=headers)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["totals"]["paid"], 1)
        self.assertEqual(response.json["clients"][0]["id"], self.receipt["order_id"])
        order_id = self.receipt["order_id"]
        response = self.client.post(f"/api/admin/licenses/{order_id}/reactivate", headers=headers)
        self.assertEqual(response.status_code, 200)
        with self.db() as db:
            self.assertIsNone(db.get(Order, order_id).device)

    def test_online_reactivation_uses_the_existing_signed_activation(self):
        self.paid_key()
        response = self.client.post("/api/reactivate", json={"key": self.key, "device": DEVICE})
        self.assertEqual(response.status_code, 200)
        response = self.client.post("/api/reactivate", json={"key": self.key, "device": DEVICE})
        self.assertEqual(response.status_code, 200)

    def test_changed_issuance_secret_cannot_deliver_a_different_invalid_key(self):
        self.paid_key()
        self.app.config["ISSUANCE_SECRET"] = "different-" + "y" * 50
        response = self.client.post("/api/receipt", json=self.receipt, headers={"Origin": ORIGIN})
        self.assertEqual(response.status_code, 503)
        self.assertNotIn("activation_key", response.json)

    def test_launch_guard_blocks_payments_even_when_sales_flag_is_true(self):
        for invalid in (None, "missing-review", "changed-document"):
            with self.subTest(reason=invalid):
                value = json.loads(json.dumps(self.launch))
                if invalid == "missing-review":
                    value["reviews"]["privacy_and_retention"]["approved"] = False
                elif invalid == "changed-document":
                    value["documents"]["terms"]["sha256"] = "0" * 64
                self.launch_file.write_text(json.dumps(value), encoding="utf-8")
                self.app.config["LAUNCH_FILE"] = "" if invalid is None else str(self.launch_file)
                response = self.client.post("/api/checkout", json={"accept_terms": True, "language": "fr"},
                                            headers={"Origin": ORIGIN})
                self.assertEqual(response.status_code, 503)
        self.checkout_api.create.assert_not_called()
        with self.db() as db:
            self.assertEqual(db.query(Order).count(), 0)
            self.assertEqual(db.query(Acceptance).count(), 0)

    def test_sales_stay_blocked_until_complete_customer_contract_delivery_is_implemented(self):
        with patch.object(service_app, "CONTRACT_COPY_DELIVERY_IMPLEMENTED", False):
            response = self.client.post("/api/checkout", json={"accept_terms": True, "language": "fr"},
                                        headers={"Origin": ORIGIN})
            self.assertEqual(response.status_code, 503)
            with self.db() as db:
                self.assertEqual(db.query(Order).count(), 0)
                self.assertEqual(db.query(Acceptance).count(), 0)

    def test_checkout_records_versions_without_marketing_consent_or_language_waiver(self):
        self.purchase()
        with self.db() as db:
            acceptance = db.get(Acceptance, self.receipt["order_id"])
            self.assertEqual(acceptance.language, "fr")
            self.assertEqual(json.loads(acceptance.documents), self.launch["documents"])
            self.assertLessEqual(abs(acceptance.accepted_at - int(time.time())), 2)
        params = self.checkout_api.create.call_args.kwargs["params"]
        self.assertTrue(params["invoice_creation"]["enabled"])
        self.assertEqual(params["consent_collection"], {"terms_of_service": "required"})
        self.assertEqual(params["metadata"]["terms_version"], "test-v1")
        self.assertEqual(params["locale"], "fr")

    def test_checkout_requires_interface_language_and_english_does_not_imply_waiver(self):
        response = self.client.post("/api/checkout", json={"accept_terms": True}, headers={"Origin": ORIGIN})
        self.assertEqual(response.status_code, 400)
        response = self.client.post("/api/checkout", json={"accept_terms": True, "language": "en"},
                                    headers={"Origin": ORIGIN})
        self.assertEqual(response.status_code, 400)
        response = self.client.post("/api/checkout", json={"accept_terms": True, "language": "fr"},
                                    headers={"Origin": ORIGIN})
        self.assertEqual(response.status_code, 200)
        with self.db() as db:
            self.assertEqual(db.get(Acceptance, response.json["order_id"]).language, "fr")

    def test_launch_validation_rejects_incomplete_and_wrong_market_approvals(self):
        variants = [
            {**self.launch, "regions": ["QC"]},
            {**self.launch, "site_url": "https://other.example"},
            {**self.launch, "stripe_price_id": "price_other"},
            {**self.launch, "approved_by": ""},
            {**self.launch, "documents": {}},
            {**self.launch, "reviews": {}},
            {**self.launch, "regions": [{}]},
            {**self.launch, "schema": True},
        ]
        for value in variants:
            with self.subTest(value=value):
                self.launch_file.write_text(json.dumps(value), encoding="utf-8")
                with self.assertRaises(LaunchBlocked):
                    validate_launch(str(self.launch_file), ORIGIN, "price_test")
        self.launch_file.write_text("{broken", encoding="utf-8")
        with self.assertRaises(LaunchBlocked):
            validate_launch(str(self.launch_file), ORIGIN, "price_test")

    def test_launch_cli_reports_blocked_without_certificate_claim(self):
        self.app.config["LAUNCH_FILE"] = ""
        result = self.app.test_cli_runner().invoke(args=["check-launch"])
        self.assertNotEqual(result.exit_code, 0)
        self.assertIn("Dossier de lancement absent", result.output)
        self.app.config["LAUNCH_FILE"] = str(self.launch_file)
        result = self.app.test_cli_runner().invoke(args=["check-launch"])
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertIn("n'est pas un avis juridique", result.output)

    def test_launch_suspension_does_not_remove_existing_paid_customer_service(self):
        self.paid_key()
        self.app.config["LAUNCH_FILE"] = ""
        self.app.config["SALES_ENABLED"] = False
        self.assertEqual(self.activate().status_code, 200)
        response = self.client.post("/api/receipt", json=self.receipt, headers={"Origin": ORIGIN})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["activation_key"], self.key)


if __name__ == "__main__":
    unittest.main()
