# Tasks: LLM Gateway

## Phase 1: Project Setup, Config, Single-Provider /v1/chat

### 1.1 Project Structure and Dependencies

- [ ] 1.1.1 Create project directory structure (api/, services/, providers/, models/, config/, tests/, scripts/, docs/)
- [ ] 1.1.2 Initialize Poetry project with pyproject.toml
- [ ] 1.1.3 Add core dependencies: FastAPI, Uvicorn, Pydantic, httpx, SQLAlchemy, PyYAML, python-dotenv
- [ ] 1.1.4 Add dev dependencies: pytest, pytest-asyncio, pytest-cov, pytest-mock, hypothesis, black, ruff, mypy, freezegun
- [ ] 1.1.5 Create .gitignore file (include .env, __pycache__, .pytest_cache, .mypy_cache, *.pyc, gateway.db)
- [ ] 1.1.6 Create .env.example with GEMINI_API_KEY and GROQ_API_KEY placeholders

### 1.2 Configuration System

- [ ] 1.2.1 Create models/config.py with Pydantic models (ProviderConfig, RoutingRuleConfig, CircuitBreakerConfig, RateLimitConfig, GatewayConfig)
- [ ] 1.2.2 Create config/config.yaml with Gemini provider configuration, basic routing rules, circuit breaker settings, rate limit settings, database URL, and sample API keys
- [ ] 1.2.3 Create config/loader.py to load YAML config and environment variables using python-dotenv
- [ ] 1.2.4 Add configuration validation at load time using Pydantic
- [ ] 1.2.5 Create config/config.test.yaml for test environment with mock settings

### 1.3 Data Models and Database

- [ ] 1.3.1 Create models/schemas.py with Pydantic models (Message, ChatRequest, ChatResponse, TokenUsage, ResponseMetadata, ErrorInfo)
- [ ] 1.3.2 Create models/database.py with SQLAlchemy models (RequestLog table definition)
- [ ] 1.3.3 Create database initialization function with index creation (timestamp, provider, model columns)
- [ ] 1.3.4 Set up SQLAlchemy engine and session factory
- [ ] 1.3.5 Test SQLite database creation and connection

### 1.4 Gemini Provider Implementation

- [ ] 1.4.1 Create providers/base.py with abstract LLMProvider base class (complete, health_check, estimate_cost methods)
- [ ] 1.4.2 Create providers/gemini.py implementing GeminiProvider
- [ ] 1.4.3 Implement Gemini API message format conversion (convert standard messages to Gemini parts structure)
- [ ] 1.4.4 Implement Gemini completion with httpx AsyncClient
- [ ] 1.4.5 Add timeout handling (default 30 seconds)
- [ ] 1.4.6 Implement token counting and cost estimation for Gemini (free tier = $0.00)
- [ ] 1.4.7 Add health check for Gemini API
- [ ] 1.4.8 Write unit tests for GeminiProvider with mocked httpx responses

### 1.5 Basic /v1/chat Endpoint

- [ ] 1.5.1 Create api/main.py with FastAPI application initialization
- [ ] 1.5.2 Create api/routes/chat.py with POST /v1/chat endpoint
- [ ] 1.5.3 Implement request validation using ChatRequest Pydantic model
- [ ] 1.5.4 Implement basic request processing: call Gemini provider directly (no routing yet)
- [ ] 1.5.5 Format response with ChatResponse model including metadata (provider, model, latency_ms, tokens, cost, fallback_used=False)
- [ ] 1.5.6 Add error handling with appropriate HTTP status codes (422 for validation, 503 for provider failure)
- [ ] 1.5.7 Test endpoint with curl requests

### 1.6 Request Logging

- [ ] 1.6.1 Create services/logger.py with RequestLogger class
- [ ] 1.6.2 Implement SHA256 API key hashing for privacy
- [ ] 1.6.3 Implement async log_request method to insert records into RequestLog table
- [ ] 1.6.4 Integrate logging into /v1/chat endpoint (log every request after completion)
- [ ] 1.6.5 Test that requests are logged to database correctly
- [ ] 1.6.6 Verify logged data includes all required fields (timestamp, hashed key, provider, model, tokens, latency, cost, status)

**Phase 1 Deliverable**: Working /v1/chat endpoint with Gemini provider, request validation, database logging, and basic error handling. Test with curl and verify data logged to SQLite.

---

## Phase 2: Second Provider, Routing, Retries, Fallback, Circuit Breaker

### 2.1 OpenAI-Compatible Provider Implementation

- [ ] 2.1.1 Create providers/openai_compatible.py implementing OpenAICompatibleProvider
- [ ] 2.1.2 Add constructor accepting base_url and provider name (e.g., Groq)
- [ ] 2.1.3 Implement OpenAI message format (already standard, minimal conversion needed)
- [ ] 2.1.4 Implement completion method calling /chat/completions endpoint
- [ ] 2.1.5 Implement token counting from response
- [ ] 2.1.6 Implement cost estimation using configured pricing (e.g., Groq pricing)
- [ ] 2.1.7 Add health check for OpenAI-compatible endpoint
- [ ] 2.1.8 Add Groq provider configuration to config.yaml
- [ ] 2.1.9 Write unit tests for OpenAICompatibleProvider with mocked responses

### 2.2 Retry with Exponential Backoff

- [ ] 2.2.1 Create services/retry.py with retry_with_exponential_backoff async function
- [ ] 2.2.2 Implement exponential backoff algorithm (base_delay * 2^attempt, capped at max_delay)
- [ ] 2.2.3 Add jitter (random 0-10% of delay) to prevent thundering herd
- [ ] 2.2.4 Distinguish retryable errors (timeout, connection) from non-retryable (auth, validation)
- [ ] 2.2.5 Integrate retry logic into LLMProvider base class _retry_with_backoff method
- [ ] 2.2.6 Add configurable max_retries per provider
- [ ] 2.2.7 Write unit tests for retry logic with mocked time and failures
- [ ] 2.2.8 Write property-based tests (Hypothesis) for retry delay calculation

### 2.3 Request Router

- [ ] 2.3.1 Create services/router.py with RequestRouter class
- [ ] 2.3.2 Implement _calculate_prompt_complexity method (consider length, code blocks, message count, keywords)
- [ ] 2.3.3 Implement _extract_last_user_message helper method
- [ ] 2.3.4 Implement _matches_rule method for rule condition evaluation
- [ ] 2.3.5 Implement route method: evaluate rules by priority, return (provider_name, model_name) tuple
- [ ] 2.3.6 Handle "auto" vs explicit model selection
- [ ] 2.3.7 Load routing rules from config.yaml and sort by priority
- [ ] 2.3.8 Add example routing rules to config.yaml (short prompts → Gemini Flash, long/complex → Groq)
- [ ] 2.3.9 Write unit tests for complexity calculation and rule matching
- [ ] 2.3.10 Write property-based tests (Hypothesis) for routing determinism

### 2.4 Circuit Breaker

- [ ] 2.4.1 Create services/circuit_breaker.py with CircuitState enum (CLOSED, OPEN, HALF_OPEN)
- [ ] 2.4.2 Create CircuitBreakerState class with state, failure_count, success_count, last_failure_time
- [ ] 2.4.3 Implement should_allow_request method with state transition logic
- [ ] 2.4.4 Implement record_success method (reset failures, increment successes in HALF_OPEN, transition to CLOSED if threshold reached)
- [ ] 2.4.5 Implement record_failure method (increment failures, transition CLOSED→OPEN at threshold, HALF_OPEN→OPEN immediately)
- [ ] 2.4.6 Create CircuitBreaker class managing multiple CircuitBreakerState instances per provider
- [ ] 2.4.7 Implement can_execute method checking if provider circuit allows requests
- [ ] 2.4.8 Implement get_state method returning current circuit state
- [ ] 2.4.9 Load circuit breaker config from config.yaml (failure_threshold=5, cooldown_seconds=60, success_threshold=2)
- [ ] 2.4.10 Write unit tests for all state transitions with mocked time
- [ ] 2.4.11 Write property-based tests (Hypothesis) for circuit breaker state consistency

### 2.5 Fallback Logic Integration

- [ ] 2.5.1 Create services/orchestrator.py with process_chat_request function
- [ ] 2.5.2 Implement main request processing algorithm: route → try primary → record circuit breaker → fallback on failure
- [ ] 2.5.3 Add provider selection logic considering circuit breaker state
- [ ] 2.5.4 Implement fallback provider loop attempting each available provider
- [ ] 2.5.5 Track fallback_used flag accurately (False for primary success, True for fallback success)
- [ ] 2.5.6 Return HTTP 503 if all providers fail with detailed error message
- [ ] 2.5.7 Integrate orchestrator into /v1/chat endpoint
- [ ] 2.5.8 Log all provider attempts (both failures and final success)
- [ ] 2.5.9 Write integration tests for fallback scenarios (primary fails, fallback succeeds)
- [ ] 2.5.10 Write integration tests for all-providers-failed scenario

**Phase 2 Deliverable**: Full routing, retry, fallback, and circuit breaker functionality. /v1/chat endpoint intelligently routes requests, retries failures, falls back to secondary provider, and tracks provider health. Test with both providers configured.

---

## Phase 3: Database Logging, /v1/stats, /health, Auth, Rate Limiting

### 3.1 Analytics Service

- [ ] 3.1.1 Create services/analytics.py with AnalyticsService class
- [ ] 3.1.2 Implement get_stats method querying RequestLog table with time window filter
- [ ] 3.1.3 Implement per-model aggregations (average latency, p95 latency, error rate, total requests, total tokens, total cost)
- [ ] 3.1.4 Implement _calculate_percentile helper method with linear interpolation
- [ ] 3.1.5 Implement overall aggregations (total requests, success rate, average latency, total cost)
- [ ] 3.1.6 Format results as dictionary matching StatsResponse schema
- [ ] 3.1.7 Write unit tests for percentile calculation
- [ ] 3.1.8 Write integration tests with sample database records

### 3.2 /v1/stats Endpoint

- [ ] 3.2.1 Create api/routes/stats.py with GET /v1/stats endpoint
- [ ] 3.2.2 Add query parameter for time window (default 24 hours)
- [ ] 3.2.3 Call AnalyticsService.get_stats and return formatted response
- [ ] 3.2.4 Add error handling for database connection failures (return 503)
- [ ] 3.2.5 Create StatsResponse and ModelStats Pydantic models
- [ ] 3.2.6 Test endpoint returns correct statistics

### 3.3 Health Check Service

- [ ] 3.3.1 Create services/health.py with HealthService class
- [ ] 3.3.2 Implement check_health method: query circuit breaker states, test database connection
- [ ] 3.3.3 Determine overall status (healthy/degraded/unhealthy) based on provider and DB availability
- [ ] 3.3.4 Format provider health details (circuit state, available/unavailable)
- [ ] 3.3.5 Format database status (connected/disconnected)
- [ ] 3.3.6 Write unit tests for health status logic

### 3.4 /health Endpoint

- [ ] 3.4.1 Create api/routes/health.py with GET /health endpoint
- [ ] 3.4.2 Call HealthService.check_health and return HealthResponse
- [ ] 3.4.3 Ensure endpoint does NOT require authentication
- [ ] 3.4.4 Add error handling to prevent endpoint crashes
- [ ] 3.4.5 Create HealthResponse and ProviderHealth Pydantic models
- [ ] 3.4.6 Test endpoint with various provider states

### 3.5 Authentication Middleware

- [ ] 3.5.1 Create api/middleware/auth.py with AuthService class
- [ ] 3.5.2 Load valid gateway API keys from config
- [ ] 3.5.3 Implement validate_key method checking X-API-Key header against valid keys
- [ ] 3.5.4 Create FastAPI dependency for authentication (get_api_key)
- [ ] 3.5.5 Return HTTP 401 for missing or invalid API key
- [ ] 3.5.6 Apply authentication to /v1/chat and /v1/stats endpoints
- [ ] 3.5.7 Verify /health endpoint remains unauthenticated
- [ ] 3.5.8 Write unit tests for authentication validation

### 3.6 Rate Limiting

- [ ] 3.6.1 Create api/middleware/rate_limit.py with TokenBucket class
- [ ] 3.6.2 Implement token bucket algorithm: tokens, capacity, refill_rate, last_refill
- [ ] 3.6.3 Implement consume method with time-based refilling
- [ ] 3.6.4 Create RateLimiter class managing buckets per API key
- [ ] 3.6.5 Implement check_rate_limit method returning True (allowed) or False (rate limited)
- [ ] 3.6.6 Create FastAPI dependency for rate limiting
- [ ] 3.6.7 Return HTTP 429 with Retry-After header when rate limited
- [ ] 3.6.8 Apply rate limiting to /v1/chat and /v1/stats endpoints
- [ ] 3.6.9 Load rate limit config from config.yaml (enabled flag, requests_per_minute)
- [ ] 3.6.10 Write unit tests for token bucket algorithm with mocked time
- [ ] 3.6.11 Write property-based tests (Hypothesis) for token bucket capacity invariant
- [ ] 3.6.12 Write integration tests for rate limit enforcement

**Phase 3 Deliverable**: Complete observability with /v1/stats and /health endpoints, API key authentication, and per-key rate limiting. All endpoints functional and tested.

---

## Phase 4: Tests, Benchmark Script, Dockerfile, docker-compose

### 4.1 Unit Test Suite

- [ ] 4.1.1 Create tests/test_router.py with comprehensive routing tests (complexity calculation, rule matching, priority ordering)
- [ ] 4.1.2 Create tests/test_circuit_breaker.py testing all state transitions, failure counting, cooldown
- [ ] 4.1.3 Create tests/test_rate_limiter.py testing token bucket refilling, consumption, capacity limits
- [ ] 4.1.4 Create tests/test_providers.py testing both Gemini and OpenAI-compatible providers with mocked httpx
- [ ] 4.1.5 Create tests/test_auth.py testing valid/invalid key scenarios
- [ ] 4.1.6 Create tests/test_analytics.py testing percentile calculations and aggregations
- [ ] 4.1.7 Ensure all tests use mocked dependencies (no real API calls)
- [ ] 4.1.8 Verify tests run fast (<5 seconds total)

### 4.2 Property-Based Tests

- [ ] 4.2.1 Create tests/test_properties.py with Hypothesis tests
- [ ] 4.2.2 Test cost calculation monotonicity (more tokens = higher or equal cost)
- [ ] 4.2.3 Test token bucket capacity invariant (0 ≤ tokens ≤ capacity)
- [ ] 4.2.4 Test circuit breaker state consistency (valid state transitions only)
- [ ] 4.2.5 Test routing determinism (same input = same output)
- [ ] 4.2.6 Test retry delay bounds (delay ≤ max_delay)

### 4.3 Integration Tests

- [ ] 4.3.1 Create tests/test_integration.py with end-to-end tests
- [ ] 4.3.2 Test complete request flow with mock providers
- [ ] 4.3.3 Test fallback behavior (primary fails, fallback succeeds)
- [ ] 4.3.4 Test all-providers-failed scenario
- [ ] 4.3.5 Test database logging persistence
- [ ] 4.3.6 Test rate limiting integration (burst requests)
- [ ] 4.3.7 Test authentication integration (valid/invalid keys)
- [ ] 4.3.8 Use in-memory SQLite for test database
- [ ] 4.3.9 Use test configuration file (config.test.yaml)

### 4.4 Test Coverage

- [ ] 4.4.1 Configure pytest-cov for coverage reporting
- [ ] 4.4.2 Run pytest with coverage: `pytest --cov=. --cov-report=html --cov-report=term`
- [ ] 4.4.3 Verify ≥80% overall coverage
- [ ] 4.4.4 Verify 100% coverage for critical paths: router, circuit_breaker, retry logic
- [ ] 4.4.5 Generate HTML coverage report for review

### 4.5 Benchmark Script

- [ ] 4.5.1 Create scripts/benchmark.py with argparse CLI (gateway URL, API key, num requests)
- [ ] 4.5.2 Create diverse test prompts list (short queries, long queries, code-related, conversational)
- [ ] 4.5.3 Implement async request sending with httpx
- [ ] 4.5.4 Collect metrics: latency per request, success/failure, provider used, cost
- [ ] 4.5.5 Calculate statistics: average latency, p95 latency, success rate, total cost per model
- [ ] 4.5.6 Format results as markdown table
- [ ] 4.5.7 Save results to docs/benchmark.md with timestamp and configuration
- [ ] 4.5.8 Add error handling and progress reporting
- [ ] 4.5.9 Document benchmark script usage in README

### 4.6 Dockerfile

- [ ] 4.6.1 Create Dockerfile with multi-stage build
- [ ] 4.6.2 Stage 1: Use python:3.11-slim, install Poetry, copy pyproject.toml and poetry.lock, install dependencies
- [ ] 4.6.3 Stage 2: Use python:3.11-slim, copy installed packages from Stage 1, copy application code
- [ ] 4.6.4 Create non-root user (appuser) for security
- [ ] 4.6.5 Set working directory and expose port 8000
- [ ] 4.6.6 Use CMD to run uvicorn server
- [ ] 4.6.7 Test Docker build: `docker build -t llm-gateway .`
- [ ] 4.6.8 Test Docker run: `docker run -p 8000:8000 --env-file .env llm-gateway`

### 4.7 docker-compose

- [ ] 4.7.1 Create docker-compose.yml defining services: gateway, postgres (optional)
- [ ] 4.7.2 Configure gateway service: build context, ports (8000:8000), env_file (.env), volumes (for config), depends_on postgres
- [ ] 4.7.3 Configure postgres service: image postgres:15, environment (POSTGRES_DB, POSTGRES_USER, POSTGRES_PASSWORD), volumes (data persistence)
- [ ] 4.7.4 Add healthcheck for postgres service
- [ ] 4.7.5 Document docker-compose usage in README
- [ ] 4.7.6 Test: `docker-compose up` and verify service starts
- [ ] 4.7.7 Test: Send requests to localhost:8000 and verify responses

**Phase 4 Deliverable**: Complete test suite (unit, property-based, integration) with ≥80% coverage, working benchmark script, production Dockerfile, and docker-compose for local development. All tests pass, Docker builds successfully.

---

## Phase 5: README, Architecture Diagram, AWS Deployment Guide, GitHub Actions

### 5.1 README.md

- [ ] 5.1.1 Write project overview section (purpose, features, use case)
- [ ] 5.1.2 Add features list (routing, fallback, circuit breaker, cost tracking, rate limiting, etc.)
- [ ] 5.1.3 Create architecture diagram using Mermaid (client → gateway → providers → database)
- [ ] 5.1.4 Write quick start section with Docker commands
- [ ] 5.1.5 Write setup instructions: clone repo, copy .env.example, fill API keys, install dependencies, run with Poetry
- [ ] 5.1.6 Add configuration section documenting config.yaml structure and options
- [ ] 5.1.7 Add API documentation section with example curl requests for /v1/chat, /v1/stats, /health
- [ ] 5.1.8 Include example request/response payloads
- [ ] 5.1.9 Add benchmark results section (reference docs/benchmark.md)
- [ ] 5.1.10 Write development section (run tests, format code, type check, build Docker)
- [ ] 5.1.11 Add deployment section linking to docs/deploy-aws.md
- [ ] 5.1.12 Write future improvements section (Redis for distributed rate limiting, Prometheus metrics, more providers, caching, etc.)
- [ ] 5.1.13 Add license section (choose appropriate license, e.g., MIT)
- [ ] 5.1.14 Add acknowledgments/credits
- [ ] 5.1.15 Proofread and ensure professional quality

### 5.2 Architecture Diagram

- [ ] 5.2.1 Create detailed Mermaid diagram in README showing all components
- [ ] 5.2.2 Show client, API layer, middleware (auth, rate limit), router, circuit breaker, providers, database
- [ ] 5.2.3 Show data flow with arrows
- [ ] 5.2.4 Label key operations (validate, route, retry, fallback, log)
- [ ] 5.2.5 Ensure diagram is clear and professional

### 5.3 AWS Deployment Guide

- [ ] 5.3.1 Create docs/deploy-aws.md with step-by-step instructions
- [ ] 5.3.2 Section: Prerequisites (AWS account, AWS CLI, Docker installed locally, API keys obtained)
- [ ] 5.3.3 Section: EC2 Deployment - Launch EC2 instance (t3.small or similar)
- [ ] 5.3.4 Section: EC2 Deployment - Configure security group (allow port 8000, SSH port 22)
- [ ] 5.3.5 Section: EC2 Deployment - SSH into instance
- [ ] 5.3.6 Section: EC2 Deployment - Install Docker and docker-compose on EC2
- [ ] 5.3.7 Section: EC2 Deployment - Clone repository and configure .env
- [ ] 5.3.8 Section: EC2 Deployment - Build Docker image and run container
- [ ] 5.3.9 Section: EC2 Deployment - Test endpoint from public IP
- [ ] 5.3.10 Section: Lambda Deployment (Optional) - Create Lambda function with container image
- [ ] 5.3.11 Section: Lambda Deployment - Configure API Gateway to trigger Lambda
- [ ] 5.3.12 Section: Lambda Deployment - Set environment variables in Lambda configuration
- [ ] 5.3.13 Section: Lambda Deployment - Deploy and test via API Gateway URL
- [ ] 5.3.14 Add cost estimates for running on AWS
- [ ] 5.3.15 Add monitoring recommendations (CloudWatch logs, metrics)
- [ ] 5.3.16 Add security best practices (IAM roles, secrets manager)

### 5.4 GitHub Actions Workflow

- [ ] 5.4.1 Create .github/workflows/ci.yml
- [ ] 5.4.2 Configure workflow trigger: on push to main and pull requests
- [ ] 5.4.3 Add job: test - Set up Python 3.11, install Poetry, install dependencies
- [ ] 5.4.4 Add step: Run pytest with coverage
- [ ] 5.4.5 Add step: Check coverage threshold (fail if <80%)
- [ ] 5.4.6 Add step: Run Black format check
- [ ] 5.4.7 Add step: Run Ruff linting
- [ ] 5.4.8 Add step: Run mypy type checking
- [ ] 5.4.9 Add job: build - Build Docker image
- [ ] 5.4.10 Add step (optional): Push Docker image to registry (Docker Hub or ECR) on main branch
- [ ] 5.4.11 Add workflow status badge to README
- [ ] 5.4.12 Test workflow by pushing changes and verifying it runs

### 5.5 Additional Documentation

- [ ] 5.5.1 Create docs/api.md with detailed API documentation (OpenAPI/Swagger link, endpoint descriptions)
- [ ] 5.5.2 Create docs/configuration.md with comprehensive config guide (all options explained)
- [ ] 5.5.3 Create docs/development.md with contributor guide (how to add new providers, run tests, debug)
- [ ] 5.5.4 Ensure docs/benchmark.md exists with actual benchmark results (or placeholder explaining how to generate)
- [ ] 5.5.5 Add comments to config.yaml explaining each field

### 5.6 Final Quality Checks

- [ ] 5.6.1 Run full test suite and verify all tests pass
- [ ] 5.6.2 Run Black, Ruff, mypy and fix any issues
- [ ] 5.6.3 Build Docker image and verify it runs successfully
- [ ] 5.6.4 Run docker-compose up and test all endpoints
- [ ] 5.6.5 Review all documentation for typos and clarity
- [ ] 5.6.6 Verify .env is in .gitignore and not committed
- [ ] 5.6.7 Verify no hardcoded credentials anywhere in codebase
- [ ] 5.6.8 Run benchmark script and verify results are saved
- [ ] 5.6.9 Test GitHub Actions workflow
- [ ] 5.6.10 Review README for professional quality and completeness

**Phase 5 Deliverable**: Complete professional documentation including README with architecture diagram, detailed AWS deployment guide, working GitHub Actions CI/CD pipeline. Project is portfolio-ready for Cloud Engineer internship applications.

---

## Summary

**Total Tasks**: 185 tasks organized into 5 phases

**Key Milestones**:
- Phase 1: Basic working service with single provider ✅
- Phase 2: Full routing, retry, fallback, circuit breaker ✅
- Phase 3: Complete observability, auth, rate limiting ✅
- Phase 4: Tests, benchmarking, containerization ✅
- Phase 5: Professional documentation and deployment ✅

**Technologies**: Python 3.11, FastAPI, Uvicorn, httpx, Pydantic, SQLAlchemy, SQLite/PostgreSQL, pytest, Hypothesis, Docker, docker-compose, GitHub Actions

**Testing**: Unit tests (mocked), property-based tests (Hypothesis), integration tests (end-to-end), ≥80% coverage

**Deployment**: Docker containerization, AWS EC2 guide, optional AWS Lambda guide, GitHub Actions CI/CD

**Documentation**: Professional README, architecture diagrams, API docs, deployment guides, benchmark results
