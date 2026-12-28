.PHONY: setup setup-server test test-server check check-client
setup: setup-server
	bash tools/fetch-pub.sh
	cd client && $(CLIENT_SANDBOX) bash ../tools/client.sh setup

setup-server: setup-semgrep setup-pip-audit
	cd server && uv sync --locked

test: test-server
	cd client && $(CLIENT_SANDBOX) bash ../tools/client.sh test

test-server:
	cd server && uv run --locked python -m pytest -q

check: check-secrets check-types check-bandit check-deploy check-semgrep check-dependencies
	python3 tools/check_docs.py
	python3 tools/test_camera_manifest.py
	python3 tools/test_android_runner.py
	cd server && uv run --locked ruff format --check .
	cd server && uv run --locked ruff check .
	$(MAKE) test-server
	$(MAKE) check-client

check-client:
ifeq ($(GITHUB_ACTIONS),true)
	bash tools/ci-client.sh
else
	cd client && $(CLIENT_SANDBOX) bash ../tools/client.sh check
endif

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
		REDIS_PASSWORD=$$(python3 -c 'import secrets; print(secrets.token_hex(32))') \
		uv run --locked python manage.py check --deploy --fail-level WARNING

# The wheel includes a standalone native scanner. No Python frontend is invoked.
SEMGREP_ENV := tools/semgrep/.native
SEMGREP := $(SEMGREP_ENV)/osemgrep scan --experimental --metrics=off --disable-version-check --strict

.PHONY: setup-semgrep check-semgrep
setup-semgrep:
	uv pip install --no-deps --only-binary :all: --require-hashes --target $(SEMGREP_ENV) -r tools/semgrep/requirements.txt
	ln -sfn semgrep/bin/semgrep-core $(SEMGREP_ENV)/osemgrep

check-semgrep: setup-semgrep
	$(SEMGREP) --test --config tools/semgrep/django.yaml tools/semgrep/django.py
	find server -name .venv -prune -o -type f -name "*.py" -exec $(SEMGREP) --error --config tools/semgrep/django.yaml {} +

AUDIT_ENV := tools/pip-audit/.venv

.PHONY: setup-pip-audit check-dependencies check-pip-audit check-osv
setup-pip-audit:
	test -x $(AUDIT_ENV)/bin/python || uv venv --python 3.12 $(AUDIT_ENV)
	uv pip sync --require-hashes --only-binary :all: --python $(AUDIT_ENV)/bin/python tools/pip-audit/requirements.txt

# Both audits use the same offline PyPI snapshot. Run once per invocation.
check-osv check-pip-audit: check-dependencies
check-dependencies: setup-server
	server/.venv/bin/python -m unittest discover -s tools/osv
	$(AUDIT_ENV)/bin/python -m unittest discover -s tools/pip-audit
	sh tools/osv/check.sh

.PHONY: services
services:
	docker compose up -d --wait --wait-timeout 100

.PHONY: run
run: services
	cd server && uv run --locked --env-file ../.env bash ../tools/run-local.sh
