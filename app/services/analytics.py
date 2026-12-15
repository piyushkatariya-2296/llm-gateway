"""Analytics service for computing metrics from request logs."""

from typing import Dict, Any, List
from datetime import datetime, timedelta
from sqlalchemy.orm import Session

from app.models.database import RequestLog, get_db_manager


class AnalyticsService:
    """Service for computing analytics from request logs."""

    async def get_stats(self, hours: int = 24) -> Dict[str, Any]:
        """Compute statistics for the last N hours.

        Args:
            hours: Time window in hours (default 24)

        Returns:
            Dictionary with per-model and overall statistics
        """
        db_manager = get_db_manager()
        session: Session = next(db_manager.get_session())

        try:
            # Calculate time threshold
            time_threshold = datetime.utcnow() - timedelta(hours=hours)

            # Query all logs in time window
            logs = session.query(RequestLog).filter(RequestLog.timestamp >= time_threshold).all()

            if not logs:
                return {
                    "per_model": {},
                    "overall": {
                        "total_requests": 0,
                        "success_rate": 0.0,
                        "avg_latency_ms": 0.0,
                        "total_cost_usd": 0.0,
                    },
                }

            # Group logs by model
            model_logs: Dict[str, List[RequestLog]] = {}
            for log in logs:
                model_key = f"{log.provider}/{log.model}"
                if model_key not in model_logs:
                    model_logs[model_key] = []
                model_logs[model_key].append(log)

            # Compute per-model stats
            per_model = {}
            for model_key, model_log_list in model_logs.items():
                per_model[model_key] = self._compute_model_stats(model_log_list)

            # Compute overall stats
            overall = self._compute_overall_stats(logs)

            return {"per_model": per_model, "overall": overall}

        finally:
            session.close()

    def _compute_model_stats(self, logs: List[RequestLog]) -> Dict[str, Any]:
        """Compute statistics for a specific model.

        Args:
            logs: List of request logs for the model

        Returns:
            Dictionary with model statistics
        """
        total_requests = len(logs)
        success_logs = [log for log in logs if log.status == "success"]
        success_count = len(success_logs)
        error_count = total_requests - success_count
        error_rate = error_count / total_requests if total_requests > 0 else 0.0

        # Latency statistics (only for successful requests)
        if success_logs:
            latencies = [float(log.latency_ms) for log in success_logs]
            avg_latency = sum(latencies) / len(latencies)
            p95_latency = self._calculate_percentile(latencies, 95)
        else:
            avg_latency = 0.0
            p95_latency = 0.0

        # Token and cost totals
        total_input_tokens = sum(int(log.input_tokens) for log in logs)
        total_output_tokens = sum(int(log.output_tokens) for log in logs)
        total_cost = sum(float(log.estimated_cost_usd) for log in logs)

        return {
            "total_requests": total_requests,
            "success_count": success_count,
            "error_count": error_count,
            "error_rate": round(error_rate, 4),
            "avg_latency_ms": round(avg_latency, 2),
            "p95_latency_ms": round(p95_latency, 2),
            "total_input_tokens": total_input_tokens,
            "total_output_tokens": total_output_tokens,
            "total_cost_usd": round(total_cost, 4),
        }

    def _compute_overall_stats(self, logs: List[RequestLog]) -> Dict[str, Any]:
        """Compute overall statistics across all models.

        Args:
            logs: List of all request logs

        Returns:
            Dictionary with overall statistics
        """
        total_requests = len(logs)
        success_count = sum(1 for log in logs if log.status == "success")
        success_rate = success_count / total_requests if total_requests > 0 else 0.0

        # Average latency across all requests
        if logs:
            avg_latency = sum(float(log.latency_ms) for log in logs) / len(logs)
        else:
            avg_latency = 0.0

        # Total cost
        total_cost = sum(float(log.estimated_cost_usd) for log in logs)

        return {
            "total_requests": total_requests,
            "success_rate": round(success_rate, 4),
            "avg_latency_ms": round(avg_latency, 2),
            "total_cost_usd": round(total_cost, 4),
        }

    def _calculate_percentile(self, values: List[float], percentile: int) -> float:
        """Calculate percentile using linear interpolation.

        Args:
            values: List of numeric values
            percentile: Percentile to calculate (0-100)

        Returns:
            Percentile value
        """
        if not values:
            return 0.0

        sorted_values = sorted(values)
        n = len(sorted_values)

        if n == 1:
            return sorted_values[0]

        # Calculate position using linear interpolation
        position = (percentile / 100.0) * (n - 1)
        lower_index = int(position)
        upper_index = min(lower_index + 1, n - 1)

        if lower_index == upper_index:
            return sorted_values[lower_index]

        # Linear interpolation between two values
        lower_value = sorted_values[lower_index]
        upper_value = sorted_values[upper_index]
        fraction = position - lower_index

        return lower_value + fraction * (upper_value - lower_value)
