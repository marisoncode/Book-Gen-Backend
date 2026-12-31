"""High-resolution print-ready 3D full-body character cutouts (~1.4 MB lossless PNG vs. 22.87 MB cutout/).

Embeds full native resolution (~1000 px tall, 620-980 DPI at 27-40 mm print size)
as lossless PNG data URIs with zero PDF filter-rasterization blur.
"""
from __future__ import annotations

import base64
import html
import re
from functools import lru_cache
from pathlib import Path
from typing import List

_CHAR_DIR = Path(__file__).resolve().parents[2] / "static" / "characters"

_CHAR_PNG_FILES = {
    "boy": ("boy_full_body.png", "Smiling boy waving"),
    "girl": ("girl_full_body.png", "Smiling girl in pink dress"),
    "girl_braids": ("girl_braids_full_body.png", "Smiling girl with braided pigtails"),
}

_BOY_RE = re.compile(
    r"\b(?:boy|boys|lad|chandru|arun|ravi|ramu?|raju|kavi|sam|tom|ben|max|leo)\b",
    flags=re.IGNORECASE,
)
_GIRL_BRAIDS_RE = re.compile(
    r"\b(?:pavi|sona|roja|maya|priya|anita|kavya|divya)\b",
    flags=re.IGNORECASE,
)
_GIRL_RE = re.compile(
    r"\b(?:girl|girls|janu|meera|sara|rita|mia|lily|anna|emma)\b",
    flags=re.IGNORECASE,
)


@lru_cache(maxsize=8)
def _load_char_png_b64(kind: str) -> str:
    fname, _ = _CHAR_PNG_FILES.get(kind, _CHAR_PNG_FILES["boy"])
    path = _CHAR_DIR / fname
    if not path.exists():
        return ""
    return base64.b64encode(path.read_bytes()).decode("ascii")


def render_character_svg(kind: str, height_mm: float = 27.0, uid: str = "") -> str:
    """Returns a full-resolution lossless 3D PNG character <img> embedded inline for crisp 300-980 DPI print."""
    key = (kind or "boy").strip().lower()
    if key not in _CHAR_PNG_FILES:
        key = "girl" if "girl" in key else "boy"
    b64 = _load_char_png_b64(key)
    if not b64:
        return ""
    _, alt = _CHAR_PNG_FILES[key]
    return (
        f'<img class="wb-char-3d" src="data:image/png;base64,{b64}" alt="{html.escape(alt, quote=True)}" '
        f'style="height:{height_mm:.1f}mm;width:auto;display:block;flex-shrink:0;border:none;border-radius:0;background:transparent;" />'
    )


def detect_characters_in_text(text: str, max_count: int = 2) -> List[str]:
    """Detects boy and/or girl character kinds mentioned in plain text (case-insensitive word boundaries)."""
    t = (text or "").strip()
    if not t:
        return []
    found: List[str] = []
    if _BOY_RE.search(t):
        found.append("boy")
    if _GIRL_RE.search(t):
        found.append("girl")
    elif _GIRL_BRAIDS_RE.search(t):
        found.append("girl_braids")
    return found[:max(1, max_count)]


def build_character_strip_html(kinds: List[str], height_mm: float = 38.0, uid_prefix: str = "story") -> str:
    """Renders 1 or 2 friendly 3D full-body kid cutouts in a centered translucent showcase strip."""
    if not kinds:
        return ""
    imgs = [
        render_character_svg(k, height_mm=height_mm, uid=f"{uid_prefix}{i}")
        for i, k in enumerate(kinds[:2])
    ]
    imgs = [s for s in imgs if s]
    if not imgs:
        return ""
    return (
        '<div class="wb-char-strip" style="display:flex;justify-content:center;align-items:flex-end;'
        'gap:8mm;padding:2mm 4mm;margin:0 auto 2mm;border-radius:14px;'
        'background:linear-gradient(180deg,rgba(224,242,254,0.55) 0%,rgba(241,245,249,0.35) 100%);">'
        + "".join(imgs)
        + "</div>"
    )
