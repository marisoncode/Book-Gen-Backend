"""VisualSpec schema and automatic counting-phrase conversion."""
from __future__ import annotations

import re
from typing import Any, Dict, Literal, Optional

from pydantic import BaseModel, Field

COUNTING_PHRASE_RE = re.compile(r"\b(\d{1,3})\s+([a-zA-Z]{3,16}s?)\b")


class VisualSpec(BaseModel):
    type: Literal["procedural", "sprite_group", "scene", "guide", "none"] = "none"
    name: str = ""
    params: Dict[str, Any] = Field(default_factory=dict)
    mode: Literal["show", "blank", "partial"] = "show"
    prompt: Optional[str] = None


def normalize_visual_spec(spec: VisualSpec) -> VisualSpec:
    """Convert any 'scene' whose prompt contains a counting phrase (e.g. '12 apples') to sprite_group."""
    if spec.type != "scene":
        return spec
    prompt = str(spec.prompt or spec.params.get("prompt") or "")
    m = COUNTING_PHRASE_RE.search(prompt)
    if not m:
        return spec
    count = int(m.group(1))
    obj_name = m.group(2).lower().rstrip("s")
    return VisualSpec(
        type="sprite_group",
        name=obj_name,
        params={"count": count, "per_row": min(5, max(1, count))},
        mode=spec.mode,
    )
