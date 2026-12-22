ARG PYTHON_VERSION=3.12
FROM python:${PYTHON_VERSION}-slim

# Keep in step with the uv version in .github/workflows/publish.yml.
COPY --from=ghcr.io/astral-sh/uv:0.13.15 /uv /usr/local/bin/uv

# Outside /app, because docker-compose.yml mounts the sources there.
ENV UV_PROJECT_ENVIRONMENT=/opt/venv
ENV PATH="/opt/venv/bin:$PATH"

WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-install-project
COPY . .
RUN uv sync --frozen
