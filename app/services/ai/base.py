from abc import ABC, abstractmethod
from typing import Any, Dict, Optional


class AIProviderError(Exception):
    def __init__(self, message: str, retryable: bool = False, retry_after: Optional[float] = None):
        super().__init__(message)
        self.retryable = retryable
        self.retry_after = retry_after


class TextAIProvider(ABC):
    provider_id: str = "base"

    @abstractmethod
    def is_configured(self) -> bool: ...

    @abstractmethod
    async def generate_json(
        self,
        prompt: str,
        system_prompt: str = "",
        temperature: float = 0.4,
    ) -> Dict[str, Any]: ...
