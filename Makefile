.PHONY: dev backend frontend install test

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
