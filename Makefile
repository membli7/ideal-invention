.PHONY: setup test check
setup: setup-semgrep
	cd server && uv sync --locked

test:
	cd server && uv run --locked python -m pytest -q

check: check-secrets check-types check-bandit check-deploy check-semgrep
	python3 tools/check_docs.py
	cd server && uv run --locked ruff format --check .
	cd server && uv run --locked ruff check .
	$(MAKE) test

.PHONY: check-secrets
check-secrets:
	python3 tools/check_secrets.py

.PHONY: check-types check-bandit check-deploy
check-types:
	cd server && uv run --locked mypy --strict .

check-bandit:
	cd server && uv run --locked bandit -r . -x ./.venv

check-deploy:
	cd server && DJANGO_SETTINGS_MODULE=config.settings \
		DJANGO_ALLOWED_HOSTS=shop.example.test \
		DJANGO_SECRET_KEY=$$(python3 -c 'import secrets; print(secrets.token_urlsafe(64))') \
		POSTGRES_PASSWORD=$$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))') \
		uv run --locked python manage.py check --deploy --fail-level WARNING

SEMGREP_ENV := tools/semgrep/.venv
SEMGREP := $(SEMGREP_ENV)/bin/semgrep scan --metrics=off --disable-version-check --strict

.PHONY: setup-semgrep check-semgrep
setup-semgrep:
	test -x $(SEMGREP_ENV)/bin/python || uv venv --python 3.12 $(SEMGREP_ENV)
	uv pip sync --require-hashes --only-binary :all: --python $(SEMGREP_ENV)/bin/python tools/semgrep/requirements.txt

check-semgrep: setup-semgrep
	$(SEMGREP) --test --config tools/semgrep/django.yaml tools/semgrep/django.py
	find server -name .venv -prune -o -type f -name "*.py" -exec $(SEMGREP) --error --config tools/semgrep/django.yaml {} +
