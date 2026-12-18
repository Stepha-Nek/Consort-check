.PHONY: dev backend frontend install test integration e2e docker docker-run

dev: ## Run backend (:8091) and frontend (:8080) together; Ctrl-C stops both
	@trap 'kill 0' INT TERM EXIT; \
	$(MAKE) -C backend run & \
	(cd frontend && npm run dev) & \
	wait

backend: ## Run only the backend
	$(MAKE) -C backend run

frontend: ## Run only the frontend
	cd frontend && npm run dev

install: ## Install backend and frontend dependencies
	$(MAKE) -C backend install
	cd frontend && npm install

test: ## Run backend and frontend tests
	$(MAKE) -C backend test
	cd frontend && npm test

integration: ## Run integration tests against a fresh docker-compose stack (needs Docker)
	$(MAKE) -C backend integration

e2e: ## Run Playwright browser tests against a fresh docker-compose stack (needs Docker)
	cd e2e && npm ci && npx playwright install chromium && npx playwright test

docker: ## Build the all-in-one Docker image
	docker build -t consort-check .

docker-run: docker ## Build and run it at http://localhost:8000
	docker run --rm -p 8000:8000 -v consort-data:/data consort-check
