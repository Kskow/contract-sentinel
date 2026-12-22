import sys
from pathlib import Path
from unittest.mock import patch

from contract_sentinel.cli.common import load_project_classes
from contract_sentinel.config import Config

_ORDER_SCHEMA = """
from contract_sentinel import Role, contract
from excluded_settings import TOPIC

@contract(topic=TOPIC, role=Role.PRODUCER)
class OrderSchema:
    pass
"""


class TestLoadProjectClasses:
    @patch.object(sys, "path", [*sys.path])
    def test_a_schema_can_import_a_file_excluded_from_the_scan(self, tmp_path: Path) -> None:
        (tmp_path / "excluded_settings.py").write_text('TOPIC = "orders"\n')
        (tmp_path / "uses_settings.py").write_text(_ORDER_SCHEMA)

        classes = load_project_classes(Config(root=tmp_path, exclude=["excluded_settings"]))

        assert [cls.__name__ for cls in classes] == ["OrderSchema"]
