import asyncio
import json
import logging
from typing import Any, Dict
import httpx

from app.core.config import settings
from app.services.ai.base import AIProviderError, TextAIProvider

logger = logging.getLogger(__name__)


class GeminiProvider(TextAIProvider):
    provider_id = "gemini"

    def __init__(self, api_key: str = "", model: str = ""):
        self.api_key = (api_key or settings.GEMINI_API_KEY).strip()
        self.model = model or settings.DEFAULT_GEMINI_MODEL

    def is_configured(self) -> bool:
        return bool(self.api_key)

    async def generate_json(
        self,
        prompt: str,
        system_prompt: str = "",
        temperature: float = 0.4,
    ) -> Dict[str, Any]:
        if not self.is_configured():
            raise AIProviderError("GEMINI_API_KEY is not configured", retryable=False)

        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model}:generateContent"
        )
        contents = []
        if system_prompt:
            contents.append({"role": "user", "parts": [{"text": f"System instructions:\n{system_prompt}"}]})
            contents.append({"role": "model", "parts": [{"text": "Understood. I will follow these instructions and return valid JSON."}]})
        contents.append({"role": "user", "parts": [{"text": prompt}]})

        payload = {
            "contents": contents,
            "generationConfig": {
                "temperature": temperature,
                "responseMimeType": "application/json",
            },
        }

        max_attempts = 2
        async with httpx.AsyncClient(timeout=45.0) as client:
            for attempt in range(max_attempts):
                resp = await client.post(url, json=payload, headers={"x-goog-api-key": self.api_key})
                if resp.status_code == 200:
                    data = resp.json()
                    text = data["candidates"][0]["content"]["parts"][0]["text"]
                    return json.loads(text)
                if resp.status_code in (429, 503):
                    retry_after = float(resp.headers.get("Retry-After", "2") or 2)
                    if attempt < max_attempts - 1 and retry_after <= 10:
                        await asyncio.sleep(retry_after)
                        continue
                    raise AIProviderError(
                        f"Gemini rate-limited or unavailable (HTTP {resp.status_code})",
                        retryable=True,
                        retry_after=retry_after,
                    )
                raise AIProviderError(
                    f"Gemini API error HTTP {resp.status_code}: {resp.text[:300]}",
                    retryable=False,
                )
        raise AIProviderError("Gemini request failed after retries")
