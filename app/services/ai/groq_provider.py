import asyncio
import json
import logging
from typing import Any, Dict, List, Tuple
import httpx

from app.core.config import settings
from app.services.ai.base import AIProviderError, TextAIProvider

logger = logging.getLogger(__name__)


class GroqProvider(TextAIProvider):
    provider_id = "groq"

    def __init__(self, api_key: str = "", model: str = ""):
        self.api_key = (api_key or settings.GROQ_API_KEY).strip()
        self.model = model or settings.DEFAULT_GROQ_MODEL

    def is_configured(self) -> bool:
        return bool(self.api_key or getattr(settings, "GROQ_API_KEY_2", "").strip())

    def _build_matrix(self) -> List[Tuple[str, str, str]]:
        """Return ordered (key_label, api_key, model) pairs for fallback rotation."""
        primary_key = self.api_key or getattr(settings, "GROQ_API_KEY", "").strip()
        secondary_key = getattr(settings, "GROQ_API_KEY_2", "").strip()
        primary_model = self.model or getattr(settings, "DEFAULT_GROQ_MODEL", "openai/gpt-oss-120b")
        fallback_model = getattr(settings, "GROQ_FALLBACK_MODEL", "qwen/qwen3.8-27b")

        keys: List[Tuple[str, str]] = []
        if primary_key:
            keys.append(("primary", primary_key))
        if secondary_key and secondary_key != primary_key:
            keys.append(("secondary", secondary_key))

        models: List[str] = [primary_model]
        if fallback_model and fallback_model != primary_model:
            models.append(fallback_model)

        matrix: List[Tuple[str, str, str]] = []
        for label, key in keys:
            for mdl in models:
                matrix.append((label, key, mdl))
        return matrix

    async def generate_json(
        self,
        prompt: str,
        system_prompt: str = "",
        temperature: float = 0.4,
        max_tokens: int = 4096,
    ) -> Dict[str, Any]:
        matrix = self._build_matrix()
        if not matrix:
            raise AIProviderError("GROQ_API_KEY is not configured", retryable=False)

        url = "https://api.groq.com/openai/v1/chat/completions"
        messages: List[Dict[str, str]] = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        backoff_schedule = [3.0, 6.0, 12.0, 24.0]
        last_retry_after: float | None = None

        async with httpx.AsyncClient(timeout=45.0) as client:
            for round_idx in range(len(backoff_schedule) + 1):
                for key_label, key, mdl in matrix:
                    headers = {
                        "Authorization": f"Bearer {key}",
                        "Content-Type": "application/json",
                    }
                    payload: Dict[str, Any] = {
                        "model": mdl,
                        "messages": messages,
                        "temperature": temperature,
                        "max_tokens": max_tokens,
                        "response_format": {"type": "json_object"},
                    }
                    if "gpt-oss" in mdl.lower():
                        payload["reasoning_effort"] = "low"

                    logger.info(
                        "Groq request: key=%s model=%s round=%d",
                        key_label,
                        mdl,
                        round_idx + 1,
                    )
                    resp = await client.post(url, headers=headers, json=payload)
                    if resp.status_code == 200:
                        data = resp.json()
                        content = data["choices"][0]["message"]["content"]
                        return json.loads(content)

                    if resp.status_code in (429, 503):
                        ra_raw = resp.headers.get("Retry-After")
                        try:
                            last_retry_after = float(ra_raw) if ra_raw else None
                        except ValueError:
                            last_retry_after = None
                        logger.warning(
                            "Groq HTTP %d: key=%s model=%s round=%d retry_after=%s",
                            resp.status_code,
                            key_label,
                            mdl,
                            round_idx + 1,
                            ra_raw or "none",
                        )
                        continue

                    raise AIProviderError(
                        f"Groq API error HTTP {resp.status_code}: {resp.text[:300]}",
                        retryable=False,
                    )

                if round_idx < len(backoff_schedule):
                    wait_s = last_retry_after if (last_retry_after and last_retry_after > 0) else backoff_schedule[round_idx]
                    logger.warning(
                        "All Groq (key, model) pairs rate-limited; backing off %.1fs before round %d",
                        wait_s,
                        round_idx + 2,
                    )
                    await asyncio.sleep(wait_s)

        raise AIProviderError(
            "Groq rate-limited across all keys/models after retries (HTTP 429)",
            retryable=True,
            retry_after=last_retry_after,
        )
