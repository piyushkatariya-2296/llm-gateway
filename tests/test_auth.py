"""Unit tests for authentication middleware."""

import pytest
from fastapi import HTTPException

from app.api.middleware.auth import AuthService, set_auth_service, verify_api_key


class TestAuthService:
    """Test cases for API key validation."""

    def test_validate_key(self):
        service = AuthService(valid_keys=["key-1", "key-2"])
        assert service.validate_key("key-1") is True
        assert service.validate_key("key-2") is True
        assert service.validate_key("invalid") is False

    @pytest.mark.asyncio
    async def test_verify_api_key_accepts_valid_key(self):
        set_auth_service(AuthService(valid_keys=["valid-secret"]))
        try:
            result = await verify_api_key(x_api_key="valid-secret")
            assert result == "valid-secret"
        finally:
            set_auth_service(None)

    @pytest.mark.asyncio
    async def test_verify_api_key_rejects_invalid_and_missing_key(self):
        set_auth_service(AuthService(valid_keys=["valid-secret"]))
        try:
            with pytest.raises(HTTPException) as exc_invalid:
                await verify_api_key(x_api_key="wrong-key")
            assert exc_invalid.value.status_code == 401

            with pytest.raises(HTTPException) as exc_missing:
                await verify_api_key(x_api_key=None)
            assert exc_missing.value.status_code == 401
        finally:
            set_auth_service(None)

    @pytest.mark.asyncio
    async def test_verify_api_key_when_auth_disabled(self):
        set_auth_service(None)
        assert await verify_api_key(x_api_key=None) == "anonymous"
        assert await verify_api_key(x_api_key="any-key") == "any-key"
