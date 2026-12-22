app := "docker compose run --rm app"
coverage := "--cov=contract_sentinel --cov-report=term-missing --cov-fail-under=95"

# The full quality gate, the same as in CI. Other Python versions: PYTHON_VERSION=3.15 just check
check: lint typecheck (test coverage) test-minimum-versions test-wheel

# Check lint rules and formatting
lint:
    {{app}} uv run ruff check .
    {{app}} uv run ruff format --check .

# Fix lint violations and formatting
fix:
    {{app}} uv run ruff check --fix .
    {{app}} uv run ruff format .

typecheck:
    {{app}} uv run ty check

# Run the tests; arguments go to pytest, e.g. `just test -n0 --pdb`
test *arguments:
    {{app}} uv run pytest {{arguments}}

# Run the tests on the oldest versions pyproject.toml allows; keep them in step
test-minimum-versions:
    {{app}} uv run --with "marshmallow==3.18.0" --with "typer==0.13.0" --with "boto3==1.42.70" pytest

# Install the built wheel with the newest dependencies, as a user would, and run the end-to-end test
test-wheel:
    {{app}} sh -c 'uv build --out-dir /tmp/dist && \
        uv run --isolated --no-project --with "$(ls /tmp/dist/*.whl)[all]" --with pytest \
        pytest -o addopts= tests/integration/test_end_to_end.py'

# Open a shell in the app container
docker-shell:
    {{app}} bash

# Stop LocalStack and remove the containers
docker-down:
    docker compose down
