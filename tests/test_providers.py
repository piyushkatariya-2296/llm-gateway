"""Unit tests for GeminiProvider and OpenAICompatibleProvider."""

from unittest.mock import AsyncMock, MagicMock, patch
import httpx
import pytest

from app.models.schemas import Message
from app.providers.gemini import GeminiProvider
from app.providers.openai_compatible import OpenAICompatibleProvider


def _mock_async_client(response_json: dict, status_code: int = 200) -> MagicMock:
    request = httpx.Request("POST", "https://api.example.com")
    response = httpx.Response(status_code=status_code, json=response_json, request=request)
    mock_client = AsyncMock()
    mock_client.post = AsyncMock(return_value=response)
    mock_client.get = AsyncMock(return_value=response)
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=False)
    return mock_client


class TestGeminiProvider:
    """Tests for GeminiProvider with mocked httpx responses."""

    def test_convert_messages_to_gemini_format(self):
        provider = GeminiProvider(name="gemini", api_key="test-key")
        messages = [
            Message(role="user", content="Hi"),
            Message(role="assistant", content="Hello!"),
            Message(role="user", content="How are you?"),
        ]

        converted = provider._convert_messages_to_gemini_format(messages)
        assert converted == {
            "contents": [
                {"role": "user", "parts": [{"text": "Hi"}]},
                {"role": "model", "parts": [{"text": "Hello!"}]},
                {"role": "user", "parts": [{"text": "How are you?"}]},
            ]
        }

    @pytest.mark.asyncio
    async def test_complete_success(self):
        provider = GeminiProvider(
            name="gemini",
            api_key="test-key",
            cost_per_1k_input=0.0,
            cost_per_1k_output=0.0,
        )
        payload = {
            "candidates": [{"content": {"parts": [{"text": "Gemini reply"}]}}],
            "usageMetadata": {"promptTokenCount": 12, "candidatesTokenCount": 8},
        }
        mock_client = _mock_async_client(payload, status_code=200)

        with patch("app.providers.gemini.httpx.AsyncClient", return_value=mock_client):
            reply, input_tokens, output_tokens = await provider.complete(
                messages=[Message(role="user", content="Hi")],
                model="gemini-1.5-flash",
                max_tokens=100,
                temperature=0.5,
            )

        assert reply == "Gemini reply"
        assert input_tokens == 12
        assert output_tokens == 8
        assert provider.estimate_cost(input_tokens, output_tokens) == 0.0

    @pytest.mark.asyncio
    async def test_complete_empty_candidates_raises(self):
        provider = GeminiProvider(name="gemini", api_key="test-key")
        mock_client = _mock_async_client({"candidates": []}, status_code=200)

        with patch("app.providers.gemini.httpx.AsyncClient", return_value=mock_client):
            with pytest.raises(ValueError, match="No candidates"):
                await provider.complete(
                    messages=[Message(role="user", content="Hi")],
                    model="gemini-1.5-flash",
                )

    @pytest.mark.asyncio
    async def test_health_check(self):
        provider = GeminiProvider(name="gemini", api_key="test-key")
        ok_client = _mock_async_client({"models": []}, status_code=200)
        with patch("app.providers.gemini.httpx.AsyncClient", return_value=ok_client):
            assert await provider.health_check() is True

        err_client = _mock_async_client({"error": "unauthorized"}, status_code=401)
        with patch("app.providers.gemini.httpx.AsyncClient", return_value=err_client):
            assert await provider.health_check() is False


class TestOpenAICompatibleProvider:
    """Tests for OpenAICompatibleProvider (Groq/OpenRouter) with mocked httpx."""

    @pytest.mark.asyncio
    async def test_complete_success_and_cost(self):
        provider = OpenAICompatibleProvider(
            name="groq",
            api_key="test-groq-key",
            base_url="https://api.groq.com/openai/v1/",
            cost_per_1k_input=0.0001,
            cost_per_1k_output=0.0002,
        )
        assert provider.base_url == "https://api.groq.com/openai/v1"

        payload = {
            "choices": [{"message": {"content": "Groq reply"}}],
            "usage": {"prompt_tokens": 500, "completion_tokens": 250},
        }
        mock_client = _mock_async_client(payload, status_code=200)

        with patch("app.providers.openai_compatible.httpx.AsyncClient", return_value=mock_client):
            reply, input_tokens, output_tokens = await provider.complete(
                messages=[Message(role="user", content="Write code")],
                model="mixtral-8x7b-32768",
                max_tokens=200,
            )

        assert reply == "Groq reply"
        assert input_tokens == 500
        assert output_tokens == 250
        # 0.5 * 0.0001 + 0.25 * 0.0002 = 0.0001
        assert provider.estimate_cost(input_tokens, output_tokens) == pytest.approx(0.0001)

    @pytest.mark.asyncio
    async def test_complete_http_error_raises(self):
        provider = OpenAICompatibleProvider(
            name="groq",
            api_key="bad-key",
            base_url="https://api.groq.com/openai/v1",
        )
        mock_client = _mock_async_client({"error": "unauthorized"}, status_code=401)

        with patch("app.providers.openai_compatible.httpx.AsyncClient", return_value=mock_client):
            with pytest.raises(httpx.HTTPStatusError):
                await provider.complete(
                    messages=[Message(role="user", content="Hi")],
                    model="mixtral-8x7b-32768",
                )

    @pytest.mark.asyncio
    async def test_health_check(self):
        provider = OpenAICompatibleProvider(
            name="groq",
            api_key="test-key",
            base_url="https://api.groq.com/openai/v1",
        )
        ok_client = _mock_async_client({"data": []}, status_code=200)
        with patch("app.providers.openai_compatible.httpx.AsyncClient", return_value=ok_client):
            assert await provider.health_check() is True
