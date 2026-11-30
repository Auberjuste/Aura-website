import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CANADIAN_REGIONS = {"AB", "BC", "MB", "NB", "NL", "NS", "NT", "NU", "ON", "PE", "QC", "SK", "YT"}
REVIEWS = {
    "seller_identity", "registration_and_taxes", "offer_and_total_price",
    "consumer_rights_all_regions", "french_contract_and_service",
    "privacy_and_retention", "hosting_and_transfers", "incident_and_rights_procedures",
    "proprietary_rights_and_third_party_notices", "activation_compatibility",
    "native_installers_and_delivery", "retainable_contract_delivery",
    "invoicing_and_support", "accessibility_requirements",
}
DOCUMENTS = {
    "terms": "legal/terms.html", "privacy": "legal/privacy.html",
    "software": "legal/license.txt", "software_information": "legal/software.html",
    "sales_contract": "legal/sales-contract.html",
}


class LaunchBlocked(ValueError):
    pass


def validate_launch(path, site_url, price_id):
    if not path:
        raise LaunchBlocked("Dossier de lancement absent.")
    try:
        with Path(path).open("rb") as stream:
            content = stream.read(65537)
        if len(content) > 65536:
            raise LaunchBlocked("Dossier de lancement trop volumineux.")
        value = json.loads(content)
        if not isinstance(value, dict) or type(value.get("schema")) is not int or value["schema"] != 1:
            raise LaunchBlocked("Structure du dossier de lancement invalide.")
        if value.get("site_url") != site_url or value.get("stripe_price_id") != price_id:
            raise LaunchBlocked("Le dossier ne correspond pas au domaine ou au prix Stripe.")
        if value.get("country") != "CA" or set(value.get("regions", [])) != CANADIAN_REGIONS:
            raise LaunchBlocked("La revue de toutes les provinces et de tous les territoires canadiens est requise.")
        for field in ("approved_by", "approved_at", "offer_reference"):
            if not isinstance(value.get(field), str) or not value[field].strip():
                raise LaunchBlocked(f"Information de validation absente : {field}")
        reviews = value.get("reviews")
        if not isinstance(reviews, dict):
            raise LaunchBlocked("Justificatifs de validation absents.")
        for name in REVIEWS:
            review = reviews.get(name)
            if (not isinstance(review, dict) or review.get("approved") is not True
                    or not isinstance(review.get("evidence"), str) or not review["evidence"].strip()):
                raise LaunchBlocked(f"Validation manquante : {name}")
        documents = value.get("documents")
        if not isinstance(documents, dict):
            raise LaunchBlocked("Versions des documents absentes.")
        for name, relative in DOCUMENTS.items():
            document = documents.get(name)
            if (not isinstance(document, dict) or not isinstance(document.get("version"), str)
                    or not re.fullmatch(r"[A-Za-z0-9._-]{1,80}", document["version"])
                    or not isinstance(document.get("sha256"), str)):
                raise LaunchBlocked(f"Version documentaire invalide : {name}")
            if hashlib.sha256((ROOT / relative).read_bytes()).hexdigest() != document["sha256"]:
                raise LaunchBlocked(f"Document modifie depuis validation : {name}")
        return value
    except (OSError, ValueError, TypeError, RecursionError) as exc:
        if isinstance(exc, LaunchBlocked):
            raise
        raise LaunchBlocked("Dossier de lancement illisible ou invalide.") from exc
