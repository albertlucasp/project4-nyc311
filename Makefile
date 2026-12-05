.PHONY: test, test-live, profile

test:
	uv run pytest -q

test-live:
	uv run --env-file .env pytest -m live -q

profile:
	uv run --env-file .env python scripts/profile_api.py