import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools import export_public, publish_release


class DistributionToolTests(unittest.TestCase):
    def test_export_contains_pages_but_not_private_service_or_source(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "public"
            export_public.export(output)
            self.assertTrue((output / "activate.html").is_file())
            self.assertTrue((output / "assets" / "js" / "distribution.js").is_file())
            self.assertTrue((output / "legal" / "privacy.html").is_file())
            self.assertTrue((output / "legal" / "software.html").is_file())
            self.assertTrue((output / "legal" / "readiness.html").is_file())
            self.assertTrue((output / "legal" / "sales-contract.html").is_file())
            self.assertGreater((output / "legal" / "license.txt").stat().st_size, 0)
            self.assertFalse((output / "license_service").exists())
            self.assertFalse((output / "tools").exists())
            self.assertFalse((output / "README.md").exists())
            self.assertFalse((output / ".env").exists())

    def test_sales_contract_discloses_requested_categories_and_unknowns(self):
        contract = (export_public.ROOT / "legal" / "sales-contract.html").read_text(encoding="utf-8")
        for term in (
            "Adresse complète", "Téléphone", "télécopieur", "Caractéristiques et spécifications",
            "Prix, taxes, frais et total", "Frais de tiers", "Modalités de paiement",
            "Devise", "Date ou délai", "Transporteur", "Annulation", "remboursement",
            "pièces et réparations physiques", "garantie de bon fonctionnement",
            "À COMPLÉTER", "PAS UNE OFFRE",
        ):
            with self.subTest(term=term):
                self.assertIn(term.casefold(), contract.casefold())

    def test_export_refuses_project_destination_and_existing_directory(self):
        with self.assertRaises(ValueError):
            export_public.export(export_public.ROOT / "public-test")
        with tempfile.TemporaryDirectory() as directory, self.assertRaises(FileExistsError):
            export_public.export(directory)

    def test_publishing_uses_real_bytes_and_checksum_without_enabling_sales(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "assets" / "js").mkdir(parents=True)
            source = root / "signed"
            source.mkdir()
            artifact = source / "Aura-1.2.3-windows-x64-setup.exe"
            artifact.write_bytes(b"test-only bytes after signing")
            with patch.object(publish_release, "ROOT", root):
                entries = publish_release.publish(source, "1.2.3", True)
                self.assertEqual(entries[0]["bytes"], artifact.stat().st_size)
                self.assertEqual(entries[0]["sha256"], hashlib.sha256(artifact.read_bytes()).hexdigest())
                self.assertEqual((root / "releases" / artifact.name).read_bytes(), artifact.read_bytes())
                config = (root / "assets" / "js" / "distribution-config.js").read_text()
                self.assertIn('"checkoutEnabled": false', config)
                with self.assertRaises(ValueError):
                    publish_release.publish(source, "1.2.3", True)

    def test_publication_requires_native_files_and_explicit_verification(self):
        with tempfile.TemporaryDirectory() as directory:
            for version, verified in (("1.0.0", False), ("../bad", True), ("1.0.0", True)):
                with self.subTest(version=version, verified=verified), self.assertRaises(ValueError):
                    publish_release.publish(directory, version, verified)


if __name__ == "__main__":
    unittest.main()
