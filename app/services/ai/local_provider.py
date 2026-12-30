import re
from typing import Any, Dict, List
from app.services.ai.base import TextAIProvider


class LocalEducationalProvider(TextAIProvider):
    """
    Deterministic, zero-cost local educational content & planning fallback.
    Ensures the full application works offline or without paid API keys.
    """

    provider_id = "local"

    def is_configured(self) -> bool:
        return True

    async def generate_json(
        self,
        prompt: str,
        system_prompt: str = "",
        temperature: float = 0.4,
    ) -> Dict[str, Any]:
        # Local provider is invoked via specialized structured helpers in planner/content services
        # when external LLM APIs are unavailable. Returning a minimal envelope here.
        sentences = [s.strip() for s in re.split(r"[.!?]+", prompt) if len(s.strip()) > 15]
        return {
            "provider": "local",
            "summary": sentences[0] if sentences else prompt[:200],
            "key_points": sentences[:5],
        }


def extract_keywords(text: str, limit: int = 8) -> List[str]:
    stop = {
        "the", "and", "for", "with", "that", "this", "from", "into", "about",
        "what", "when", "where", "which", "your", "their", "have", "will",
        "kids", "book", "page", "pages", "create", "educational", "short",
    }
    words = re.findall(r"[A-Za-z]{4,}", text.lower())
    seen = []
    for w in words:
        if w not in stop and w not in seen:
            seen.append(w)
        if len(seen) >= limit:
            break
    return seen
