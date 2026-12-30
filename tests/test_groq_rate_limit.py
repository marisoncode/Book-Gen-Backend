import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.ai.groq_provider import GroqProvider


@pytest.mark.asyncio
async def test_groq_rotates_keys_and_models_on_429(monkeypatch):
    monkeypatch.setattr("app.services.ai.groq_provider.settings.GROQ_API_KEY", "k1")
    monkeypatch.setattr("app.services.ai.groq_provider.settings.GROQ_API_KEY_2", "k2")
    monkeypatch.setattr("app.services.ai.groq_provider.settings.DEFAULT_GROQ_MODEL", "openai/gpt-oss-120b")
    monkeypatch.setattr("app.services.ai.groq_provider.settings.GROQ_FALLBACK_MODEL", "qwen/qwen3.8-27b")

    r429 = MagicMock(status_code=429, headers={"Retry-After": "0.01"}, text="rate limit")
    r200 = MagicMock(
        status_code=200,
        json=lambda: {"choices": [{"message": {"content": '{"ok": true}'}}]},
    )

    mock_client = AsyncMock()
    mock_client.__aenter__.return_value = mock_client
    mock_client.post.side_effect = [r429, r429, r200]

    with patch("app.services.ai.groq_provider.httpx.AsyncClient", return_value=mock_client):
        prov = GroqProvider()
        res = await prov.generate_json("hello")
        assert res == {"ok": True}
        assert mock_client.post.call_count == 3
        # First call used gpt-oss with reasoning_effort="low"
        first_payload = mock_client.post.call_args_list[0].kwargs["json"]
        assert first_payload["reasoning_effort"] == "low"
        assert first_payload["max_tokens"] == 4096
