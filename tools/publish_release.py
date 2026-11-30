import argparse
import hashlib
import json
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGETS = {
    "windows-x64-setup.exe": "Windows 10/11 x64",
    "macos-arm64.pkg": "macOS Apple Silicon",
    "macos-x64.pkg": "macOS Intel",
    "linux-x64.deb": "Linux Debian/Ubuntu x64",
    "linux-x64.tar.gz": "Linux x64 (archive)",
}


def publish(source, version, verified):
    if not verified:
        raise ValueError("Verifiez d'abord les signatures editeur et les tests natifs, puis confirmez --verified.")
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise ValueError("Version X.Y.Z requise.")
    source = Path(source).resolve()
    found = [(source / f"Aura-{version}-{suffix}", label) for suffix, label in TARGETS.items()
             if (source / f"Aura-{version}-{suffix}").is_file()]
    if not found:
        raise ValueError("Aucun installateur natif attendu dans ce dossier.")
    releases = ROOT / "releases"
    releases.mkdir(exist_ok=True)
    for path, _ in found:
        target = releases / path.name
        if not path.stat().st_size:
            raise ValueError(f"Installateur vide : {path.name}")
        if path != target.resolve() and target.exists():
            raise ValueError(f"Une publication ne doit pas etre remplacee : {target.name}")
    entries = []
    for path, label in found:
        target = releases / path.name
        if path != target.resolve():
            shutil.copy2(path, target)
        with target.open("rb") as stream:
            checksum = hashlib.file_digest(stream, "sha256").hexdigest()
        entries.append({
            "name": label, "version": version, "url": "/releases/" + target.name,
            "bytes": target.stat().st_size, "sha256": checksum,
        })
    configuration = {"checkoutEnabled": False, "releases": entries}
    (ROOT / "assets" / "js" / "distribution-config.js").write_text(
        "'use strict';\n\nwindow.auraDistribution = Object.freeze("
        + json.dumps(configuration, ensure_ascii=True, indent=4) + ");\n", encoding="ascii",
    )
    return entries


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Publier les paquets deja signes et testes; recalculer SHA-256 APRES signature.")
    parser.add_argument("--source", required=True)
    parser.add_argument("--version", required=True)
    parser.add_argument("--verified", action="store_true", help="Confirmation humaine des signatures et tests; pas une verification automatique.")
    args = parser.parse_args()
    try:
        for release in publish(args.source, args.version, args.verified):
            print(release["url"], release["sha256"])
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Publication refusee : {exc}\n")
