"""Unit and database tests for AnalyticsService."""

from datetime import datetime, timedelta
import pytest

from app.models.database import RequestLog
from app.services.analytics import AnalyticsService


class TestAnalyticsService:
    """Test cases for percentile calculation and log aggregations."""

    def test_calculate_percentile_linear_interpolation(self):
        service = AnalyticsService()
        assert service._calculate_percentile([], 95) == 0.0
        assert service._calculate_percentile([42.0], 95) == 42.0

        values = [10.0, 20.0, 30.0, 40.0, 50.0]
        assert service._calculate_percentile(values, 50) == 30.0
        # position = 0.95 * 4 = 3.8 -> 40 + 0.8 * (50 - 40) = 48.0
        assert service._calculate_percentile(values, 95) == pytest.approx(48.0)

    @pytest.mark.asyncio
    async def test_get_stats_empty_database(self, in_memory_db):
        service = AnalyticsService()
        stats = await service.get_stats(hours=24)

        assert stats["per_model"] == {}
        assert stats["overall"]["total_requests"] == 0
        assert stats["overall"]["success_rate"] == 0.0

    @pytest.mark.asyncio
    async def test_get_stats_aggregations_and_time_window(self, in_memory_db):
        session = next(in_memory_db.get_session())
        now = datetime.utcnow()

        records = [
            RequestLog(
                timestamp=now - timedelta(minutes=10),
                hashed_api_key="hash1",
                provider="gemini",
                model="gemini-1.5-flash",
                input_tokens=100,
                output_tokens=50,
                latency_ms=100.0,
                estimated_cost_usd=0.0,
                status="success",
                fallback_used=False,
            ),
            RequestLog(
                timestamp=now - timedelta(minutes=5),
                hashed_api_key="hash1",
                provider="gemini",
                model="gemini-1.5-flash",
                input_tokens=200,
                output_tokens=100,
                latency_ms=300.0,
                estimated_cost_usd=0.0,
                status="success",
                fallback_used=False,
            ),
            RequestLog(
                timestamp=now - timedelta(minutes=2),
                hashed_api_key="hash1",
                provider="groq",
                model="mixtral-8x7b-32768",
                input_tokens=1000,
                output_tokens=500,
                latency_ms=400.0,
                estimated_cost_usd=0.0002,
                status="error",
                error_message="timeout",
                fallback_used=True,
            ),
            # Outside 24h window -> must be excluded
            RequestLog(
                timestamp=now - timedelta(hours=30),
                hashed_api_key="hash1",
                provider="groq",
                model="mixtral-8x7b-32768",
                input_tokens=500,
                output_tokens=500,
                latency_ms=999.0,
                estimated_cost_usd=1.0,
                status="success",
                fallback_used=False,
            ),
        ]
        session.add_all(records)
        session.commit()
        session.close()

        service = AnalyticsService()
        stats = await service.get_stats(hours=24)

        assert stats["overall"]["total_requests"] == 3
        assert stats["overall"]["success_rate"] == pytest.approx(2 / 3, rel=1e-3)
        assert stats["overall"]["total_cost_usd"] == pytest.approx(0.0002)

        gemini_stats = stats["per_model"]["gemini/gemini-1.5-flash"]
        assert gemini_stats["total_requests"] == 2
        assert gemini_stats["success_count"] == 2
        assert gemini_stats["error_count"] == 0
        assert gemini_stats["avg_latency_ms"] == 200.0
        assert gemini_stats["total_input_tokens"] == 300
        assert gemini_stats["total_output_tokens"] == 150

        groq_stats = stats["per_model"]["groq/mixtral-8x7b-32768"]
        assert groq_stats["total_requests"] == 1
        assert groq_stats["error_count"] == 1
        assert groq_stats["error_rate"] == 1.0
