from __future__ import annotations

import hashlib
import json
import logging
import mimetypes
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.schemas.book import (
    AssetMetadata,
    BookOutline,
    BookProject,
    PageData,
    ValidationReport,
)
from app.services.storage.json_storage import (
    LocalJsonProjectStorage,
    atomic_write_json,
    validate_safe_id,
)

logger = logging.getLogger(__name__)

# Subdirectories synced to MongoDB GridFS (skips regenerated PDF/SVG caches & temp backups)
_SYNC_SUBDIRS = ("source", "assets")
_SKIP_SUFFIXES = (".bak",)
_SKIP_FILENAMES = ("assets.json",)


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class MongoProjectStorage(LocalJsonProjectStorage):
    """
    Persistent MongoDB Atlas + GridFS storage backed by a local working directory cache.
    All existing file-based renderers/exporters continue reading/writing local Paths via
    get_project_dir(), while metadata and binaries survive Render restarts and redeploys.
    """

    def __init__(
        self,
        storage_root: Path,
        mongo_uri: str,
        db_name: str = "miway_book_studio",
        *,
        _client: Any = None,
    ):
        super().__init__(storage_root)
        if _client is not None:
            self._client = _client
        else:
            from pymongo import MongoClient

            self._client = MongoClient(mongo_uri, serverSelectionTimeoutMS=10000)
            self._client.admin.command("ping")

        import gridfs

        self._db = self._client[db_name]
        self._books = self._db["books"]
        self._pages = self._db["pages"]
        self._outlines = self._db["outlines"]
        self._assets = self._db["assets_meta"]
        self._validations = self._db["validations"]
        self._versions = self._db["page_versions"]
        self._fs = gridfs.GridFS(self._db, collection="project_files")

        self._ensure_indexes()
        self._lock = threading.RLock()
        self._hydrated_books: set[str] = set()
        logger.info("MongoDB Atlas storage initialized (db=%s)", db_name)

    def _ensure_indexes(self) -> None:
        try:
            self._books.create_index([("updated_at", -1)])
            self._pages.create_index([("book_id", 1), ("page_number", 1)])
            self._versions.create_index([("book_id", 1), ("page_id", 1), ("saved_at", -1)])
            self._db["project_files.files"].create_index([("metadata.book_id", 1), ("metadata.rel_path", 1)])
        except Exception as exc:
            logger.warning("MongoDB index creation skipped: %s", exc)

    def _local_dir(self, book_id: str) -> Path:
        return super().get_project_dir(book_id)

    def _ensure_hydrated(self, book_id: str) -> None:
        validate_safe_id(book_id, "book_id")
        project_dir = self._local_dir(book_id)
        if book_id in self._hydrated_books and (project_dir / "book.json").exists():
            return
        with self._lock:
            if book_id in self._hydrated_books and (project_dir / "book.json").exists():
                return
            doc = self._books.find_one({"_id": book_id})
            if not doc:
                return
            self._ensure_project_subdirs(project_dir)
            book_data = {k: v for k, v in doc.items() if k != "_id"}
            atomic_write_json(project_dir / "book.json", book_data, backup=False)

            outline_doc = self._outlines.find_one({"_id": book_id})
            if outline_doc:
                outline_data = {k: v for k, v in outline_doc.items() if k != "_id"}
                atomic_write_json(project_dir / "outline.json", outline_data, backup=False)

            pages_dir = project_dir / "pages"
            pages_dir.mkdir(parents=True, exist_ok=True)
            for p_doc in self._pages.find({"book_id": book_id}):
                p_data = p_doc.get("data")
                pid = p_doc.get("page_id")
                if p_data and pid:
                    atomic_write_json(pages_dir / f"{pid}.json", p_data, backup=False)

            assets_doc = self._assets.find_one({"_id": book_id})
            if assets_doc and isinstance(assets_doc.get("items"), list):
                atomic_write_json(project_dir / "assets" / "assets.json", assets_doc["items"], backup=False)

            val_doc = self._validations.find_one({"_id": book_id})
            if val_doc:
                val_data = {k: v for k, v in val_doc.items() if k != "_id"}
                atomic_write_json(project_dir / "validation.json", val_data, backup=False)

            # Download uploaded source documents, logos, borders, and generated images from GridFS
            for grid_out in self._fs.find({"metadata.book_id": book_id}):
                meta = grid_out.metadata or {}
                rel_path = meta.get("rel_path")
                if not rel_path:
                    continue
                target = (project_dir / rel_path).resolve()
                if not str(target).startswith(str(project_dir)):
                    continue
                if target.exists() and target.stat().st_size == grid_out.length:
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(grid_out.read())

            self._hydrated_books.add(book_id)

    def get_project_dir(self, book_id: str) -> Path:
        self._ensure_hydrated(book_id)
        return self._local_dir(book_id)

    # ---------- Binary file sync via GridFS ----------

    def sync_project_files(self, book_id: str, prune: bool = False) -> int:
        """Uploads new/changed files inside source/ and assets/ to MongoDB GridFS."""
        validate_safe_id(book_id, "book_id")
        project_dir = self._local_dir(book_id)
        if not project_dir.exists():
            return 0

        existing: Dict[str, List[Any]] = {}
        for g in self._fs.find({"metadata.book_id": book_id}):
            rel = (g.metadata or {}).get("rel_path")
            if rel:
                existing.setdefault(rel, []).append(g)

        seen_rels: set[str] = set()
        uploaded = 0
        for sub in _SYNC_SUBDIRS:
            sub_dir = project_dir / sub
            if not sub_dir.exists():
                continue
            for fp in sub_dir.rglob("*"):
                if not fp.is_file():
                    continue
                if fp.name in _SKIP_FILENAMES or fp.name.endswith(_SKIP_SUFFIXES):
                    continue
                rel = fp.relative_to(project_dir).as_posix()
                seen_rels.add(rel)
                raw = fp.read_bytes()
                digest = _sha256_bytes(raw)
                cur_list = existing.get(rel, [])
                if cur_list and (cur_list[0].metadata or {}).get("sha256") == digest:
                    continue
                for old_g in cur_list:
                    self._fs.delete(old_g._id)
                mime, _ = mimetypes.guess_type(fp.name)
                self._fs.put(
                    raw,
                    filename=fp.name,
                    content_type=mime or "application/octet-stream",
                    metadata={
                        "book_id": book_id,
                        "rel_path": rel,
                        "sha256": digest,
                    },
                )
                uploaded += 1
                del raw

        if prune:
            for rel, g_list in existing.items():
                if rel not in seen_rels:
                    for old_g in g_list:
                        self._fs.delete(old_g._id)
        return uploaded

    def sync_full_book(self, book_id: str) -> None:
        """Pushes local book.json, outline.json, pages/*.json, assets.json, and binaries to MongoDB."""
        validate_safe_id(book_id, "book_id")
        project_dir = self._local_dir(book_id)
        book_file = project_dir / "book.json"
        if book_file.exists():
            data = json.loads(book_file.read_text(encoding="utf-8"))
            self._books.replace_one({"_id": book_id}, {"_id": book_id, **data}, upsert=True)
        outline_file = project_dir / "outline.json"
        if outline_file.exists():
            data = json.loads(outline_file.read_text(encoding="utf-8"))
            self._outlines.replace_one({"_id": book_id}, {"_id": book_id, **data}, upsert=True)
        pages_dir = project_dir / "pages"
        if pages_dir.exists():
            for pf in pages_dir.glob("*.json"):
                if pf.name.endswith(".bak"):
                    continue
                p_data = json.loads(pf.read_text(encoding="utf-8"))
                pid = p_data.get("page_id", pf.stem)
                self._pages.replace_one(
                    {"_id": f"{book_id}:{pid}"},
                    {
                        "_id": f"{book_id}:{pid}",
                        "book_id": book_id,
                        "page_id": pid,
                        "page_number": p_data.get("page_number", 0),
                        "data": p_data,
                    },
                    upsert=True,
                )
        assets_file = project_dir / "assets" / "assets.json"
        if assets_file.exists():
            items = json.loads(assets_file.read_text(encoding="utf-8"))
            self._assets.replace_one({"_id": book_id}, {"_id": book_id, "items": items}, upsert=True)
        self.sync_project_files(book_id, prune=True)
        self._hydrated_books.add(book_id)

    def _delete_gridfs_file(self, book_id: str, rel_path: str) -> None:
        rel_norm = rel_path.replace("\\", "/")
        for g in self._fs.find({"metadata.book_id": book_id, "metadata.rel_path": rel_norm}):
            self._fs.delete(g._id)

    # ---------- Book CRUD ----------

    def create_book(self, book: BookProject) -> BookProject:
        created = super().create_book(book)
        self._books.replace_one(
            {"_id": created.book_id},
            {"_id": created.book_id, **created.model_dump()},
            upsert=True,
        )
        self._hydrated_books.add(created.book_id)
        return created

    def get_book(self, book_id: str) -> Optional[BookProject]:
        self._ensure_hydrated(book_id)
        return super().get_book(book_id)

    def list_books(self) -> List[BookProject]:
        books: List[BookProject] = []
        for doc in self._books.find().sort("updated_at", -1):
            try:
                data = {k: v for k, v in doc.items() if k != "_id"}
                books.append(BookProject.model_validate(data))
            except Exception as exc:
                logger.warning("Skipping invalid book doc %s: %s", doc.get("_id"), exc)
        return books

    def update_book(self, book: BookProject) -> BookProject:
        self._ensure_hydrated(book.book_id)
        updated = super().update_book(book)
        self._books.replace_one(
            {"_id": updated.book_id},
            {"_id": updated.book_id, **updated.model_dump()},
            upsert=True,
        )
        self._hydrated_books.add(updated.book_id)
        return updated

    def delete_book(self, book_id: str) -> bool:
        validate_safe_id(book_id, "book_id")
        res = self._books.delete_one({"_id": book_id})
        self._pages.delete_many({"book_id": book_id})
        self._outlines.delete_one({"_id": book_id})
        self._assets.delete_one({"_id": book_id})
        self._validations.delete_one({"_id": book_id})
        self._versions.delete_many({"book_id": book_id})
        for g in self._fs.find({"metadata.book_id": book_id}):
            self._fs.delete(g._id)
        self._hydrated_books.discard(book_id)
        local_deleted = super().delete_book(book_id)
        return bool(res.deleted_count > 0 or local_deleted)

    # ---------- Outline ----------

    def save_outline(self, outline: BookOutline) -> BookOutline:
        saved = super().save_outline(outline)
        self._outlines.replace_one(
            {"_id": saved.book_id},
            {"_id": saved.book_id, **saved.model_dump()},
            upsert=True,
        )
        return saved

    def get_outline(self, book_id: str) -> Optional[BookOutline]:
        self._ensure_hydrated(book_id)
        return super().get_outline(book_id)

    # ---------- Pages ----------

    def save_page(self, page: PageData) -> PageData:
        self._ensure_hydrated(page.book_id)
        saved = super().save_page(page)
        self._pages.replace_one(
            {"_id": f"{saved.book_id}:{saved.page_id}"},
            {
                "_id": f"{saved.book_id}:{saved.page_id}",
                "book_id": saved.book_id,
                "page_id": saved.page_id,
                "page_number": saved.page_number,
                "data": saved.model_dump(),
            },
            upsert=True,
        )
        return saved

    def get_page(self, book_id: str, page_id: str) -> Optional[PageData]:
        self._ensure_hydrated(book_id)
        return super().get_page(book_id, page_id)

    def list_pages(self, book_id: str) -> List[PageData]:
        self._ensure_hydrated(book_id)
        return super().list_pages(book_id)

    def delete_page(self, book_id: str, page_id: str) -> bool:
        self._ensure_hydrated(book_id)
        res = self._pages.delete_one({"_id": f"{book_id}:{page_id}"})
        self._versions.delete_many({"book_id": book_id, "page_id": page_id})
        local_deleted = super().delete_page(book_id, page_id)
        return bool(res.deleted_count > 0 or local_deleted)

    # ---------- Page Version History ----------

    def save_page_version(self, book_id: str, page: PageData, reason: str = "edit") -> Dict[str, Any]:
        meta = super().save_page_version(book_id, page, reason=reason)
        vid = meta["version_id"]
        self._versions.replace_one(
            {"_id": f"{book_id}:{page.page_id}:{vid}"},
            {
                "_id": f"{book_id}:{page.page_id}:{vid}",
                "book_id": book_id,
                "page_id": page.page_id,
                "version_id": vid,
                "saved_at": meta["saved_at"],
                "reason": reason,
                "title": page.title,
                "page": page.model_dump(),
            },
            upsert=True,
        )
        # Keep latest 15 versions per page
        old_docs = list(
            self._versions.find({"book_id": book_id, "page_id": page.page_id}, {"_id": 1})
            .sort("saved_at", -1)
            .skip(15)
        )
        if old_docs:
            self._versions.delete_many({"_id": {"$in": [d["_id"] for d in old_docs]}})
        return meta

    def list_page_versions(self, book_id: str, page_id: str) -> List[Dict[str, Any]]:
        docs = list(
            self._versions.find(
                {"book_id": book_id, "page_id": page_id},
                {"_id": 0, "version_id": 1, "saved_at": 1, "reason": 1, "title": 1},
            ).sort("saved_at", -1)
        )
        return docs if docs else super().list_page_versions(book_id, page_id)

    def restore_page_version(self, book_id: str, page_id: str, version_id: str) -> Optional[PageData]:
        validate_safe_id(version_id, "version_id")
        doc = self._versions.find_one({"_id": f"{book_id}:{page_id}:{version_id}"})
        if doc and doc.get("page"):
            restored = PageData.model_validate(doc["page"])
            restored.book_id = book_id
            restored.page_id = page_id
            return self.save_page(restored)
        return super().restore_page_version(book_id, page_id, version_id)

    # ---------- Assets ----------

    def save_asset_metadata(self, asset: AssetMetadata) -> AssetMetadata:
        self._ensure_hydrated(asset.book_id)
        saved = super().save_asset_metadata(asset)
        all_assets = [a.model_dump() for a in super().list_assets(asset.book_id)]
        self._assets.replace_one({"_id": asset.book_id}, {"_id": asset.book_id, "items": all_assets}, upsert=True)
        return saved

    def list_assets(self, book_id: str) -> List[AssetMetadata]:
        self._ensure_hydrated(book_id)
        return super().list_assets(book_id)

    def delete_asset(self, book_id: str, asset_id: str) -> bool:
        self._ensure_hydrated(book_id)
        target = next((a for a in super().list_assets(book_id) if a.asset_id == asset_id), None)
        deleted = super().delete_asset(book_id, asset_id)
        if deleted:
            all_assets = [a.model_dump() for a in super().list_assets(book_id)]
            self._assets.replace_one({"_id": book_id}, {"_id": book_id, "items": all_assets}, upsert=True)
            if target and target.relative_path:
                self._delete_gridfs_file(book_id, target.relative_path)
        return deleted

    # ---------- Validation Reports ----------

    def save_validation_report(self, report: ValidationReport) -> ValidationReport:
        saved = super().save_validation_report(report)
        self._validations.replace_one(
            {"_id": saved.book_id},
            {"_id": saved.book_id, **saved.model_dump()},
            upsert=True,
        )
        return saved

    def get_validation_report(self, book_id: str) -> Optional[ValidationReport]:
        self._ensure_hydrated(book_id)
        return super().get_validation_report(book_id)
