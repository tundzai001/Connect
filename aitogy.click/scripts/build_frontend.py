"""Copy browser source into the only public frontend directory."""

from pathlib import Path
import re
import shutil


FRONTEND = Path(__file__).resolve().parents[1] / "frontend"
DIST = FRONTEND / "dist"
MODULE_IMPORT = re.compile(r"(from\s+['\"]\./[^'\"]+)\.js(['\"])")


def main() -> None:
    DIST.mkdir(parents=True, exist_ok=True)
    for child in DIST.iterdir():
        if child.is_dir():
            shutil.rmtree(child)
        else:
            child.unlink()

    for name in ("index.html", "app.html", "login.html", "shell.html"):
        shutil.copy2(FRONTEND / name, DIST / name)
    public_files = {
        "css/tokens.css": "app-base.css",
        "css/login.css": "login.css",
        "css/landing.css": "landing.min.css",
        "js/login.js": "login.js",
        "js/landing.js": "landing.min.js",
    }
    for source_name, public_name in public_files.items():
        shutil.copy2(FRONTEND / source_name, DIST / public_name)
    for source_root in (FRONTEND / "css" / "dashboard", FRONTEND / "js" / "dashboard"):
        target_root = DIST / source_root.name
        for source in source_root.rglob("*"):
            if source.is_file():
                target = target_root / source.relative_to(source_root)
                if source.suffix == ".css":
                    target = target.with_name(f"{source.stem}.min.css")
                elif source.suffix == ".js":
                    target = target.with_name(f"{source.stem}.min.js")
                target.parent.mkdir(parents=True, exist_ok=True)
                if source.suffix == ".js":
                    content = MODULE_IMPORT.sub(r"\1.min.js\2", source.read_text(encoding="utf-8"))
                    target.write_text(content, encoding="utf-8")
                else:
                    shutil.copy2(source, target)
    for source in (FRONTEND / "assets").rglob("*"):
        if source.is_file():
            target = DIST / source.relative_to(FRONTEND / "assets")
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)


if __name__ == "__main__":
    main()
