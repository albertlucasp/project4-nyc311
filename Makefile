.PHONY:

test:
	uv run pytest -q

profile:
	uv run --env-file .env python scripts/profile_api.py