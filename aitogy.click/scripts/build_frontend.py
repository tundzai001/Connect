"""Copy, bundle, and minify browser source into the public frontend directory."""

from pathlib import Path
import os
import re
import shutil
import subprocess
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[1]
FRONTEND = PROJECT_ROOT / "frontend"
DIST = FRONTEND / "dist"
STATIC_IMPORT = re.compile(r"(from\s+['\"]\./[^'\"]+)\.js(['\"])")
DYNAMIC_IMPORT = re.compile(r"(import\s*\(\s*['\"]\./[^'\"]+)\.js(['\"]\s*\))")
LANDING_CSS = ("landing.css", "public-header.css", "theme-transition.css")
API_MODULE = "api.js"


def landing_css_files() -> list[Path]:
    css_dir = FRONTEND / "css"
    return [css_dir / LANDING_CSS[0], *(css_dir / name for name in LANDING_CSS[1:] if (css_dir / name).exists())]


def find_esbuild() -> str | None:
    candidates = [
        shutil.which("esbuild"),
        "/Users/tun/Desktop/tun/land_slide_web/node_modules/.bin/esbuild",
        PROJECT_ROOT.parent.parent / "land_slide_web" / "node_modules" / ".bin" / "esbuild",
    ]
    for candidate in candidates:
        if candidate and Path(candidate).is_file() and os.access(str(candidate), os.X_OK):
            return str(candidate)
    return None


def build_with_esbuild(esbuild_bin: str) -> None:
    # 1. Bundle landing.js -> landing.min.js
    landing_entry = FRONTEND / "js" / "landing.js"
    landing_out = DIST / "landing.min.js"
    env = os.environ.copy()
    node_candidates = [
        Path("/Users/tun/Desktop/tun/land_slide_web/node_modules"),
        PROJECT_ROOT.parent.parent / "land_slide_web" / "node_modules",
        PROJECT_ROOT.parent / "land_slide_web" / "node_modules",
    ]
    node_modules_dir = next((c for c in node_candidates if c.exists()), None)
    if node_modules_dir:
        existing_node_path = env.get("NODE_PATH", "")
        env["NODE_PATH"] = f"{node_modules_dir}:{existing_node_path}" if existing_node_path else str(node_modules_dir)

    subprocess.run(
        [
            esbuild_bin,
            str(landing_entry),
            "--bundle",
            "--minify",
            "--format=iife",
            "--target=es2019",
            f"--outfile={landing_out}",
        ],
        check=True,
        env=env,
    )

    # 2. Bundle landing.css + public-header.css + theme-transition.css -> landing.min.css
    css_files = landing_css_files()

    css_combined = "\n".join(f.read_text(encoding="utf-8") for f in css_files)
    css_temp = DIST / "landing-combined.css"
    css_temp.write_text(css_combined, encoding="utf-8")
    try:
        subprocess.run(
            [
                esbuild_bin,
                str(css_temp),
                "--minify",
                f"--outfile={DIST / 'landing.min.css'}",
            ],
            check=True,
        )
    finally:
        if css_temp.exists():
            css_temp.unlink()


def fallback_bundle() -> None:
    # Pure Python fallback if esbuild binary is missing
    landing_template = ""
    template_path = FRONTEND / "js" / "templates" / "landing-template.js"
    if template_path.exists():
        landing_template = template_path.read_text(encoding="utf-8")
        landing_template = re.sub(r"export\s+function\s+", "function ", landing_template)

    api_source = (FRONTEND / "js" / API_MODULE).read_text(encoding="utf-8")
    api_source = re.sub(r"^export\s+", "", api_source, flags=re.MULTILINE)
    landing_common = ""
    common_path = FRONTEND / "js" / "landing-common.js"
    if common_path.exists():
        landing_common = common_path.read_text(encoding="utf-8")
        landing_common = landing_common.replace("import { backend } from './api.js';", "")
        landing_common = re.sub(r"export\s+\{[^}]*\};?", "", landing_common)

    bundled_js = f"""(() => {{
'use strict';
{api_source}
{landing_template}
{landing_common}
const root = document.getElementById('landing-root') || document.getElementById('landing-app');
const logo = document.querySelector('link[rel="icon"]')?.getAttribute('href') || '/assets/aitogy.png';
if (root) {{
    root.innerHTML = renderLandingTemplate(logo);
    setupHeader();
    setupMetrics();
}}
}})();
"""
    (DIST / "landing.min.js").write_text(bundled_js, encoding="utf-8")

    css_files = landing_css_files()
    combined_css = "\n".join(f.read_text(encoding="utf-8") for f in css_files)
    (DIST / "landing.min.css").write_text(combined_css, encoding="utf-8")


def reset_dist() -> None:
    DIST.mkdir(parents=True, exist_ok=True)
    for child in DIST.iterdir():
        if child.is_dir():
            shutil.rmtree(child)
        else:
            child.unlink()


def copy_static_assets() -> None:
    for name in ("index.html", "app.html", "login.html", "shell.html", "about.html"):
        source_path = FRONTEND / name
        if source_path.exists():
            shutil.copy2(source_path, DIST / name)
    for source in (FRONTEND / "assets").rglob("*"):
        if source.is_file():
            target = DIST / source.relative_to(FRONTEND / "assets")
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
    vendor = FRONTEND / "js" / "vendor"
    if vendor.exists():
        shutil.copytree(vendor, DIST / "vendor", dirs_exist_ok=True)


def copy_public_files() -> None:
    public_files = {
        "css/tokens.css": "app-base.css",
        "css/login.css": "login.css",
        "js/login.js": "login.js",
        f"js/{API_MODULE}": API_MODULE,
        "js/auth.js": "auth.js",
    }
    for source_name, public_name in public_files.items():
        src = FRONTEND / source_name
        if src.exists():
            shutil.copy2(src, DIST / public_name)


def copy_dashboard_file(source: Path, source_root: Path, target_root: Path) -> None:
    target = target_root / source.relative_to(source_root)
    if source.suffix == ".css":
        target = target.with_name(f"{source.stem}.min.css")
    elif source.suffix == ".js":
        target = target.with_name(f"{source.stem}.min.js")
    target.parent.mkdir(parents=True, exist_ok=True)
    if source.suffix != ".js":
        shutil.copy2(source, target)
        return
    content = source.read_text(encoding="utf-8")
    content = STATIC_IMPORT.sub(r"\1.min.js\2", content)
    content = DYNAMIC_IMPORT.sub(r"\1.min.js\2", content)
    target.write_text(content, encoding="utf-8")
    if source.stem != "main":
        compat_shim = target.with_name(f"{source.stem}.js")
        compat_shim.write_text(f"export * from './{source.stem}.min.js';\n", encoding="utf-8")


def copy_dashboard_modules() -> None:
    for source_root in (FRONTEND / "css" / "dashboard", FRONTEND / "js" / "dashboard"):
        if not source_root.exists():
            continue
        target_root = DIST / source_root.name
        for source in source_root.rglob("*"):
            if source.is_file():
                copy_dashboard_file(source, source_root, target_root)
    # Existing tabs can still import the former dashboard module after a deploy.
    for name in (API_MODULE, "api.min.js"):
        (DIST / "dashboard" / name).write_text("export * from '../api.js';\n", encoding="utf-8")
    for name in ("auth.js", "auth.min.js"):
        (DIST / "dashboard" / name).write_text("export * from '../auth.js';\n", encoding="utf-8")


def main() -> None:
    reset_dist()
    copy_static_assets()
    esbuild_bin = find_esbuild()
    if esbuild_bin:
        build_with_esbuild(esbuild_bin)
    else:
        fallback_bundle()
    copy_public_files()
    copy_dashboard_modules()


if __name__ == "__main__":
    main()
