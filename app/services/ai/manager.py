import asyncio
import json
import logging
import time
from typing import Any, Dict, List, Optional, Tuple, Type

from pydantic import BaseModel, ValidationError

from app.core.config import settings
from app.services.ai.azure_openai_provider import AzureOpenAIProvider
from app.services.ai.base import AIProviderError, TextAIProvider
from app.services.ai.gemini_provider import GeminiProvider
from app.services.ai.groq_provider import GroqProvider
from app.services.ai.local_provider import LocalEducationalProvider

logger = logging.getLogger(__name__)


class AIService:
    """
    Manages text AI providers with:
    - per-book provider pinning (fall back only on failure with logging)
    - Pydantic schema validation + repair retry before switching providers
    - per-provider 429 rate-limit tracking and exponential backoff
    """

    def __init__(self) -> None:
        self.providers: Dict[str, TextAIProvider] = {
            # "gemini": GeminiProvider(),  # Removed per user request
            # "groq": GroqProvider(),  # Commented out to use Azure OpenAI instead
            # "groq_2": GroqProvider(api_key=settings.GROQ_API_KEY_2),
            "azure_openai": AzureOpenAIProvider(),
            "local": LocalEducationalProvider(),
        }
        self._pinned_by_book: Dict[str, str] = {}
        self._cooldown_until: Dict[str, float] = {}
        self._min_interval_sec: Dict[str, float] = {
            "gemini": 0.25,
            "groq": 0.25,
            "groq_2": 0.25,
            "azure_openai": 0.2,
        }
        self._last_call_at: Dict[str, float] = {}

    def get_pinned_provider(self, book_id: str) -> Optional[str]:
        return self._pinned_by_book.get(book_id)

    def clear_pin(self, book_id: str) -> None:
        self._pinned_by_book.pop(book_id, None)

    def select_provider(self, preferred: str = "auto", book_id: Optional[str] = None) -> TextAIProvider:
        if book_id and book_id in self._pinned_by_book:
            pinned = self._pinned_by_book[book_id]
            if pinned in self.providers and self.providers[pinned].is_configured():
                return self.providers[pinned]

        if preferred in self.providers and preferred != "auto":
            p = self.providers[preferred]
            if p.is_configured():
                if book_id:
                    self._pinned_by_book[book_id] = preferred
                return p
            logger.warning("Preferred provider %s is not configured; falling back.", preferred)

        for candidate_id in ("azure_openai", "groq", "groq_2", "local"):
            candidate = self.providers.get(candidate_id)
            if candidate and candidate.is_configured():
                if book_id:
                    self._pinned_by_book[book_id] = candidate_id
                return candidate
        return self.providers["local"]

    async def _respect_rate_limit(self, pid: str) -> None:
        now = time.monotonic()
        cd = self._cooldown_until.get(pid, 0.0)
        if cd > now:
            wait = min(cd - now, 8.0)
            await asyncio.sleep(wait)
        min_gap = self._min_interval_sec.get(pid, 0.0)
        last = self._last_call_at.get(pid, 0.0)
        if min_gap > 0 and (now - last) < min_gap:
            await asyncio.sleep(min_gap - (now - last))
        self._last_call_at[pid] = time.monotonic()

    async def _call_with_backoff(
        self,
        pid: str,
        prompt: str,
        system_prompt: str,
        max_retries: int = 2,
    ) -> Dict[str, Any]:
        provider = self.providers[pid]
        last_exc: Optional[Exception] = None
        for attempt in range(max_retries + 1):
            await self._respect_rate_limit(pid)
            try:
                return await provider.generate_json(prompt, system_prompt=system_prompt)
            except AIProviderError as exc:
                last_exc = exc
                if exc.retryable and attempt < max_retries:
                    delay = min(exc.retry_after or (1.0 * (2 ** attempt)), 8.0)
                    logger.warning(
                        "Provider %s hit rate-limit/retryable error (attempt %d/%d); backing off %.1fs: %s",
                        pid,
                        attempt + 1,
                        max_retries + 1,
                        delay,
                        exc,
                    )
                    self._cooldown_until[pid] = time.monotonic() + delay
                    await asyncio.sleep(delay)
                    continue
                if exc.retryable:
                    self._cooldown_until[pid] = time.monotonic() + min(exc.retry_after or 6.0, 15.0)
                raise
        raise last_exc or AIProviderError(f"Provider {pid} failed")

    async def generate_json_with_fallback(
        self,
        prompt: str,
        system_prompt: str = "",
        preferred: str = "auto",
        book_id: Optional[str] = None,
        schema_model: Optional[Type[BaseModel]] = None,
    ) -> Tuple[Optional[Dict[str, Any]], str]:
        """
        Attempts the pinned/preferred provider first, validates against schema_model if provided
        (with 1 repair retry on the same provider before falling back), and logs any fallback.
        """
        order: List[str] = []
        if preferred == "local":
            return None, "local"
        pinned = self._pinned_by_book.get(book_id) if book_id else None
        for candidate in (pinned, preferred):
            if (
                candidate
                and candidate in self.providers
                and candidate not in ("auto", "local")
                and candidate not in order
                and self.providers[candidate].is_configured()
            ):
                order.append(candidate)

        for pid in ("azure_openai", "groq", "groq_2"):
            prov = self.providers.get(pid)
            if pid not in order and prov and prov.is_configured():
                order.append(pid)

        effective_sys = system_prompt
        if schema_model is not None:
            schema_json = json.dumps(schema_model.model_json_schema(), ensure_ascii=False)
            effective_sys = (
                f"{system_prompt}\n\nJSON Schema (strictly adhere):\n{schema_json[:2500]}"
            ).strip()

        for pid in order:
            if pinned and pid != pinned:
                logger.warning("Book %s falling back from pinned provider %s to %s", book_id, pinned, pid)
            try:
                res = await self._call_with_backoff(pid, prompt, effective_sys)
                if schema_model is not None:
                    try:
                        validated = schema_model.model_validate(res)
                        res = validated.model_dump()
                    except (ValidationError, Exception) as verr:
                        logger.warning(
                            "Provider %s output failed Pydantic schema %s (%s); attempting repair retry.",
                            pid,
                            schema_model.__name__,
                            verr,
                        )
                        repair_prompt = (
                            f"{prompt}\n\nREPAIR REQUIRED: Previous JSON failed validation: {verr}. "
                            f"Return ONLY valid JSON matching schema {schema_model.__name__}."
                        )
                        res = await self._call_with_backoff(pid, repair_prompt, effective_sys)
                        validated = schema_model.model_validate(res)
                        res = validated.model_dump()

                if book_id and pid != pinned:
                    self._pinned_by_book[book_id] = pid
                return res, pid
            except AIProviderError as exc:
                logger.warning("AI provider %s failed: %s", pid, exc)
            except (ValidationError, Exception) as exc:
                logger.warning("Unexpected/validation error from AI provider %s: %s", pid, exc)

        return None, "local"


ai_service = AIService()
