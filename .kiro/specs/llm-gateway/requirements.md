# Requirements Document: LLM Gateway

## 1. Functional Requirements

### 1.1 Chat Completion Endpoint

**REQ-1.1.1**: The system SHALL provide a POST `/v1/chat` endpoint that accepts JSON requests containing a list of messages, an optional model parameter, optional max_tokens, and optional temperature.

**REQ-1.1.2**: The system SHALL validate that each message in the request contains a valid role (user, assistant, or system) and non-empty content.

**REQ-1.1.3**: The system SHALL return a JSON response containing the model's reply text, provider name used, model name used, latency in milliseconds, input token count, output token count, estimated cost in USD, and a boolean flag indicating whether fallback was used.

**REQ-1.1.4**: The system SHALL support a model parameter value of "auto" to enable automatic model selection based on prompt characteristics.

**REQ-1.1.5**: The system SHALL enforce a maximum tokens parameter when provided by the client, limiting the response length from the LLM provider.

### 1.2 Intelligent Request Routing

**REQ-1.2.1**: The system SHALL analyze prompt characteristics including total character length, number of messages, presence of code blocks, and technical keywords to calculate a complexity score between 0.0 and 1.0.

**REQ-1.2.2**: The system SHALL load routing rules from a YAML or JSON configuration file specifying conditions (prompt_length, complexity, keywords), thresholds, target providers, target models, and priorities.

**REQ-1.2.3**: The system SHALL evaluate routing rules in priority order (highest to lowest) and select the first matching rule's target provider and model.

**REQ-1.2.4**: The system SHALL route short or simple prompts (complexity below threshold) to faster/cheaper models and long or complex prompts (complexity above threshold) to stronger models.

**REQ-1.2.5**: The system SHALL honor explicit model selection when the client specifies a model name other than "auto", unless fallback is required due to provider failure.

### 1.3 Multi-Provider Support

**REQ-1.3.1**: The system SHALL support Google Gemini as the primary LLM provider with models including gemini-1.5-flash and gemini-1.5-pro.

**REQ-1.3.2**: The system SHALL support at least one OpenAI-compatible provider (Groq or OpenRouter) as a fallback provider.

**REQ-1.3.3**: The system SHALL load all provider API keys from environment variables specified in the configuration file, never hardcoding credentials.

**REQ-1.3.4**: The system SHALL provide a unified interface for different LLM providers, abstracting provider-specific API differences.

**REQ-1.3.5**: The system SHALL convert standard message format to provider-specific formats (e.g., Gemini's parts structure vs OpenAI's messages array).

### 1.4 Reliability and Fault Tolerance

**REQ-1.4.1**: The system SHALL implement timeouts for provider API calls with a default of 30 seconds (configurable per provider).

**REQ-1.4.2**: The system SHALL retry failed requests using exponential backoff with a base delay of 1 second, maximum delay of 60 seconds, and default maximum of 3 retries.

**REQ-1.4.3**: The system SHALL add jitter (random variance up to 10% of delay) to exponential backoff delays to prevent thundering herd problems.

**REQ-1.4.4**: The system SHALL automatically fall back to the next available provider when the primary provider fails, times out, or returns a rate limit error.

**REQ-1.4.5**: The system SHALL attempt all configured fallback providers in sequence until one succeeds or all fail.

**REQ-1.4.6**: The system SHALL return HTTP 503 Service Unavailable with the last error message when all providers (primary and fallbacks) fail.

### 1.5 Circuit Breaker

**REQ-1.5.1**: The system SHALL implement a circuit breaker pattern with three states: CLOSED (normal operation), OPEN (failing, skip provider), and HALF_OPEN (testing recovery).

**REQ-1.5.2**: The system SHALL transition a circuit breaker from CLOSED to OPEN after a configurable threshold of consecutive failures (default 5).

**REQ-1.5.3**: The system SHALL skip providers with OPEN circuit breakers and immediately proceed to fallback providers without attempting the request.

**REQ-1.5.4**: The system SHALL transition a circuit breaker from OPEN to HALF_OPEN after a configurable cooldown period in seconds (default 60).

**REQ-1.5.5**: The system SHALL allow one test request in HALF_OPEN state to verify provider recovery.

**REQ-1.5.6**: The system SHALL transition a circuit breaker from HALF_OPEN to CLOSED after a configurable number of consecutive successful requests (default 2).

**REQ-1.5.7**: The system SHALL transition a circuit breaker from HALF_OPEN back to OPEN if any request fails during the half-open testing period.

**REQ-1.5.8**: The system SHALL reset the failure count to zero when a circuit breaker successfully processes a request.

### 1.6 Request Logging and Persistence

**REQ-1.6.1**: The system SHALL log every processed request to a database including timestamp, hashed API key, provider name, model name, input tokens, output tokens, latency in milliseconds, estimated cost in USD, status (success, error, timeout, rate_limited), error message (if applicable), and fallback_used flag.

**REQ-1.6.2**: The system SHALL hash API keys using SHA256 before storing in logs to protect client privacy.

**REQ-1.6.3**: The system SHALL log requests asynchronously to prevent blocking the HTTP response.

**REQ-1.6.4**: The system SHALL use SQLAlchemy with SQLite for local development with the ability to migrate to PostgreSQL for production.

**REQ-1.6.5**: The system SHALL create database indexes on timestamp, provider, and model columns to optimize analytics queries.

### 1.7 Analytics and Statistics

**REQ-1.7.1**: The system SHALL provide a GET `/v1/stats` endpoint that returns per-model and overall statistics for a configurable time window (default last 24 hours).

**REQ-1.7.2**: The system SHALL calculate and return per-model metrics including average latency in milliseconds, 95th percentile (p95) latency in milliseconds, error rate as a decimal, total request count, total token count, and total cost in USD.

**REQ-1.7.3**: The system SHALL calculate and return overall metrics including total requests, success rate as a decimal, average latency in milliseconds, and total cost in USD.

**REQ-1.7.4**: The system SHALL compute percentiles using linear interpolation for fractional indices.

**REQ-1.7.5**: The system SHALL calculate error rate as (failed_requests / total_requests) for each model and overall.

### 1.8 Health Check

**REQ-1.8.1**: The system SHALL provide a GET `/health` endpoint that returns service status (healthy, degraded, unhealthy), provider availability per provider, and database connection status.

**REQ-1.8.2**: The system SHALL report status as "healthy" when all providers are available (circuit breakers CLOSED) and database is connected.

**REQ-1.8.3**: The system SHALL report status as "degraded" when at least one provider is available but others have OPEN circuit breakers or database is disconnected.

**REQ-1.8.4**: The system SHALL report status as "unhealthy" when all providers have OPEN circuit breakers.

**REQ-1.8.5**: The system SHALL NOT require authentication for the `/health` endpoint to allow external monitoring services.

### 1.9 Authentication

**REQ-1.9.1**: The system SHALL require a valid API key in the X-API-Key HTTP header for `/v1/chat` and `/v1/stats` endpoints.

**REQ-1.9.2**: The system SHALL load valid gateway API keys from a configuration file or environment variable.

**REQ-1.9.3**: The system SHALL return HTTP 401 Unauthorized with a clear error message when the X-API-Key header is missing or invalid.

**REQ-1.9.4**: The system SHALL validate API keys before forwarding requests to providers.

### 1.10 Rate Limiting

**REQ-1.10.1**: The system SHALL implement per-API-key rate limiting using the token bucket algorithm.

**REQ-1.10.2**: The system SHALL enforce a configurable requests-per-minute limit (default 60) for each API key.

**REQ-1.10.3**: The system SHALL return HTTP 429 Too Many Requests when a client exceeds their rate limit.

**REQ-1.10.4**: The system SHALL include a Retry-After header in 429 responses indicating seconds until tokens refill.

**REQ-1.10.5**: The system SHALL refill tokens at a constant rate based on the configured requests per minute, with tokens capped at the configured capacity.

**REQ-1.10.6**: The system SHALL maintain separate token buckets for each unique API key.

### 1.11 Cost Estimation

**REQ-1.11.1**: The system SHALL calculate estimated costs in USD based on input tokens, output tokens, and provider-specific pricing.

**REQ-1.11.2**: The system SHALL load per-model pricing (cost per 1000 input tokens, cost per 1000 output tokens) from the configuration file.

**REQ-1.11.3**: The system SHALL return cost estimates as non-negative floating-point numbers.

**REQ-1.11.4**: The system SHALL treat free-tier models (e.g., Gemini Flash) as having zero cost.

## 2. Non-Functional Requirements

### 2.1 Performance

**REQ-2.1.1**: The system SHALL add less than 50 milliseconds of overhead latency beyond the provider API call time under normal load.

**REQ-2.1.2**: The system SHALL support a throughput of at least 100 requests per second on a single instance.

**REQ-2.1.3**: The system SHALL use async/await for all I/O operations (HTTP requests, database writes) to prevent blocking.

**REQ-2.1.4**: The system SHALL reuse HTTP connections to providers via connection pooling to minimize connection overhead.

**REQ-2.1.5**: The system SHALL perform database logging asynchronously to avoid blocking HTTP responses.

### 2.2 Reliability

**REQ-2.2.1**: The system SHALL continue serving requests when the database connection fails, logging errors to stderr.

**REQ-2.2.2**: The system SHALL attempt to reconnect to the database on subsequent requests using exponential backoff.

**REQ-2.2.3**: The system SHALL handle provider API errors gracefully without crashing the service.

**REQ-2.2.4**: The system SHALL log all errors with sufficient detail for debugging while avoiding sensitive data leakage.

### 2.3 Scalability

**REQ-2.3.1**: The system SHALL be stateless to enable horizontal scaling across multiple instances.

**REQ-2.3.2**: The system SHALL support migration from SQLite to PostgreSQL for multi-instance deployments.

**REQ-2.3.3**: The system SHALL design rate limiting and circuit breaker state to be movable to Redis for distributed deployments.

### 2.4 Security

**REQ-2.4.1**: The system SHALL never log or expose provider API keys in responses, logs, or error messages.

**REQ-2.4.2**: The system SHALL hash gateway API keys using SHA256 before storing in request logs.

**REQ-2.4.3**: The system SHALL load all secrets (provider API keys, gateway API keys) from environment variables only.

**REQ-2.4.4**: The system SHALL validate and sanitize all user inputs using Pydantic models to prevent injection attacks.

**REQ-2.4.5**: The system SHALL communicate with provider APIs exclusively over HTTPS.

**REQ-2.4.6**: The system SHALL provide a .env.example file without real credentials for documentation purposes.

**REQ-2.4.7**: The system SHALL include .env in .gitignore to prevent accidental credential commits.

### 2.5 Maintainability

**REQ-2.5.1**: The system SHALL follow clean architecture principles with separate folders for api, services, providers, models, config, and tests.

**REQ-2.5.2**: The system SHALL include docstrings for all public functions, classes, and modules.

**REQ-2.5.3**: The system SHALL use type hints throughout the codebase for static type checking.

**REQ-2.5.4**: The system SHALL format code using Black and lint using Ruff.

**REQ-2.5.5**: The system SHALL achieve at least 80% code coverage with 100% coverage for critical paths (routing, fallback, circuit breaker).

**REQ-2.5.6**: The system SHALL separate configuration from code by using YAML/JSON config files for routing rules, provider settings, and circuit breaker parameters.

### 2.6 Observability

**REQ-2.6.1**: The system SHALL provide structured logging with log levels (DEBUG, INFO, WARNING, ERROR).

**REQ-2.6.2**: The system SHALL log all provider API failures with provider name, model, error type, and error message.

**REQ-2.6.3**: The system SHALL log circuit breaker state transitions (CLOSED→OPEN, OPEN→HALF_OPEN, HALF_OPEN→CLOSED).

**REQ-2.6.4**: The system SHALL expose metrics via the /v1/stats endpoint including latency percentiles, error rates, and costs.

### 2.7 Testability

**REQ-2.7.1**: The system SHALL provide unit tests for routing logic, circuit breaker state transitions, rate limiting, and cost calculations using mocked dependencies.

**REQ-2.7.2**: The system SHALL provide property-based tests using Hypothesis for cost calculation monotonicity, token bucket capacity constraints, and circuit breaker state consistency.

**REQ-2.7.3**: The system SHALL provide integration tests for end-to-end request flow, fallback behavior, and database persistence using mock provider APIs.

**REQ-2.7.4**: The system SHALL use an in-memory SQLite database for tests to ensure fast execution.

**REQ-2.7.5**: The system SHALL provide a separate test configuration file (config.test.yaml) with mock provider settings.

## 3. Deployment Requirements

### 3.1 Containerization

**REQ-3.1.1**: The system SHALL provide a multi-stage Dockerfile that produces a slim production image using Python 3.11.

**REQ-3.1.2**: The Dockerfile SHALL run the application as a non-root user for security.

**REQ-3.1.3**: The system SHALL provide a docker-compose.yml file for local development that includes the gateway service and optional PostgreSQL database.

**REQ-3.1.4**: The Docker image SHALL include all dependencies and the application code.

### 3.2 AWS Deployment

**REQ-3.2.1**: The system SHALL provide a deployment guide (docs/deploy-aws.md) with step-by-step instructions for deploying to AWS EC2 with Docker.

**REQ-3.2.2**: The deployment guide SHALL include optional instructions for serverless deployment using AWS Lambda and API Gateway.

**REQ-3.2.3**: The deployment guide SHALL include commands for security group configuration, instance launch, and application startup.

### 3.3 CI/CD

**REQ-3.3.1**: The system SHALL provide a GitHub Actions workflow that runs on every push to the repository.

**REQ-3.3.2**: The GitHub Actions workflow SHALL execute all unit tests, property-based tests, and integration tests.

**REQ-3.3.3**: The GitHub Actions workflow SHALL build the Docker image and optionally push to a container registry.

**REQ-3.3.4**: The GitHub Actions workflow SHALL fail if tests do not pass or code coverage drops below threshold.

## 4. Documentation Requirements

### 4.1 README

**REQ-4.1.1**: The system SHALL provide a professional README.md containing project overview, features list, architecture diagram (Mermaid), setup instructions, example curl requests, configuration options, benchmark results, and future improvements section.

**REQ-4.1.2**: The README SHALL include a Mermaid architecture diagram showing client, gateway, providers, and database components.

**REQ-4.1.3**: The README SHALL provide example curl commands for /v1/chat, /v1/stats, and /health endpoints.

**REQ-4.1.4**: The README SHALL document all environment variables required for running the service.

**REQ-4.1.5**: The README SHALL include a "Quick Start" section for running the service locally with Docker.

### 4.2 Code Documentation

**REQ-4.2.1**: The system SHALL include docstrings for all public classes, methods, and functions describing purpose, parameters, return values, and exceptions.

**REQ-4.2.2**: The system SHALL use type hints for all function signatures to enable static type checking with mypy.

**REQ-4.2.3**: Complex algorithms (routing, circuit breaker, retry logic) SHALL include inline comments explaining the logic.

### 4.3 Configuration Documentation

**REQ-4.3.1**: The system SHALL provide example configuration files (config.example.yaml) with comments explaining each field.

**REQ-4.3.2**: The system SHALL document the routing rule condition types (prompt_length, complexity, keywords) and their expected threshold formats.

**REQ-4.3.3**: The system SHALL document all provider configuration fields including type, api_key_env, base_url, models, and cost parameters.

## 5. Benchmarking Requirements

### 5.1 Benchmark Script

**REQ-5.1.1**: The system SHALL provide a benchmark script (scripts/benchmark.py) that sends 50 to 100 test prompts through the gateway.

**REQ-5.1.2**: The benchmark script SHALL measure and compare models on average latency, 95th percentile latency, success rate, and total cost.

**REQ-5.1.3**: The benchmark script SHALL include diverse test prompts: short queries, long queries, code-related queries, and conversational queries.

**REQ-5.1.4**: The benchmark script SHALL save results as a formatted markdown table in docs/benchmark.md.

**REQ-5.1.5**: The benchmark script SHALL accept command-line arguments for gateway URL, API key, and number of requests.

### 5.2 Benchmark Results

**REQ-5.2.1**: The system SHALL NOT include fabricated benchmark numbers in documentation.

**REQ-5.2.2**: The system SHALL only include benchmark results generated by actually running the benchmark script against a live gateway instance.

**REQ-5.2.3**: The benchmark results SHALL include timestamp and configuration used (which models, how many requests) for reproducibility.

## 6. Configuration Requirements

### 6.1 Configuration File

**REQ-6.1.1**: The system SHALL load configuration from a YAML or JSON file (config.yaml or config.json).

**REQ-6.1.2**: The configuration file SHALL define all providers with name, type, api_key_env, base_url (for OpenAI-compatible), timeout, max_retries, models, and pricing.

**REQ-6.1.3**: The configuration file SHALL define routing rules with name, condition, threshold, target_provider, target_model, and priority.

**REQ-6.1.4**: The configuration file SHALL define circuit breaker parameters: failure_threshold, cooldown_seconds, and success_threshold.

**REQ-6.1.5**: The configuration file SHALL define rate limit parameters: enabled flag and requests_per_minute.

**REQ-6.1.6**: The configuration file SHALL define database_url for SQLAlchemy connection.

**REQ-6.1.7**: The configuration file SHALL define the list of valid gateway API keys or reference an environment variable containing them.

### 6.2 Environment Variables

**REQ-6.2.1**: The system SHALL load environment variables from a .env file using python-dotenv.

**REQ-6.2.2**: The system SHALL require GEMINI_API_KEY environment variable for Gemini provider.

**REQ-6.2.3**: The system SHALL require GROQ_API_KEY (or similar) environment variable for fallback provider.

**REQ-6.2.4**: The system SHALL provide a .env.example file showing required variable names with placeholder values.

### 6.3 Configuration Validation

**REQ-6.3.1**: The system SHALL validate configuration at startup using Pydantic models.

**REQ-6.3.2**: The system SHALL fail fast at startup with a clear error message if configuration is invalid.

**REQ-6.3.3**: The system SHALL fail fast at startup if required environment variables are missing.

**REQ-6.3.4**: The system SHALL validate that at least one provider is configured.

**REQ-6.3.5**: The system SHALL validate that provider names are unique within the configuration.

## 7. Quality Requirements

### 7.1 Code Quality

**REQ-7.1.1**: The system SHALL pass Black formatting checks with no changes required.

**REQ-7.1.2**: The system SHALL pass Ruff linting with no errors or warnings.

**REQ-7.1.3**: The system SHALL pass mypy type checking with strict mode enabled.

**REQ-7.1.4**: The system SHALL have no hardcoded credentials or secrets in the codebase.

### 7.2 Error Messages

**REQ-7.2.1**: The system SHALL return clear, actionable error messages for common client errors (invalid API key, rate limit exceeded, invalid request format).

**REQ-7.2.2**: The system SHALL use appropriate HTTP status codes: 200 (success), 401 (unauthorized), 422 (validation error), 429 (rate limited), 503 (service unavailable).

**REQ-7.2.3**: The system SHALL NOT leak internal implementation details in error messages returned to clients.

### 7.3 Portfolio Quality

**REQ-7.3.1**: The system SHALL demonstrate professional software engineering practices suitable for a Cloud Engineer internship portfolio.

**REQ-7.3.2**: The codebase SHALL be clean, well-documented, and easy to understand for reviewers.

**REQ-7.3.3**: The README SHALL present the project professionally with clear value proposition and technical depth.

**REQ-7.3.4**: The deployment documentation SHALL demonstrate cloud engineering knowledge and practical AWS experience.
