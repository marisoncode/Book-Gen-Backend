import asyncio
import json
from typing import Any, Dict
import httpx

from app.core.config import settings
from app.services.ai.base import AIProviderError, TextAIProvider


class AzureOpenAIProvider(TextAIProvider):
    """Azure OpenAI (v1 /chat/completions) fallback text & structured JSON provider."""

    provider_id = "azure_openai"

    def __init__(self, endpoint: str = "", api_key: str = "", model: str = ""):
        self.endpoint = (endpoint or settings.AZURE_OPENAI_ENDPOINT).strip().rstrip("/")
        self.api_key = (api_key or settings.AZURE_OPENAI_API_KEY).strip()
        self.model = model or settings.AZURE_OPENAI_MODEL

    def is_configured(self) -> bool:
        return bool(self.endpoint and self.api_key)

    async def generate_json(
        self,
        prompt: str,
        system_prompt: str = "",
        temperature: float = 0.4,
    ) -> Dict[str, Any]:
        if not self.is_configured():
            raise AIProviderError("Azure OpenAI endpoint/key not configured", retryable=False)

        url = f"{self.endpoint}/chat/completions"
        headers = {
            "api-key": self.api_key,
            "Content-Type": "application/json",
        }
        messages = []
        combined_lower = f"{system_prompt} {prompt}".lower()
        sys_txt = system_prompt.strip()
        if "json" not in combined_lower:
            sys_txt = f"{sys_txt}\n\nRespond with a valid JSON object.".strip()
        if sys_txt:
            messages.append({"role": "system", "content": sys_txt})
        messages.append({"role": "user", "content": prompt})

        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "response_format": {"type": "json_object"},
        }

        async with httpx.AsyncClient(timeout=45.0) as client:
            for attempt in range(2):
                resp = await client.post(url, headers=headers, json=payload)
                if resp.status_code == 200:
                    data = resp.json()
                    content = data["choices"][0]["message"]["content"]
                    return json.loads(content)
                if resp.status_code in (429, 503):
                    retry_after = float(resp.headers.get("Retry-After", "2") or 2)
                    if attempt == 0 and retry_after <= 10:
                        await asyncio.sleep(retry_after)
                        continue
                    raise AIProviderError(
                        f"Azure OpenAI rate-limited (HTTP {resp.status_code})",
                        retryable=True,
                        retry_after=retry_after,
                    )
                raise AIProviderError(
                    f"Azure OpenAI error HTTP {resp.status_code}: {resp.text[:300]}",
                    retryable=False,
                )
        raise AIProviderError("Azure OpenAI request failed")
