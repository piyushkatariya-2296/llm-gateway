"""Unit tests for configuration loader and FastAPI lifespan startup."""

from fastapi.testclient import TestClient
import pytest

from app.api.main import app
from app.config.loader import get_api_key, load_config


class TestConfigLoader:
    """Tests for YAML and environment variable loading."""

    def test_load_test_config(self, monkeypatch):
        monkeypatch.setenv("DATABASE_URL", "sqlite:///:memory:")
        monkeypatch.setenv("LOG_LEVEL", "DEBUG")

        config = load_config("config/config.test.yaml")
        assert len(config.providers) == 2
        assert config.database_url == "sqlite:///:memory:"
        assert config.log_level == "DEBUG"
        assert config.circuit_breaker.failure_threshold == 3
        assert config.rate_limit.requests_per_minute == 10

    def test_missing_config_file_raises(self):
        with pytest.raises(FileNotFoundError):
            load_config("config/does_not_exist.yaml")

    def test_get_api_key(self, monkeypatch):
        monkeypatch.setenv("SAMPLE_TEST_KEY", "secret123")
        assert get_api_key("SAMPLE_TEST_KEY") == "secret123"

        monkeypatch.delenv("MISSING_TEST_KEY", raising=False)
        with pytest.raises(ValueError, match="API key not found"):
            get_api_key("MISSING_TEST_KEY")

    def test_app_lifespan_with_test_config(self, monkeypatch, tmp_path):
        db_path = tmp_path / "lifespan.db"
        monkeypatch.setenv("CONFIG_PATH", "config/config.test.yaml")
        monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_path}")
        monkeypatch.setenv("GEMINI_API_KEY", "fake-gemini")
        monkeypatch.setenv("GROQ_API_KEY", "fake-groq")
        monkeypatch.setenv("GATEWAY_API_KEY", "gw-key-1,gw-key-2")

        with TestClient(app) as client:
            root_resp = client.get("/")
            assert root_resp.status_code == 200
            assert root_resp.json()["service"] == "LLM Gateway"

            health_resp = client.get("/health")
            assert health_resp.status_code == 200
            assert health_resp.json()["status"] == "healthy"
