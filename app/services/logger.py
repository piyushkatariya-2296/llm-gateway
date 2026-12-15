"""Request logging service."""

import hashlib
from datetime import datetime
from typing import Optional
from sqlalchemy.orm import Session

from app.models.database import RequestLog, get_db_manager


class RequestLogger:
    """Service for logging gateway requests to database."""

    @staticmethod
    def hash_api_key(api_key: str) -> str:
        """Hash API key using SHA256 for privacy.

        Args:
            api_key: Raw API key

        Returns:
            str: Hexadecimal hash of the API key
        """
        return hashlib.sha256(api_key.encode()).hexdigest()

    async def log_request(
        self,
        api_key: str,
        provider: str,
        model: str,
        input_tokens: int,
        output_tokens: int,
        latency_ms: float,
        estimated_cost_usd: float,
        status: str,
        fallback_used: bool = False,
        error_message: Optional[str] = None,
    ) -> None:
        """Log a gateway request to the database.

        Args:
            api_key: Client API key (will be hashed)
            provider: LLM provider name
            model: Model name used
            input_tokens: Number of input tokens
            output_tokens: Number of output tokens
            latency_ms: Request latency in milliseconds
            estimated_cost_usd: Estimated cost in USD
            status: Request status ("success" or "error")
            fallback_used: Whether fallback was triggered
            error_message: Error message if status is "error"
        """
        db_manager = get_db_manager()
        session: Session = next(db_manager.get_session())

        try:
            log_entry = RequestLog(
                timestamp=datetime.utcnow(),
                hashed_api_key=self.hash_api_key(api_key),
                provider=provider,
                model=model,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                latency_ms=latency_ms,
                estimated_cost_usd=estimated_cost_usd,
                status=status,
                error_message=error_message,
                fallback_used=fallback_used,
            )

            session.add(log_entry)
            session.commit()
        except Exception as e:
            session.rollback()
            # Log error but don't fail the request
            print(f"Failed to log request: {e}")
        finally:
            session.close()
