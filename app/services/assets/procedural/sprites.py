"""Sprite group cache and exact-N inline SVG placement."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from app.services.gallery.cutout import remove_flat_background

SpriteGenerator = Callable[[str, Path], Path]


def ensure_sprite_cached(
    sprite_dir: Path,
    name: str,
    generator_fn: Optional[SpriteGenerator] = None,
) -> tuple[Path, bool]:
    """Return (sprite_png_path, was_created). Generates ONCE and caches forever."""
    sprite_dir.mkdir(parents=True, exist_ok=True)
    safe_name = name.strip().lower().replace(" ", "_")
    dst_png = sprite_dir / f"{safe_name}.png"
    manifest_path = sprite_dir / "manifest.json"

    if dst_png.exists():
        return dst_png, False

    if generator_fn is None:
        raise FileNotFoundError(f"Sprite '{safe_name}' missing and no generator_fn provided.")

    raw_path = sprite_dir / f"{safe_name}_raw.png"
    generator_fn(safe_name, raw_path)
    remove_flat_background(raw_path, dst_png)
    if raw_path.exists():
        raw_path.unlink()

    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}
    manifest[safe_name] = {"file": dst_png.name}
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return dst_png, True


def render_sprite_group_svg(
    name: str,
    count: int,
    per_row: int = 5,
    href: str = "",
) -> str:
    """Render EXACTLY `count` copies of a sprite in neat rows as inline SVG."""
    n = max(0, int(count))
    cols = max(1, int(per_row))
    rows = max(1, (n + cols - 1) // cols) if n > 0 else 1
    w = cols * 36 + 16
    h = rows * 36 + 16
    img_href = href or f"{name}.png"
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" data-renderer="sprite_group" data-name="{name}" data-count="{n}">']
    for i in range(n):
        r, c = i // cols, i % cols
        x, y = 8 + c * 36, 8 + r * 36
        parts.append(f'<image href="{img_href}" x="{x}" y="{y}" width="30" height="30" data-sprite-idx="{i}" />')
    parts.append("</svg>")
    return "".join(parts)
