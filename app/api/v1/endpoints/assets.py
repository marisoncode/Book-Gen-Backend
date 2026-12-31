import uuid
from pathlib import Path
from typing import List
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel

from app.core.dependencies import get_storage
from app.schemas.book import AssetMetadata
from app.services.assets.asset_manager import create_or_reuse_illustration
from app.services.storage.base import ProjectStorage

router = APIRouter(prefix="/books/{book_id}/assets", tags=["assets"])


class GenerateAssetRequest(BaseModel):
    prompt: str
    asset_type: str = "illustration"


@router.post("/generate", response_model=AssetMetadata)
async def generate_asset(
    book_id: str,
    payload: GenerateAssetRequest,
    storage: ProjectStorage = Depends(get_storage),
):
    book = storage.get_book(book_id)
    if not book:
        raise HTTPException(status_code=404, detail="Book not found")
    return await create_or_reuse_illustration(
        storage,
        book,
        kind="custom_ai",
        prompt=payload.prompt,
        asset_type=payload.asset_type,
        force_regenerate=True,
    )


@router.get("", response_model=List[AssetMetadata])
def list_assets(book_id: str, storage: ProjectStorage = Depends(get_storage)):
    book = storage.get_book(book_id)
    if not book:
        raise HTTPException(status_code=404, detail="Book not found")
    assets = storage.list_assets(book_id)
    project_dir = storage.get_project_dir(book_id)
    existing_paths = {a.relative_path for a in assets}

    # Also surface unique book border and footer logo if present on disk
    border_file = project_dir / "assets" / "borders" / "book_border.svg"
    if border_file.exists() and "assets/borders/book_border.svg" not in existing_paths:
        assets.append(
            storage.save_asset_metadata(
                AssetMetadata(
                    asset_id="book_border",
                    book_id=book_id,
                    filename="book_border.svg",
                    asset_type="border",
                    source="generated_svg",
                    mime_type="image/svg+xml",
                    relative_path="assets/borders/book_border.svg",
                    prompt="Unique Master Book Border",
                )
            )
        )
    if book.config.footer_image_path and book.config.footer_image_path not in existing_paths:
        fpath = project_dir / book.config.footer_image_path
        if fpath.exists():
            ext = fpath.suffix.lower().lstrip(".")
            assets.append(
                storage.save_asset_metadata(
                    AssetMetadata(
                        asset_id="footer_logo",
                        book_id=book_id,
                        filename=fpath.name,
                        asset_type="image",
                        source="uploaded",
                        mime_type="image/svg+xml" if ext == "svg" else f"image/{ext}",
                        relative_path=book.config.footer_image_path,
                        prompt="Footer Logo",
                    )
                )
            )
    return assets


@router.post("/upload", response_model=AssetMetadata)
async def upload_asset(
    book_id: str,
    file: UploadFile = File(...),
    storage: ProjectStorage = Depends(get_storage),
):
    if not storage.get_book(book_id):
        raise HTTPException(status_code=404, detail="Book not found")
    ext = Path(file.filename or "asset.svg").suffix.lower()
    if ext not in {".svg", ".png", ".jpg", ".jpeg"}:
        raise HTTPException(status_code=400, detail="Only SVG, PNG, and JPG assets are supported.")

    data = await file.read()
    asset_id = f"asset_{uuid.uuid4().hex[:10]}"
    rel_path = f"assets/images/{asset_id}{ext}"
    project_dir = storage.get_project_dir(book_id)
    target = project_dir / rel_path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)

    meta = AssetMetadata(
        asset_id=asset_id,
        book_id=book_id,
        filename=file.filename or f"{asset_id}{ext}",
        asset_type="image",
        source="uploaded",
        mime_type="image/svg+xml" if ext == ".svg" else f"image/{ext.lstrip('.')}",
        relative_path=rel_path,
    )
    saved = storage.save_asset_metadata(meta)
    if hasattr(storage, "sync_project_files"):
        storage.sync_project_files(book_id)
    return saved


@router.get("/{asset_id}/file")
def get_asset_file(book_id: str, asset_id: str, storage: ProjectStorage = Depends(get_storage)):
    assets = storage.list_assets(book_id)
    asset = next((a for a in assets if a.asset_id == asset_id), None)
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")
    file_path = storage.get_project_dir(book_id) / asset.relative_path
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Asset file missing")
    return FileResponse(path=str(file_path), media_type=asset.mime_type)


@router.delete("/{asset_id}")
def delete_asset(book_id: str, asset_id: str, storage: ProjectStorage = Depends(get_storage)):
    if not storage.delete_asset(book_id, asset_id):
        raise HTTPException(status_code=404, detail="Asset not found")
    return {"deleted": True, "asset_id": asset_id}
