.PHONY: setup test check
setup:
	cd server && uv sync --locked

test:
	cd server && uv run --locked python -m pytest -q

check: check-secrets
	python3 tools/check_docs.py
	cd server && uv run --locked ruff format --check .
	cd server && uv run --locked ruff check .
	$(MAKE) test

.PHONY: check-secrets
check-secrets:
	python3 tools/check_secrets.py
