.PHONY: test test-live profile extract

test:
	uv run pytest -q

test-live:
	uv run --env-file .env pytest -m live -q

profile:
	uv run --env-file .env python -m scripts.profile_api

extract:
	uv run --env-file .env python -m nyc311.extract --logical-date $(D)

baseline:
<<<<<<< Updated upstream
        uv run --env-file .env python -m nyc311.baseline --since $(SINCE)

pull-raw:
        uv run python -m nyc311.pull_raw
=======
    uv run --env-file .env python -m nyc311.baseline --since $(SINCE)

pull-raw:
    uv run python -m nyc311.pull_raw
>>>>>>> Stashed changes
