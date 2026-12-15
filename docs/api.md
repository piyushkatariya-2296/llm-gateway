# API Reference

Interactive OpenAPI/Swagger documentation is automatically served at `GET /docs` (and ReDoc at `GET /redoc`) when the server is running.

## Authentication

All `/v1/*` endpoints require an `X-API-Key` HTTP header matching a key configured in `GATEWAY_API_KEY` (comma-separated keys are supported). Missing or invalid keys return `401 Unauthorized`.

`GET /health` and `GET /` are unauthenticated so load balancers and container orchestrators can probe them directly.

---

## Endpoints

### `POST /v1/chat`

Routes a chat completion request to an LLM provider, applies retries with exponential backoff, and falls back to secondary providers on failure.

**Headers:**
- `X-API-Key`: Required gateway API key
- `Content-Type`: `application/json`

**Request Body:**

```json
{
  "messages": [
    {"role": "system", "content": "You are a helpful assistant."},
    {"role": "user", "content": "Explain circuit breakers in two sentences."}
  ],
  "model": "auto",
  "max_tokens": 256,
  "temperature": 0.7
}
```

| Field | Type | Default | Description |
| --- | --- | --- | --- |
| `messages` | `Message[]` | Required | Non-empty list of `{role, content}` messages |
| `model` | `string` | `"auto"` | Specific model name (e.g., `gemini-1.5-flash`) or `"auto"` |
| `max_tokens` | `int` | `null` | Optional max output tokens (`>= 1`) |
| `temperature` | `float` | `0.7` | Sampling temperature (`0.0` to `2.0`) |

**Response (`200 OK`):**

```json
{
  "reply": "A circuit breaker monitors downstream failures...",
  "provider": "gemini",
  "model": "gemini-1.5-flash",
  "latency_ms": 312.45,
  "input_tokens": 18,
  "output_tokens": 34,
  "estimated_cost_usd": 0.0,
  "fallback_used": false
}
```

**Error Responses:**
- `401 Unauthorized`: Missing or invalid `X-API-Key`
- `422 Unprocessable Entity`: Invalid request schema
- `429 Too Many Requests`: Per-key rate limit exceeded (includes `Retry-After` header)
- `503 Service Unavailable`: All configured providers failed or circuits are open

---

### `GET /v1/stats`

Returns aggregated request telemetry (latency, error rate, token counts, and estimated cost) from the database.

**Query Parameters:**
- `hours` (`int`, default `24`, range `1–168`): Rolling lookback window in hours.

**Response (`200 OK`):**

```json
{
  "per_model": {
    "gemini/gemini-1.5-flash": {
      "total_requests": 42,
      "success_count": 41,
      "error_count": 1,
      "error_rate": 0.0238,
      "avg_latency_ms": 284.12,
      "p95_latency_ms": 510.4,
      "total_input_tokens": 1240,
      "total_output_tokens": 3180,
      "total_cost_usd": 0.0
    }
  },
  "overall": {
    "total_requests": 42,
    "success_rate": 0.9762,
    "avg_latency_ms": 284.12,
    "total_cost_usd": 0.0
  }
}
```

---

### `GET /health`

Returns service health, per-provider circuit breaker status, and database connectivity.

**Response (`200 OK`):**

```json
{
  "status": "healthy",
  "providers": {
    "gemini": {
      "status": "healthy",
      "circuit_state": "closed",
      "last_error": null
    },
    "groq": {
      "status": "healthy",
      "circuit_state": "closed",
      "last_error": null
    }
  },
  "database": "connected"
}
```
