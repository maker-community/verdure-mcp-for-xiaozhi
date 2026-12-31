"""Refresh selected screenshots only after a complete isolated SSR run."""
from pathlib import Path
import shutil

root = Path(__file__).resolve().parents[1]
source = root / "artifacts/checks/ssr"
target = root / "assets/screenshots"
files = ["support.jpg","settings.jpg","home.jpg","hero.png","hero-mobile.png","hero-dark.png","dashboard.jpg",
         "connections.jpg","service-detail.jpg","binding-edit.jpg","admin.jpg","menu-user.jpg","menu-admin.jpg"]
stamp = (source / "verified.json").stat().st_mtime
for name in files:
    current = source / name
    if not stamp - 900 <= current.stat().st_mtime <= stamp:
        raise RuntimeError(f"Run tests/website.py again before exporting {name}")
target.mkdir(parents=True,exist_ok=True)
for name in files:
    shutil.copyfile(source / name, target / ("ssr-" + name))
print(f"Updated {len(files)} screenshots")
