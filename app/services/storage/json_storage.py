import json
import os
import re
import shutil
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.schemas.book import (
    AssetMetadata,
    BookOutline,
    BookProject,
    PageData,
    ValidationReport,
    utc_now_iso,
)
from app.services.storage.base import ProjectStorage

SAFE_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{1,80}$")


def validate_safe_id(value: str, label: str = "id") -> str:
    if not SAFE_ID_RE.match(value):
        raise ValueError(f"Invalid {label}: {value!r}")
    return value


def atomic_write_text(target: Path, content: str, backup: bool = True) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    if backup and target.exists():
        bak = target.with_suffix(target.suffix + ".bak")
        shutil.copy2(target, bak)
    fd, tmp_path = tempfile.mkstemp(dir=str(target.parent), prefix=".tmp_", suffix=target.suffix)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(content)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, target)
    except Exception:
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)
        raise


def atomic_write_json(target: Path, data: Any, backup: bool = True) -> None:
    atomic_write_text(target, json.dumps(data, indent=2, ensure_ascii=False), backup=backup)


class LocalJsonProjectStorage(ProjectStorage):
    """Filesystem + JSON implementation of ProjectStorage."""

    def __init__(self, storage_root: Path):
        self.storage_root = storage_root.resolve()
        self.projects_dir = self.storage_root / "projects"
        self.templates_dir = self.storage_root / "templates"
        self.themes_dir = self.storage_root / "themes"
        self.fonts_dir = self.storage_root / "fonts"
        self.exports_dir = self.storage_root / "exports"
        self.temp_dir = self.storage_root / "temp"
        for d in (
            self.projects_dir,
            self.templates_dir,
            self.themes_dir,
            self.fonts_dir,
            self.exports_dir,
            self.temp_dir,
        ):
            d.mkdir(parents=True, exist_ok=True)

    def get_project_dir(self, book_id: str) -> Path:
        validate_safe_id(book_id, "book_id")
        project_dir = (self.projects_dir / book_id).resolve()
        if not str(project_dir).startswith(str(self.projects_dir)):
            raise ValueError("Path traversal detected")
        return project_dir

    def _ensure_project_subdirs(self, project_dir: Path) -> None:
        for sub in (
            "source",
            "pages",
            "assets/images",
            "assets/illustrations",
            "assets/diagrams",
            "svg",
            "exports/svg-package",
        ):
            (project_dir / sub).mkdir(parents=True, exist_ok=True)

    def create_book(self, book: BookProject) -> BookProject:
        project_dir = self.get_project_dir(book.book_id)
        self._ensure_project_subdirs(project_dir)
        atomic_write_json(project_dir / "book.json", book.model_dump(), backup=False)
        return book

    def get_book(self, book_id: str) -> Optional[BookProject]:
        project_dir = self.get_project_dir(book_id)
        book_file = project_dir / "book.json"
        if not book_file.exists():
            return None
        data = json.loads(book_file.read_text(encoding="utf-8"))
        return BookProject.model_validate(data)

    def list_books(self) -> List[BookProject]:
        books: List[BookProject] = []
        if not self.projects_dir.exists():
            return books
        for entry in self.projects_dir.iterdir():
            if entry.is_dir():
                book_file = entry / "book.json"
                if book_file.exists():
                    try:
                        data = json.loads(book_file.read_text(encoding="utf-8"))
                        books.append(BookProject.model_validate(data))
                    except Exception:
                        continue
        books.sort(key=lambda b: b.updated_at, reverse=True)
        return books

    def update_book(self, book: BookProject) -> BookProject:
        project_dir = self.get_project_dir(book.book_id)
        if not project_dir.exists():
            raise FileNotFoundError(f"Book {book.book_id} not found")
        book.updated_at = utc_now_iso()
        atomic_write_json(project_dir / "book.json", book.model_dump(), backup=True)
        return book

    def delete_book(self, book_id: str) -> bool:
        project_dir = self.get_project_dir(book_id)
        if not project_dir.exists():
            return False
        shutil.rmtree(project_dir)
        return True

    def save_outline(self, outline: BookOutline) -> BookOutline:
        project_dir = self.get_project_dir(outline.book_id)
        self._ensure_project_subdirs(project_dir)
        atomic_write_json(project_dir / "outline.json", outline.model_dump(), backup=True)
        return outline

    def get_outline(self, book_id: str) -> Optional[BookOutline]:
        project_dir = self.get_project_dir(book_id)
        outline_file = project_dir / "outline.json"
        if not outline_file.exists():
            return None
        return BookOutline.model_validate(json.loads(outline_file.read_text(encoding="utf-8")))

    def save_page(self, page: PageData) -> PageData:
        validate_safe_id(page.page_id, "page_id")
        project_dir = self.get_project_dir(page.book_id)
        self._ensure_project_subdirs(project_dir)
        page.updated_at = utc_now_iso()
        page_file = project_dir / "pages" / f"{page.page_id}.json"
        atomic_write_json(page_file, page.model_dump(), backup=True)
        return page

    def get_page(self, book_id: str, page_id: str) -> Optional[PageData]:
        validate_safe_id(page_id, "page_id")
        project_dir = self.get_project_dir(book_id)
        page_file = project_dir / "pages" / f"{page_id}.json"
        if not page_file.exists():
            return None
        return PageData.model_validate(json.loads(page_file.read_text(encoding="utf-8")))

    def list_pages(self, book_id: str) -> List[PageData]:
        project_dir = self.get_project_dir(book_id)
        pages_dir = project_dir / "pages"
        pages: List[PageData] = []
        if not pages_dir.exists():
            return pages
        for f in pages_dir.glob("*.json"):
            if f.name.endswith(".bak"):
                continue
            try:
                pages.append(PageData.model_validate(json.loads(f.read_text(encoding="utf-8"))))
            except Exception:
                continue
        pages.sort(key=lambda p: p.page_number)
        return pages

    def delete_page(self, book_id: str, page_id: str) -> bool:
        validate_safe_id(page_id, "page_id")
        project_dir = self.get_project_dir(book_id)
        page_file = project_dir / "pages" / f"{page_id}.json"
        if not page_file.exists():
            return False
        page_file.unlink()
        svg_file = project_dir / "svg" / f"{page_id}.svg"
        if svg_file.exists():
            svg_file.unlink()
        return True

    def _page_versions_dir(self, book_id: str, page_id: str) -> Path:
        validate_safe_id(page_id, "page_id")
        return self.get_project_dir(book_id) / "pages" / "versions" / page_id

    def save_page_version(self, book_id: str, page: PageData, reason: str = "edit") -> Dict[str, Any]:
        import uuid

        vdir = self._page_versions_dir(book_id, page.page_id)
        vdir.mkdir(parents=True, exist_ok=True)
        existing = sorted(vdir.glob("*.json"))
        version_id = f"v_{len(existing) + 1:03d}_{uuid.uuid4().hex[:6]}"
        payload = {
            "version_id": version_id,
            "saved_at": page.updated_at,
            "reason": reason,
            "title": page.title,
            "page": page.model_dump(),
        }
        atomic_write_json(vdir / f"{version_id}.json", payload, backup=False)
        # Keep at most 15 snapshots per page
        all_files = sorted(vdir.glob("*.json"), key=lambda p: p.stat().st_mtime)
        for old in all_files[:-15]:
            old.unlink(missing_ok=True)
        return {
            "version_id": version_id,
            "saved_at": payload["saved_at"],
            "reason": reason,
            "title": page.title,
        }

    def list_page_versions(self, book_id: str, page_id: str) -> List[Dict[str, Any]]:
        vdir = self._page_versions_dir(book_id, page_id)
        if not vdir.exists():
            return []
        out: List[Dict[str, Any]] = []
        for f in sorted(vdir.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True):
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
                out.append(
                    {
                        "version_id": data.get("version_id", f.stem),
                        "saved_at": data.get("saved_at", ""),
                        "reason": data.get("reason", "edit"),
                        "title": data.get("title", ""),
                    }
                )
            except Exception:
                continue
        return out

    def restore_page_version(self, book_id: str, page_id: str, version_id: str) -> Optional[PageData]:
        validate_safe_id(version_id, "version_id")
        vfile = self._page_versions_dir(book_id, page_id) / f"{version_id}.json"
        if not vfile.exists():
            return None
        data = json.loads(vfile.read_text(encoding="utf-8"))
        restored = PageData.model_validate(data["page"])
        restored.book_id = book_id
        restored.page_id = page_id
        return self.save_page(restored)

    def _assets_index_file(self, book_id: str) -> Path:
        return self.get_project_dir(book_id) / "assets" / "assets.json"

    def save_asset_metadata(self, asset: AssetMetadata) -> AssetMetadata:
        validate_safe_id(asset.asset_id, "asset_id")
        assets = self.list_assets(asset.book_id)
        assets = [a for a in assets if a.asset_id != asset.asset_id]
        assets.append(asset)
        atomic_write_json(
            self._assets_index_file(asset.book_id),
            [a.model_dump() for a in assets],
            backup=True,
        )
        return asset

    def list_assets(self, book_id: str) -> List[AssetMetadata]:
        idx = self._assets_index_file(book_id)
        if not idx.exists():
            return []
        data = json.loads(idx.read_text(encoding="utf-8"))
        return [AssetMetadata.model_validate(item) for item in data]

    def delete_asset(self, book_id: str, asset_id: str) -> bool:
        validate_safe_id(asset_id, "asset_id")
        assets = self.list_assets(book_id)
        target = next((a for a in assets if a.asset_id == asset_id), None)
        if not target:
            return False
        remaining = [a for a in assets if a.asset_id != asset_id]
        atomic_write_json(
            self._assets_index_file(book_id),
            [a.model_dump() for a in remaining],
            backup=True,
        )
        asset_file = (self.get_project_dir(book_id) / target.relative_path).resolve()
        if str(asset_file).startswith(str(self.get_project_dir(book_id))) and asset_file.exists():
            asset_file.unlink()
        return True

    def save_validation_report(self, report: ValidationReport) -> ValidationReport:
        project_dir = self.get_project_dir(report.book_id)
        atomic_write_json(project_dir / "validation.json", report.model_dump(), backup=False)
        return report

    def get_validation_report(self, book_id: str) -> Optional[ValidationReport]:
        project_dir = self.get_project_dir(book_id)
        val_file = project_dir / "validation.json"
        if not val_file.exists():
            return None
        return ValidationReport.model_validate(json.loads(val_file.read_text(encoding="utf-8")))
