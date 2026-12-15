"""End-to-end integration tests for the LLM Gateway FastAPI app."""

from fastapi.testclient import TestClient
import httpx
import pytest

from app.api.main import app
from app.api.middleware.auth import AuthService, set_auth_service
from app.api.middleware.rate_limit import RateLimiter, set_rate_limiter
from app.api.routes import chat, health
from app.models.database import RequestLog
from app.services.circuit_breaker import CircuitBreaker, CircuitState
from app.services.health import HealthService
from app.services.logger import RequestLogger
from app.services.orchestrator import RequestOrchestrator
from app.services.router import RequestRouter
from tests.conftest import MockLLMProvider


@pytest.fixture
def gateway_client(in_memory_db, sample_routing_rules, sample_provider_configs):
    """Create a TestClient wired with mocked providers and in-memory DB."""
    gemini_mock = MockLLMProvider(
        name="gemini",
        reply="Hello from Gemini!",
        input_tokens=10,
        output_tokens=15,
        cost_per_1k_input=0.0,
        cost_per_1k_output=0.0,
    )
    groq_mock = MockLLMProvider(
        name="groq",
        reply="Hello from Groq!",
        input_tokens=50,
        output_tokens=100,
        cost_per_1k_input=0.0001,
        cost_per_1k_output=0.0002,
    )
    providers = {"gemini": gemini_mock, "groq": groq_mock}
    router = RequestRouter(sample_routing_rules, sample_provider_configs)
    circuit_breaker = CircuitBreaker(failure_threshold=2, cooldown_seconds=60, success_threshold=1)
    logger = RequestLogger()
    orchestrator = RequestOrchestrator(
        providers=providers,
        router=router,
        circuit_breaker=circuit_breaker,
        logger=logger,
        provider_configs=sample_provider_configs,
    )
    health_service = HealthService(circuit_breaker=circuit_breaker)

    chat.set_orchestrator(orchestrator)
    health.set_health_service(health_service, ["gemini", "groq"])
    set_auth_service(AuthService(valid_keys=["test-api-key"]))
    set_rate_limiter(RateLimiter(requests_per_minute=20, enabled=True))

    client = TestClient(app)
    yield client, gemini_mock, groq_mock, circuit_breaker, in_memory_db

    set_auth_service(None)
    set_rate_limiter(None)


class TestGatewayIntegration:
    """Integration tests covering routing, fallback, logging, auth, stats, health, and rate limits."""

    def test_chat_routing_and_database_logging(self, gateway_client):
        client, gemini_mock, groq_mock, _, db = gateway_client
        headers = {"X-API-Key": "test-api-key"}

        # Short prompt -> gemini
        resp1 = client.post(
            "/v1/chat",
            json={"messages": [{"role": "user", "content": "Hi there!"}], "model": "auto"},
            headers=headers,
        )
        assert resp1.status_code == 200
        body1 = resp1.json()
        assert body1["reply"] == "Hello from Gemini!"
        assert body1["provider"] == "gemini"
        assert body1["model"] == "gemini-1.5-flash"
        assert body1["fallback_used"] is False

        # Code prompt -> groq
        resp2 = client.post(
            "/v1/chat",
            json={
                "messages": [{"role": "user", "content": "Debug this Python function"}],
                "model": "auto",
            },
            headers=headers,
        )
        assert resp2.status_code == 200
        body2 = resp2.json()
        assert body2["reply"] == "Hello from Groq!"
        assert body2["provider"] == "groq"
        assert body2["fallback_used"] is False

        assert len(gemini_mock.calls) == 1
        assert len(groq_mock.calls) == 1

        session = next(db.get_session())
        logs = session.query(RequestLog).all()
        session.close()
        assert len(logs) == 2

    def test_fallback_when_primary_provider_fails(self, gateway_client):
        client, gemini_mock, groq_mock, cb, db = gateway_client
        gemini_mock.fail_with = httpx.ConnectError("Gemini unreachable")
        headers = {"X-API-Key": "test-api-key"}

        resp = client.post(
            "/v1/chat",
            json={"messages": [{"role": "user", "content": "Hello!"}], "model": "auto"},
            headers=headers,
        )

        assert resp.status_code == 200
        body = resp.json()
        assert body["provider"] == "groq"
        assert body["reply"] == "Hello from Groq!"
        assert body["fallback_used"] is True
        assert cb.circuits["gemini"].failure_count == 1

        # Both failure (gemini) and fallback success (groq) are logged
        session = next(db.get_session())
        logs = session.query(RequestLog).order_by(RequestLog.id).all()
        session.close()
        assert len(logs) == 2
        assert logs[0].provider == "gemini"
        assert logs[0].status == "error"
        assert logs[1].provider == "groq"
        assert logs[1].status == "success"
        assert logs[1].fallback_used is True

    def test_circuit_breaker_skips_open_provider(self, gateway_client):
        client, gemini_mock, groq_mock, cb, _ = gateway_client
        gemini_mock.fail_with = httpx.ConnectError("Gemini down")
        headers = {"X-API-Key": "test-api-key"}

        # First 2 requests trip circuit breaker (failure_threshold=2)
        for _ in range(2):
            resp = client.post(
                "/v1/chat",
                json={"messages": [{"role": "user", "content": "Hi"}], "model": "auto"},
                headers=headers,
            )
            assert resp.status_code == 200
            assert resp.json()["fallback_used"] is True

        assert cb.get_state("gemini") == CircuitState.OPEN
        calls_before = len(gemini_mock.calls)

        # Third request must skip gemini completely and go directly to groq
        resp3 = client.post(
            "/v1/chat",
            json={"messages": [{"role": "user", "content": "Hi"}], "model": "auto"},
            headers=headers,
        )
        assert resp3.status_code == 200
        assert resp3.json()["provider"] == "groq"
        assert resp3.json()["fallback_used"] is True
        assert len(gemini_mock.calls) == calls_before

    def test_all_providers_failed_returns_503(self, gateway_client):
        client, gemini_mock, groq_mock, _, _ = gateway_client
        gemini_mock.fail_with = httpx.ConnectError("Gemini down")
        groq_mock.fail_with = httpx.TimeoutException("Groq timeout")
        headers = {"X-API-Key": "test-api-key"}

        resp = client.post(
            "/v1/chat",
            json={"messages": [{"role": "user", "content": "Hi"}], "model": "auto"},
            headers=headers,
        )
        assert resp.status_code == 503
        assert "All providers failed" in resp.json()["detail"]

    def test_auth_and_rate_limit_and_observability_endpoints(self, gateway_client):
        client, _, _, _, _ = gateway_client

        # /health does not require auth
        h_resp = client.get("/health")
        assert h_resp.status_code == 200
        assert h_resp.json()["status"] == "healthy"
        assert h_resp.json()["database"] == "connected"

        # /v1/chat and /v1/stats require valid X-API-Key
        assert (
            client.post(
                "/v1/chat", json={"messages": [{"role": "user", "content": "Hi"}]}
            ).status_code
            == 401
        )
        assert client.get("/v1/stats", headers={"X-API-Key": "bad"}).status_code == 401

        # Make a chat request then verify /v1/stats
        headers = {"X-API-Key": "test-api-key"}
        assert (
            client.post(
                "/v1/chat",
                json={"messages": [{"role": "user", "content": "Hi"}]},
                headers=headers,
            ).status_code
            == 200
        )

        s_resp = client.get("/v1/stats", headers=headers)
        assert s_resp.status_code == 200
        stats_data = s_resp.json()
        assert stats_data["overall"]["total_requests"] == 1
        assert "gemini/gemini-1.5-flash" in stats_data["per_model"]

        # Exhaust rate limit (tighten to 2 rpm)
        set_rate_limiter(RateLimiter(requests_per_minute=2, enabled=True))
        assert (
            client.post(
                "/v1/chat",
                json={"messages": [{"role": "user", "content": "1"}]},
                headers=headers,
            ).status_code
            == 200
        )
        assert (
            client.post(
                "/v1/chat",
                json={"messages": [{"role": "user", "content": "2"}]},
                headers=headers,
            ).status_code
            == 200
        )
        limited = client.post(
            "/v1/chat",
            json={"messages": [{"role": "user", "content": "3"}]},
            headers=headers,
        )
        assert limited.status_code == 429
        assert "Retry-After" in limited.headers

    def test_dashboard_and_root_content_negotiation(self, gateway_client):
        client, _, _, _, _ = gateway_client

        # Browser Accept header on / returns HTML dashboard
        html_resp = client.get("/", headers={"Accept": "text/html"})
        assert html_resp.status_code == 200
        assert "LLM Gateway" in html_resp.text
        assert "Chat Playground" in html_resp.text

        # Dedicated /dashboard route always returns HTML
        dash_resp = client.get("/dashboard")
        assert dash_resp.status_code == 200
        assert "Provider Health" in dash_resp.text

        # API client without text/html gets JSON metadata
        json_resp = client.get("/", headers={"Accept": "application/json"})
        assert json_resp.status_code == 200
        assert json_resp.json()["service"] == "LLM Gateway"
