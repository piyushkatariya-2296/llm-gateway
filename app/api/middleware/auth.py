"""Authentication middleware for API key validation."""

from typing import Optional
from fastapi import Header, HTTPException, status


class AuthService:
    """Service for API key authentication."""

    def __init__(self, valid_keys: list[str]):
        """Initialize auth service with valid API keys.

        Args:
            valid_keys: List of valid API keys
        """
        self.valid_keys = set(valid_keys)

    def validate_key(self, api_key: str) -> bool:
        """Validate if API key is authorized.

        Args:
            api_key: API key to validate

        Returns:
            bool: True if valid
        """
        return api_key in self.valid_keys


# Global auth service (initialized in main.py)
auth_service: Optional[AuthService] = None


def set_auth_service(service: Optional[AuthService]) -> None:
    """Set the global auth service instance.

    Args:
        service: AuthService instance or None to disable auth
    """
    global auth_service
    auth_service = service


async def verify_api_key(x_api_key: Optional[str] = Header(None, alias="X-API-Key")) -> str:
    """Dependency for API key authentication.

    Args:
        x_api_key: API key from X-API-Key header

    Returns:
        str: Valid API key

    Raises:
        HTTPException: If API key is missing or invalid
    """
    if auth_service is None:
        # If auth service not initialized, allow (for development)
        return x_api_key or "anonymous"

    if not x_api_key or not auth_service.validate_key(x_api_key):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid API key",
            headers={"WWW-Authenticate": "ApiKey"},
        )

    return x_api_key
