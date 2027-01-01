# Airflow image with the project's Python dependencies built in at build time.
# The project code is NOT copied: compose bind-mounts the repo at /opt/nyc311.
# Build from the repo root, because the COPY below reads files that live there:
#   docker build -f Docker/Airflow/Dockerfile -t nyc311-airflow .
FROM apache/airflow:3.4.1-python3.12

# Pin uv to the version used locally (uv.lock was written by it). The base image
# ships its own, newer uv in /home/airflow/.local/bin, so put ours first in PATH.
COPY --from=ghcr.io/astral-sh/uv:0.12.15 /uv /uvx /opt/uv/bin/

ENV PATH="/opt/uv/bin:${PATH}"

# /opt is root-only, so create the venv folder as root and hand it over.
# Group 0 + group-write, not a fixed user: compose runs the container as
# ${AIRFLOW_UID}:0, and AIRFLOW_UID differs per machine while the group does not.
USER root

RUN mkdir -p /opt/uv-venv && \
    chown airflow:0 /opt/uv-venv && \
    chmod 775 /opt/uv-venv

USER airflow

ENV UV_PROJECT_ENVIRONMENT=/opt/uv-venv

WORKDIR /opt/nyc311

# Only the dependency files, so the slow uv sync below reruns only when they change.
COPY --chown=airflow:0 pyproject.toml uv.lock .python-version ./

# --frozen: install exactly what uv.lock says, never re-resolve it.
# --no-dev: skip pytest/ruff; dbt comes from the "transform" default group.
# --no-install-project: nyc311 itself needs src/, which arrives via the mount.
# --no-cache: otherwise uv's download cache (~126 MB) stays inside the image.
# The "VIRTUAL_ENV ... will be ignored" warning is expected: that variable points
# at Airflow's own environment, and we want /opt/uv-venv.
RUN uv sync --frozen --no-dev --no-install-project --no-cache
