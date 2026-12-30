from __future__ import annotations

import zipfile
from pathlib import Path

from app.services.storage.base import ProjectStorage


def build_svg_package(storage: ProjectStorage, book_id: str) -> Path:
    project_dir = storage.get_project_dir(book_id)
    svg_dir = project_dir / "svg"
    pkg_dir = project_dir / "exports" / "svg-package"
    pkg_dir.mkdir(parents=True, exist_ok=True)
    zip_path = pkg_dir / f"{book_id}_svg_package.zip"

    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for svg_file in sorted(svg_dir.glob("*.svg")):
            zf.write(svg_file, arcname=f"svg/{svg_file.name}")
        assets_dir = project_dir / "assets"
        if assets_dir.exists():
            for asset_file in assets_dir.rglob("*"):
                if asset_file.is_file():
                    zf.write(asset_file, arcname=str(asset_file.relative_to(project_dir)))
        book_json = project_dir / "book.json"
        if book_json.exists():
            zf.write(book_json, arcname="book.json")
    return zip_path
