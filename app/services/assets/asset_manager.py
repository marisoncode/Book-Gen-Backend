from __future__ import annotations

import base64
from io import BytesIO
import logging
import uuid
import zlib
from typing import Any, Dict, Optional

import httpx
from PIL import Image

from app.core.config import settings
from app.schemas.book import AssetMetadata, BookProject
from app.services.assets.svg_illustrations import build_diagram_svg, build_illustration_svg
from app.services.storage.base import ProjectStorage

logger = logging.getLogger(__name__)


def _build_art_directed_prompt(book: BookProject, kind: str, raw_prompt: str) -> str:
    """Builds a PURE POSITIVE visual prompt for FLUX-1-schnell (negation words like 'NO text' or 'NO banner' actually cause FLUX to draw text!)."""
    from app.services.assets.flux_image_service import strip_text_from_brief

    bible = book.analysis.book_bible if book.analysis else None
    clean_scene = strip_text_from_brief(raw_prompt or "")
    # Only inject character descriptors when that character actually appears in the scene
    char_descs = []
    if bible and bible.characters and clean_scene:
        sc_low = clean_scene.lower()
        for c in bible.characters[:4]:
            cname = str(c.get("name", "")).strip()
            if cname and cname.lower() in sc_low:
                char_descs.append(f"{cname} ({c.get('description', '')})")
    if not clean_scene:
        if bible and bible.characters:
            names = ", ".join(str(c.get("name", "")) for c in bible.characters[:3] if c.get("name"))
            clean_scene = f"cheerful children ({names}) exploring a sunny garden with colourful flowers and trees"
        else:
            clean_scene = "cheerful young children exploring a sunny park with trees, clouds, and colourful everyday objects"
    char_notes = (" " + "; ".join(char_descs) + ".") if char_descs else ""
    is_cover = "cover" in (kind or "").lower()
    if is_cover:
        style_line = (
            "Soft flat gouache children's picture-book illustration, warm sunny pastel palette, "
            "gentle rounded shapes, joyful expression, generous open empty sky background around centered subjects, "
            "pure visual artwork only, clean empty sky above and clean empty grass below."
        )
    else:
        style_line = (
            "Cute flat vector spot illustration on a solid soft cream background, "
            "warm friendly rounded shapes, crisp clean silhouettes, centered medium-large scene filling about 65% of the frame, pure visual painting only."
        )
    return f"{style_line}{char_notes} {clean_scene}."


def _book_illustration_seed(book_id: str) -> int:
    """Deterministic per-book seed so all illustrations share consistent lighting/rendering."""
    return (zlib.crc32(book_id.encode("utf-8")) % 2147483647) or 42


def _upscale_if_low_res(img_bytes: bytes, min_dim: int = 1024) -> bytes:
    """Upscales raster images below min_dim px using Lanczos resampling for crisp print DPI."""
    try:
        with Image.open(BytesIO(img_bytes)) as im:
            w, h = im.size
            if min(w, h) >= min_dim:
                return img_bytes
            scale = min_dim / max(1, min(w, h))
            new_size = (max(1, int(round(w * scale))), max(1, int(round(h * scale))))
            upscaled = im.resize(new_size, Image.Resampling.LANCZOS)
            out = BytesIO()
            fmt = im.format or "PNG"
            upscaled.save(out, format=fmt)
            return out.getvalue()
    except Exception:
        return img_bytes


def _resolve_book_illustration_mode(book: BookProject, storage: ProjectStorage, cf_configured: bool) -> str:
    """Locks one illustration mode ('cloudflare' or 'svg') per book."""
    bp = dict(book.config.reference_blueprint or {})
    locked_mode = bp.get("illustration_mode")
    if locked_mode in ("cloudflare", "svg"):
        return locked_mode
    if book.config.image_provider == "svg":
        mode = "svg"
    elif book.config.image_provider in ("auto", "cloudflare") and cf_configured:
        mode = "cloudflare"
    else:
        mode = "svg"
    bp["illustration_mode"] = mode
    book.config.reference_blueprint = bp
    try:
        storage.update_book(book)
    except Exception:
        pass
    return mode


async def create_or_reuse_illustration(
    storage: ProjectStorage,
    book: BookProject,
    *,
    kind: str,
    prompt: str,
    asset_type: str = "illustration",
    diagram_data: Optional[Dict[str, Any]] = None,
    character_tag: Optional[str] = None,
    force_regenerate: bool = False,
) -> AssetMetadata:
    """
    Creates (or reuses cached) visual asset for a page.
    - Diagrams -> crisp editable vector SVG.
    - Coloring pages -> clean black-and-white line-art SVG.
    - Story/Cover/Concept illustrations -> Cloudflare Workers AI FLUX (2-account failover)
      when configured, with programmatic SVG fallback if unavailable.
    """
    if not force_regenerate:
        existing = storage.list_assets(book.book_id)
        for asset in existing:
            if asset.prompt == prompt and asset.asset_type == asset_type and asset.approved:
                return asset

    project_dir = storage.get_project_dir(book.book_id)
    asset_id = f"asset_{uuid.uuid4().hex[:10]}"

    if asset_type == "diagram" and diagram_data is not None:
        svg_str = build_diagram_svg(
            diagram_data,
            primary_color=book.config.primary_color,
            secondary_color=book.config.secondary_color,
        )
        rel_path = f"assets/diagrams/{asset_id}.svg"
        target = project_dir / rel_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(svg_str, encoding="utf-8")
        meta = AssetMetadata(
            asset_id=asset_id,
            book_id=book.book_id,
            filename=f"{asset_id}.svg",
            asset_type="diagram",
            source="generated_svg",
            mime_type="image/svg+xml",
            relative_path=rel_path,
            prompt=prompt,
            character_tag=character_tag,
        )
        return storage.save_asset_metadata(meta)

    cf_configured = bool(
        (settings.CLOUDFLARE_API_TOKEN.strip() and settings.CLOUDFLARE_ACCOUNT_ID.strip())
        or (settings.CLOUDFLARE_API_TOKEN_2.strip() and settings.CLOUDFLARE_ACCOUNT_ID_2.strip())
    )

    mode = _resolve_book_illustration_mode(book, storage, cf_configured)
    seed = _book_illustration_seed(book.book_id)

    if mode == "cloudflare" and cf_configured and kind != "nature_coloring_scene":
        art_prompt = _build_art_directed_prompt(book, kind, prompt)
        try:
            img_bytes = await _try_cloudflare_image(art_prompt, seed=seed)
            if img_bytes:
                img_bytes = _upscale_if_low_res(img_bytes, min_dim=1024)
                rel_path = f"assets/illustrations/{asset_id}.png"
                target = project_dir / rel_path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(img_bytes)
                meta = AssetMetadata(
                    asset_id=asset_id,
                    book_id=book.book_id,
                    filename=f"{asset_id}.png",
                    asset_type=asset_type,
                    source="generated_ai_flux",
                    mime_type="image/png",
                    relative_path=rel_path,
                    prompt=prompt,
                    character_tag=character_tag,
                )
                return storage.save_asset_metadata(meta)
        except Exception as exc:
            logger.warning("Cloudflare FLUX image generation failed, falling back to SVG: %s", exc)

    svg_str = build_illustration_svg(
        kind=kind,
        primary_color=book.config.primary_color,
        secondary_color=book.config.secondary_color,
    )
    rel_path = f"assets/illustrations/{asset_id}.svg"
    target = project_dir / rel_path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(svg_str, encoding="utf-8")
    meta = AssetMetadata(
        asset_id=asset_id,
        book_id=book.book_id,
        filename=f"{asset_id}.svg",
        asset_type=asset_type,
        source="generated_svg",
        mime_type="image/svg+xml",
        relative_path=rel_path,
        prompt=prompt,
        character_tag=character_tag,
    )
    return storage.save_asset_metadata(meta)


async def _try_cloudflare_image(prompt: str, seed: Optional[int] = None) -> Optional[bytes]:
    accounts = [
        (settings.CLOUDFLARE_ACCOUNT_ID.strip(), settings.CLOUDFLARE_API_TOKEN.strip()),
        (settings.CLOUDFLARE_ACCOUNT_ID_2.strip(), settings.CLOUDFLARE_API_TOKEN_2.strip()),
    ]
    async with httpx.AsyncClient(timeout=60.0) as client:
        for account_id, token in accounts:
            if not account_id or not token:
                continue
            url = (
                f"https://api.cloudflare.com/client/v4/accounts/{account_id}"
                f"/ai/run/{settings.DEFAULT_CLOUDFLARE_IMAGE_MODEL}"
            )
            headers = {"Authorization": f"Bearer {token}"}
            try:
                payload: Dict[str, Any] = {"prompt": prompt}
                if seed is not None:
                    payload["seed"] = seed
                resp = await client.post(url, headers=headers, json=payload)
                if resp.status_code == 400 and "seed" in payload:
                    payload.pop("seed", None)
                    resp = await client.post(url, headers=headers, json=payload)
                if resp.status_code == 200:
                    ctype = resp.headers.get("content-type", "")
                    if ctype.startswith("image/"):
                        return resp.content
                    if "application/json" in ctype:
                        data = resp.json()
                        b64 = (data.get("result") or {}).get("image")
                        if b64:
                            return base64.b64decode(b64)
                logger.warning("Cloudflare account %s returned HTTP %s: %s", account_id[:6], resp.status_code, resp.text[:200])
            except Exception as exc:
                logger.warning("Cloudflare account %s failed: %s", account_id[:6], exc)
    return None
