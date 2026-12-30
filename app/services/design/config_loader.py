from __future__ import annotations

from pathlib import Path
from typing import Any, Dict
import yaml

CONFIG_DIR = Path(__file__).resolve().parents[3] / "config"


def _load_yaml(filename: str) -> Dict[str, Any]:
    path = CONFIG_DIR / filename
    if not path.exists():
        return {}
    with path.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def get_age_preset(age_group: str = "6-8") -> Dict[str, Any]:
    data = _load_yaml("age_groups.yaml").get("presets", {})
    key = age_group.strip()
    if key in data:
        return data[key]
    return data.get("6-8", {"body_pt": 19, "line_height": 1.6, "image_share_min": 0.55, "image_share_max": 0.65})


def get_page_size(size_key: str = "8.5x8.5") -> Dict[str, Any]:
    cfg = _load_yaml("page_sizes.yaml")
    sizes = cfg.get("sizes", {})
    default_key = cfg.get("default", "8.5x8.5")
    return sizes.get(size_key) or sizes.get(default_key, {"width_in": 8.5, "height_in": 8.5})


def get_theme_preset(theme_name: str = "Playful Kids") -> Dict[str, Any]:
    cfg = _load_yaml("themes.yaml")
    themes = cfg.get("themes", {})
    return {
        "typography": cfg.get("typography", {}),
        **(themes.get(theme_name) or themes.get("Playful Kids", {})),
    }
