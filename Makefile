.PHONY: verify frontend-verify backend-verify

verify: backend-verify frontend-verify

backend-verify:
	cd backend && .venv/bin/python -m ruff check app tests
	cd backend && .venv/bin/python -m pytest -q

frontend-verify:
	cd frontend && npm run lint
	cd frontend && npm run typecheck
	cd frontend && npm test
	cd frontend && npm run build
