import subprocess
import sys
from pathlib import Path

# Not looked up on PATH: `just test-wheel` must never run the command of the project's own venv.
_CONTRACT_WARDEN = Path(sys.executable).with_name("contract-warden")

_PRODUCER = """
from marshmallow import Schema, fields
from contract_warden import Role, contract

@contract(topic="orders.created", role=Role.PRODUCER)
class OrderCreated(Schema):
    id = fields.Integer(required=True)
    amount = fields.Float(required=True)
"""

_CONSUMER = """
from marshmallow import Schema, fields
from contract_warden import Role, contract

@contract(topic="orders.created", role=Role.CONSUMER)
class OrderCreatedEvent(Schema):
    id = fields.Integer(required=True)
    amount = fields.Float(required=True)
"""


def _create_repository(directory: Path, s3_bucket: str, schema: str) -> None:
    directory.mkdir()
    (directory / "pyproject.toml").write_text(
        f'[tool.contract-warden]\nrepository = "{directory.name}"\ns3_bucket = "{s3_bucket}"\n'
    )
    (directory / "events.py").write_text(schema)


def _run_contract_warden(repository: Path, *arguments: str) -> tuple[int, str]:
    result = subprocess.run(
        [_CONTRACT_WARDEN, *arguments],
        cwd=repository,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    return result.returncode, result.stdout


class TestTwoRepositories:
    def test_a_breaking_change_fails_after_both_sides_published(
        self, project: Path, s3_bucket: str
    ) -> None:
        orders = project / "orders-service"
        billing = project / "billing-service"
        _create_repository(orders, s3_bucket, _PRODUCER)
        _create_repository(billing, s3_bucket, _CONSUMER)

        exit_code, output = _run_contract_warden(orders, "publish-contracts")
        assert exit_code == 0, output

        exit_code, output = _run_contract_warden(billing, "validate-local-contracts")
        assert exit_code == 0, output

        exit_code, output = _run_contract_warden(billing, "publish-contracts")
        assert exit_code == 0, output

        exit_code, output = _run_contract_warden(
            orders, "validate-published-contracts", "--verbose"
        )
        assert exit_code == 0, output
        assert "✓  orders.created\n       orders-service/OrderCreated vs billing-service" in output

        (orders / "events.py").write_text(_PRODUCER.replace("amount", "total"))
        exit_code, output = _run_contract_warden(orders, "validate-local-contracts")
        assert exit_code == 1, output
        assert "[CRITICAL] MISSING_FIELD @ amount" in output
