"""Shared pytest fixtures for LLM Gateway tests."""

from typing import Dict, List, Optional, Tuple
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.models.config import ProviderConfig, RoutingRuleConfig
from app.models.database import Base, DatabaseManager
import app.models.database as db_module
from app.models.schemas import Message
from app.providers.base import LLMProvider


class MockLLMProvider(LLMProvider):
    """In-memory mock provider for testing without external API calls."""

    def __init__(
        self,
        name: str = "mock",
        reply: str = "Mock reply",
        input_tokens: int = 10,
        output_tokens: int = 20,
        cost_per_1k_input: float = 0.001,
        cost_per_1k_output: float = 0.002,
        fail_with: Optional[Exception] = None,
        healthy: bool = True,
        max_retries: int = 0,
    ):
        super().__init__(
            name=name,
            api_key="mock-key",
            timeout=5,
            max_retries=max_retries,
            cost_per_1k_input=cost_per_1k_input,
            cost_per_1k_output=cost_per_1k_output,
        )
        self.reply = reply
        self.input_tokens = input_tokens
        self.output_tokens = output_tokens
        self.fail_with = fail_with
        self.healthy = healthy
        self.calls: List[Tuple[List[Message], str, Optional[int], float]] = []

    async def complete(
        self,
        messages: List[Message],
        model: str,
        max_tokens: Optional[int] = None,
        temperature: float = 0.7,
    ) -> Tuple[str, int, int]:
        self.calls.append((messages, model, max_tokens, temperature))
        if self.fail_with is not None:
            raise self.fail_with
        return self.reply, self.input_tokens, self.output_tokens

    async def health_check(self) -> bool:
        return self.healthy


@pytest.fixture
def in_memory_db() -> DatabaseManager:
    """Create an isolated in-memory SQLite DatabaseManager for tests."""
    manager = DatabaseManager.__new__(DatabaseManager)
    manager.engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    manager.SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=manager.engine)
    Base.metadata.create_all(bind=manager.engine)

    previous = db_module.db_manager
    db_module.db_manager = manager
    yield manager
    db_module.db_manager = previous


@pytest.fixture
def sample_provider_configs() -> Dict[str, ProviderConfig]:
    """Return sample provider configs for gemini and groq."""
    return {
        "gemini": ProviderConfig(
            name="gemini",
            type="gemini",
            api_key_env="GEMINI_API_KEY",
            models=["gemini-1.5-flash", "gemini-1.5-pro"],
            timeout=30,
            max_retries=2,
            cost_per_1k_input=0.0,
            cost_per_1k_output=0.0,
        ),
        "groq": ProviderConfig(
            name="groq",
            type="openai_compatible",
            base_url="https://api.groq.com/openai/v1",
            api_key_env="GROQ_API_KEY",
            models=["mixtral-8x7b-32768", "llama3-70b-8192"],
            timeout=30,
            max_retries=2,
            cost_per_1k_input=0.0001,
            cost_per_1k_output=0.0002,
        ),
    }


@pytest.fixture
def sample_routing_rules() -> List[RoutingRuleConfig]:
    """Return sample priority-ordered routing rules."""
    return [
        RoutingRuleConfig(
            priority=3,
            condition={"max_length": 500},
            provider="gemini",
            model="gemini-1.5-flash",
        ),
        RoutingRuleConfig(
            priority=1,
            condition={"keywords": ["code", "function", "debug"]},
            provider="groq",
            model="mixtral-8x7b-32768",
        ),
        RoutingRuleConfig(
            priority=2,
            condition={"min_length": 500},
            provider="groq",
            model="mixtral-8x7b-32768",
        ),
        RoutingRuleConfig(
            priority=999,
            condition={},
            provider="gemini",
            model="gemini-1.5-flash",
        ),
    ]
