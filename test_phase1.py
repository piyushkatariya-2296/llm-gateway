"""Test script for Phase 1 endpoints."""

import httpx
import json

BASE_URL = "http://localhost:8000"
API_KEY = "dev_gateway_key_12345"  # From .env

def test_root():
    """Test root endpoint."""
    response = httpx.get(f"{BASE_URL}/")
    print("=" * 60)
    print("TEST: Root endpoint")
    print(f"Status: {response.status_code}")
    print(f"Response: {json.dumps(response.json(), indent=2)}")
    print("=" * 60)
    print()

def test_health():
    """Test health endpoint."""
    response = httpx.get(f"{BASE_URL}/health")
    print("=" * 60)
    print("TEST: Health endpoint")
    print(f"Status: {response.status_code}")
    print(f"Response: {json.dumps(response.json(), indent=2)}")
    print("=" * 60)
    print()

def test_chat_no_api_key():
    """Test chat without API key (should fail)."""
    request_data = {
        "messages": [
            {"role": "user", "content": "Hello, how are you?"}
        ]
    }
    response = httpx.post(f"{BASE_URL}/v1/chat", json=request_data)
    print("=" * 60)
    print("TEST: Chat without API key (should fail)")
    print(f"Status: {response.status_code}")
    print(f"Response: {response.text}")
    print("=" * 60)
    print()

def test_chat_with_mock():
    """Test chat with API key (will fail without real Gemini API key)."""
    headers = {"X-API-Key": API_KEY}
    request_data = {
        "messages": [
            {"role": "user", "content": "Hello, how are you?"}
        ],
        "model": "gemini-1.5-flash"
    }
    try:
        response = httpx.post(
            f"{BASE_URL}/v1/chat",
            json=request_data,
            headers=headers,
            timeout=30.0
        )
        print("=" * 60)
        print("TEST: Chat with API key")
        print(f"Status: {response.status_code}")
        if response.status_code == 200:
            print(f"Response: {json.dumps(response.json(), indent=2)}")
        else:
            print(f"Response: {response.text}")
        print("=" * 60)
        print()
    except Exception as e:
        print("=" * 60)
        print("TEST: Chat with API key")
        print(f"Error: {e}")
        print("=" * 60)
        print()

def test_database():
    """Check if database file was created."""
    import os
    if os.path.exists("gateway.db"):
        print("=" * 60)
        print("TEST: Database file")
        print("✓ gateway.db file created successfully")
        print("=" * 60)
        print()
    else:
        print("=" * 60)
        print("TEST: Database file")
        print("✗ gateway.db file not found")
        print("=" * 60)
        print()

if __name__ == "__main__":
    print("\n🚀 Testing Phase 1: LLM Gateway\n")
    
    test_root()
    test_health()
    test_chat_no_api_key()
    test_chat_with_mock()
    test_database()
    
    print("\n✅ Phase 1 Basic Tests Complete!")
    print("\nNote: Chat endpoint will fail without a real Gemini API key.")
    print("To test with a real API key, set GEMINI_API_KEY in your .env file.")
