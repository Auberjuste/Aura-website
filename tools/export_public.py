import argparse
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAGES = ("index.html", "features.html", "pricing.html", "buy.html", "contact.html",
         "download.html", "activate.html")
ASSET_TYPES = {".css", ".js", ".png", ".svg", ".jpg", ".jpeg", ".webp", ".ico", ".pdf", ".csv"}
INSTALLER_TYPES = {".exe", ".pkg", ".deb", ".gz"}


def export(output):
    output = Path(output).resolve()
    if output == ROOT or ROOT in output.parents:
        raise ValueError("Le dossier public doit etre situe en dehors du projet.")
    # A fresh directory avoids accidentally retaining secrets from a previous export.
    output.mkdir(parents=True, exist_ok=False)
    for name in PAGES:
        shutil.copy2(ROOT / name, output / name)
    for folder, allowed in (("assets", ASSET_TYPES), ("legal", {".html", ".txt"}),
                            ("releases", INSTALLER_TYPES)):
        source = ROOT / folder
        if not source.exists():
            continue
        for path in source.rglob("*"):
            if path.is_symlink():
                raise ValueError(f"Lien symbolique interdit : {path}")
            if path.is_file() and path.suffix.lower() in allowed and not path.name.endswith(".html.txt"):
                relative = path.relative_to(ROOT)
                destination = output / relative
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(path, destination)
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Exporter uniquement les fichiers publics, jamais le serveur ou les secrets.")
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    try:
        print(export(args.output))
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Export refuse : {exc}\n")
