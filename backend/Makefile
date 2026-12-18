PORT ?= 8091
HOST ?= 127.0.0.1

.PHONY: run install test integration lint

run: ## Start the dev server with auto-reload
	uv run uvicorn consort_check_backend.main:app --reload --host $(HOST) --port $(PORT)

install: ## Install dependencies
	uv sync

test: ## Run the test suite
	uv run pytest

integration: ## Run integration tests against a fresh docker-compose stack (needs Docker)
	uv run pytest integration

lint: ## Lint with ruff
	uvx ruff check src tests
