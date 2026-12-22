import json
import sys
import time
from pathlib import Path
from types import ModuleType
from unittest.mock import patch

import pytest

from contract_sentinel.adapters.class_loader import load_marked_classes
from contract_sentinel.config import DEFAULT_EXCLUDE_PATTERNS
from contract_sentinel.domain.errors import SchemaImportError

_ORDER_SCHEMA = """
from contract_sentinel import Role, contract

@contract(topic="orders", role=Role.PRODUCER)
class OrderSchema:
    pass
"""


class TestLoadMarkedClasses:
    def test_returns_only_classes_marked_themselves(self, tmp_path: Path) -> None:
        subclass = "\nclass InternalOrderSchema(OrderSchema):\n    pass\n"
        (tmp_path / "marked.py").write_text(_ORDER_SCHEMA + subclass)

        classes = load_marked_classes(tmp_path)

        assert [cls.__name__ for cls in classes] == ["OrderSchema"]

    def test_returns_a_class_once_when_another_file_imports_it(self, tmp_path: Path) -> None:
        (tmp_path / "shared_orders.py").write_text(_ORDER_SCHEMA)
        (tmp_path / "uses_orders.py").write_text("from shared_orders import OrderSchema\n")

        classes = load_marked_classes(tmp_path)

        assert [cls.__name__ for cls in classes] == ["OrderSchema"]

    def test_imports_a_file_that_needs_a_later_one(self, tmp_path: Path) -> None:
        (tmp_path / "a_orders.py").write_text("from b_base import VALUE\n" + _ORDER_SCHEMA)
        (tmp_path / "b_base.py").write_text("VALUE = 1\n")

        classes = load_marked_classes(tmp_path)

        assert [cls.__name__ for cls in classes] == ["OrderSchema"]

    def test_raises_listing_every_file_that_cannot_be_imported(self, tmp_path: Path) -> None:
        (tmp_path / "exits.py").write_text("raise SystemExit(2)\n")
        (tmp_path / "missing_dependency.py").write_text("import not_installed\n")
        (tmp_path / "valid.py").write_text("VALUE = 1\n")

        with pytest.raises(SchemaImportError) as error:
            load_marked_classes(tmp_path)

        assert str(error.value) == (
            "Could not import 2 file(s); fix them or add them to `exclude`:"
            "\n  exits.py: SystemExit: 2"
            "\n  missing_dependency.py: ModuleNotFoundError: No module named 'not_installed'"
        )


class TestModules:
    def test_names_a_file_by_its_package_so_relative_imports_work(self, tmp_path: Path) -> None:
        package = tmp_path / "src" / "shop"
        (package / "events").mkdir(parents=True)
        (package / "__init__.py").touch()
        (package / "base.py").write_text("VALUE = 1\n")
        (package / "events" / "__init__.py").touch()
        (package / "events" / "orders.py").write_text("from ..base import VALUE\n" + _ORDER_SCHEMA)

        classes = load_marked_classes(tmp_path)

        assert [cls.__module__ for cls in classes] == ["shop.events.orders"]

    @patch.object(sys, "path", [*sys.path])
    def test_runs_a_file_once_when_another_file_imported_it(self, tmp_path: Path) -> None:
        sys.path.insert(0, str(tmp_path))
        (tmp_path / "a_app.py").write_text("import z_extensions\n")
        (tmp_path / "z_extensions.py").write_text(
            "import pathlib\n"
            "with pathlib.Path(__file__).with_suffix('.log').open('a') as log:\n"
            "    log.write('run ')\n"
        )

        load_marked_classes(tmp_path)

        assert (tmp_path / "z_extensions.log").read_text() == "run "

    def test_a_scanned_module_is_reachable_from_its_package(self, tmp_path: Path) -> None:
        (tmp_path / "catalog").mkdir()
        (tmp_path / "catalog" / "__init__.py").touch()
        (tmp_path / "catalog" / "items.py").write_text("VALUE = 1\n")
        (tmp_path / "uses_catalog.py").write_text(
            "import catalog.items\nVALUE = catalog.items.VALUE\n"
        )

        load_marked_classes(tmp_path)

        assert sys.modules["uses_catalog"].VALUE == 1

    def test_names_a_file_outside_a_package_by_its_path(self, tmp_path: Path) -> None:
        (tmp_path / "consumers").mkdir()
        (tmp_path / "consumers" / "orders.py").write_text(_ORDER_SCHEMA)

        classes = load_marked_classes(tmp_path)

        assert [cls.__module__ for cls in classes] == ["consumers.orders"]

    @pytest.mark.parametrize("module", [json, time])
    def test_does_not_replace_a_standard_library_module(
        self, tmp_path: Path, module: ModuleType
    ) -> None:
        (tmp_path / f"{module.__name__}.py").write_text(_ORDER_SCHEMA)

        classes = load_marked_classes(tmp_path)

        assert [cls.__name__ for cls in classes] == ["OrderSchema"]
        assert sys.modules[module.__name__] is module


class TestExclude:
    @pytest.mark.parametrize("exclude", [[r"(^|/)\.venv/$"], DEFAULT_EXCLUDE_PATTERNS])
    def test_skips_a_matching_directory(self, tmp_path: Path, exclude: list[str]) -> None:
        (tmp_path / ".venv").mkdir()
        (tmp_path / ".venv" / "broken.py").write_text("raise RuntimeError\n")

        assert load_marked_classes(tmp_path, exclude) == []

    def test_skips_a_matching_file_but_not_its_directory(self, tmp_path: Path) -> None:
        (tmp_path / "consumers").mkdir()
        (tmp_path / "consumers" / "app.py").write_text("raise RuntimeError\n")
        (tmp_path / "consumers" / "schema.py").write_text(_ORDER_SCHEMA)

        classes = load_marked_classes(tmp_path, exclude=[r"(^|/)app\.py$"])

        assert [cls.__name__ for cls in classes] == ["OrderSchema"]
