from __future__ import annotations

import hashlib
import logging
import re
from pathlib import Path
from typing import Dict, List

logger = logging.getLogger(__name__)

WORDLESS_SUFFIX = (
    "wordless illustration, no text, no letters, no captions, no logos, no watermark, "
    "subject centered with margin around, full body visible, simple clean background"
)


def strip_text_from_brief(brief: str) -> str:
    """Removes quoted dialogue, titles, grade/unit/scene markers, and cover/text-prone props from an image brief."""
    cleaned = re.sub(r"sparkles shaped like the word\s*'[^']*'", "golden sparkles", brief or "", flags=re.IGNORECASE)
    cleaned = re.sub(r"stars?\s+labelled\s+[^.]+", "two big magic stars", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"(?:big\s+)?numerals?\s+(?:shown\s+clearly\s+on\s+the\s+caps|1\s+to\s+5[^.]*)", "small colourful caps", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r'"[^"]*"', "", cleaned)
    cleaned = re.sub(r"'[^']*'", "", cleaned)
    cleaned = re.sub(r"\s*\((?:story|worksheet|activity|dialogue|prompting|notes?|ref(?:erence)?)\)\s*", " ", cleaned, flags=re.IGNORECASE)
    # Remove metadata markers & cover-description phrases (FLUX-1-schnell ignores "NO text" and literally draws them!)
    cleaned = re.sub(r"\b(?:front\s+cover|back\s+cover|cover\s+page|unit\s+flow|learning\s+outcomes|publisher\s+information|overview\s+of|introducing)\b[^.,;]*", " ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\b(?:unit|grade|class|scene|chapter|part|lesson|page|module)\s*\d*\b(?:\s*&\s*\d+)?\s*[:\-–—]?\s*", " ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\b(?:chalk\s*boards?|black\s*boards?|white\s*boards?|bulletin\s*boards?|posters?|banners?|billboards?|sign\s*boards?|shop\s*signs?|signage|signs?|name\s*plates?|title\s*cards?|worksheets?|charts?|flashcards?|book\s*covers?|labels?|labelled|labeled|articles?)\b", " ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\b(?:market\s+)?(?:stalls?|bazaars?|shops?|booths?)\b", "simple wooden table under a plain striped cloth canopy", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\b(?:cinema|movie\s+theater|movie\s+theatre)\b", "red velvet curtain hall", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\b(?:each\s+)?(?:stone|square|block|card|ball|tile|sign|step)s?\s+(?:numbered|with\s+numbers|marked\s+with\s+numbers)[^.,;]*", "smooth colourful shapes", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\bnumbered\s+(?:hopscotch\s+grid|grid|stones?|squares?|blocks?|cards?|tiles?|steps?|path|line)\b", "colourful shapes", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\b(?:number\s+hopscotch\s+grid|hopscotch\s+grid|hopscotch|number\s+line)\b", "colourful stepping stones", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\b(?:title|caption|text|words?|letters?|numerals?|equations?|formulas?|grammar|english|maths?|mathematics)\s*[:\-]?\s*", " ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\bnumbers?\s+(?:up\s+to\s+\d+|from\s+\d+\s+to\s+\d+|\d+(?:\s*[-–,]\s*\d+)*)\b", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*,\s*,+", ", ", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip(" ,.;:-")


def build_flux_scene_prompt(
    scene_brief: str,
    characters_present: List[str],
    character_bible: Dict[str, str],
    style_prefix: str = "flat soft rounded shapes, thick friendly outlines, bright sunshine palette, child-friendly, no scary elements, children's picture book, square composition",
    text_position: str = "bottom",
) -> str:
    """
    Builds a strict, wordless FLUX prompt using only the descriptors of characters
    present in the scene (max 3) and explicit species/no-humans constraints.
    """
    parts: List[str] = [style_prefix.strip()]

    # Add up to 3 character descriptors in deterministic sorted order
    char_descs: List[str] = []
    has_human = False
    for name in sorted(characters_present)[:3]:
        desc = character_bible.get(name) or name
        if any(w in desc.lower() for w in ("girl", "boy", "child", "human", "parent", "teacher")):
            has_human = True
        char_descs.append(desc)

    if char_descs:
        parts.append("Characters: " + "; ".join(char_descs))
    if not has_human:
        parts.append("animal characters only, no humans")

    clean_brief = strip_text_from_brief(scene_brief)
    if clean_brief:
        parts.append(f"Scene: {clean_brief}")

    if text_position == "top":
        parts.append("keep the top 25% of the image calm and uncluttered sky or background, subject in the lower two thirds")
    elif text_position == "bottom":
        parts.append("keep the bottom 25% of the image calm and uncluttered ground or background, subject in the upper two thirds")

    parts.append(WORDLESS_SUFFIX)
    return ". ".join(parts)


def hash_prompt_seed(
    prompt: str,
    seed: int,
    width: int = 1024,
    height: int = 1024,
    steps: int = 4,
) -> str:
    raw = f"{prompt}::seed={seed}::w={width}::h={height}::steps={steps}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def check_image_has_text(image_path: Path) -> bool:
    """
    Runs OCR on a generated image to detect garbled baked-in text.
    Supports rapidocr_onnxruntime or pytesseract; returns False if neither is installed.
    """
    try:
        from rapidocr_onnxruntime import RapidOCR  # type: ignore

        ocr = RapidOCR()
        result, _ = ocr(str(image_path))
        if result:
            texts = [item[1] for item in result if len(item) > 1 and len(str(item[1]).strip()) >= 2]
            if texts:
                logger.warning("OCR detected text in %s: %s", image_path.name, texts)
                return True
        return False
    except ImportError:
        pass
    except Exception as exc:
        logger.debug("RapidOCR check failed: %s", exc)

    try:
        import pytesseract  # type: ignore
        from PIL import Image  # type: ignore

        txt = pytesseract.image_to_string(Image.open(image_path)).strip()
        if len(re.sub(r"[^A-Za-z0-9]", "", txt)) >= 3:
            logger.warning("Tesseract detected text in %s: %s", image_path.name, txt)
            return True
        return False
    except ImportError:
        return False
    except Exception as exc:
        logger.debug("Tesseract check failed: %s", exc)
        return False


class CloudflareQuotaExhaustedError(RuntimeError):
    """Raised immediately on HTTP 429 so the run stops without burning retries."""


def estimate_flux_neurons(steps: int = 4, num_images: int = 1) -> tuple[int, int]:
    """Rough neuron estimate for @cf/black-forest-labs/flux-1-schnell (~180 neurons/step)."""
    per_image = max(1, steps) * 180
    return per_image, per_image * max(0, num_images)


def get_cached_flux_image(
    cache_dir: Path, prompt: str, seed: int, width: int = 1024, height: int = 1024, steps: int = 4
) -> Path | None:
    key = hash_prompt_seed(prompt, seed, width=width, height=height, steps=steps)
    p = cache_dir / f"{key}.png"
    return p if p.exists() and p.stat().st_size > 0 else None


def save_cached_flux_image(
    cache_dir: Path, prompt: str, seed: int, data: bytes, width: int = 1024, height: int = 1024, steps: int = 4
) -> Path:
    cache_dir.mkdir(parents=True, exist_ok=True)
    p = cache_dir / f"{hash_prompt_seed(prompt, seed, width=width, height=height, steps=steps)}.png"
    p.write_bytes(data)
    return p


def filter_pages_by_range(pages: list, start_page: int | None = None, end_page: int | None = None) -> list:
    return [
        p for p in pages
        if (start_page is None or getattr(p, "number", 0) >= start_page)
        and (end_page is None or getattr(p, "number", 0) <= end_page)
    ]
