fe_dir := "src/amicus/web/frontend"

# Check formatting (backend + frontend)
fmt: fmt-be fmt-fe

# Check backend formatting
fmt-be:
    uv run ruff format --check .

# Check frontend formatting
fmt-fe:
    cd {{fe_dir}} && pnpm run fmt

# Fix formatting (backend + frontend)
fmt-fix: fmt-fix-be fmt-fix-fe

# Fix backend formatting
fmt-fix-be:
    uv run ruff format .

# Fix frontend formatting
fmt-fix-fe:
    cd {{fe_dir}} && pnpm run fmt-fix

# Check linting (backend + frontend)
lint: lint-be lint-fe

# Check backend linting
lint-be:
    uv run ruff check .

# Check frontend linting
lint-fe:
    cd {{fe_dir}} && pnpm run lint

# Fix linting (backend + frontend)
lint-fix: lint-fix-be lint-fix-fe

# Fix backend linting
lint-fix-be:
    uv run ruff check --fix .

# Fix frontend linting
lint-fix-fe:
    cd {{fe_dir}} && pnpm run lint-fix

# Run type checker (backend + frontend)
typecheck: typecheck-be typecheck-fe

# Run backend type checker
typecheck-be:
    uv run ty check

# Run frontend type checker
typecheck-fe:
    cd {{fe_dir}} && pnpm run typecheck

# Run all tests
test-all: test-unit test-integration test-e2e

# Run unit tests (backend + frontend)
test-unit: test-unit-be test-unit-fe

# Run backend unit tests
test-unit-be:
    uv run pytest tests/unit

# Run frontend unit tests
test-unit-fe:
    cd {{fe_dir}} && pnpm run test

# Run integration tests
test-integration:
    uv run pytest tests/integration

# Run e2e tests
test-e2e:
    uv run pytest tests/e2e

# Run tests that hit external services
test-external:
    uv run pytest -m external

# Fast pre-push check (backend + frontend)
gate: privacy gate-be gate-fe

# Backend gate
gate-be: fmt-be lint-be typecheck-be test-unit-be

# Frontend gate
gate-fe: fmt-fe lint-fe typecheck-fe test-unit-fe

# Full check
gate-expensive: gate test-integration test-e2e

# Everything including external
gate-external: gate-expensive test-external

# Ask the assistant the eval questions on a real model (synthetic seed only;
# needs OPENROUTER_API_KEY, a key for evals rather than a real User's)
eval-assistant *args:
    uv run python scripts/eval_assistant.py {{args}}

# Start backend dev server
dev-be:
    uv run uvicorn amicus.app:app --reload --no-access-log

# Start frontend dev server
dev-fe:
    cd {{fe_dir}} && pnpm run dev

# Start both dev servers
dev:
    #!/usr/bin/env bash
    just dev-be &
    just dev-fe &
    wait

# Scan tracked files for credentials and personal data (also runs in CI)
privacy:
    python3 scripts/privacy_scan.py

# Print a new VAPID key pair for Web Push (set VAPID_PRIVATE_KEY as a secret)
vapid-keys:
    @uv run python -c "from amicus.services.push import new_private_key as k, public_key_of as p; key = k(); print('VAPID_PRIVATE_KEY=' + key); print('public key: ' + p(key))"

# Start Storybook on synthetic fixtures (no backend needed)
storybook-fe:
    cd {{fe_dir}} && pnpm run storybook
