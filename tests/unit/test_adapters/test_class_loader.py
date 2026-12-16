from __future__ import annotations

import json
import re
import sys
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

from contract_sentinel.adapters.class_loader import load_marked_classes
from contract_sentinel.domain.errors import SchemaImportError


@pytest.fixture(autouse=True)
def restore_sys_modules() -> Iterator[None]:
    """Drop the modules a test imported, so same-named files in later tests start clean."""
    before = dict(sys.modules)
    yield
    sys.modules.clear()
    sys.modules.update(before)


class TestLoadMarkedClasses:
    def test_does_not_replace_a_standard_library_module_of_the_same_name(
        self, tmp_path: Path
    ) -> None:
        (tmp_path / "json.py").write_text(
            "from contract_sentinel.domain.participant import Role, contract\n"
            "\n"
            "@contract(topic='orders', role=Role.PRODUCER)\n"
            "class OrderSchema:\n"
            "    pass\n"
        )

        result = load_marked_classes(tmp_path)

        assert [cls.__name__ for cls in result] == ["OrderSchema"]
        assert sys.modules["json"] is json

    def test_reports_a_file_that_exits_on_import(self, tmp_path: Path) -> None:
        (tmp_path / "setup.py").write_text("raise SystemExit(2)\n")

        with pytest.raises(SchemaImportError, match=re.escape("setup.py: SystemExit: 2")):
            load_marked_classes(tmp_path)

    def test_returns_class_decorated_with_contract(self, tmp_path: Path) -> None:
        (tmp_path / "schemas.py").write_text(
            "from contract_sentinel.domain.participant import Role, contract\n"
            "\n"
            "@contract(topic='orders', role=Role.PRODUCER)\n"
            "class OrderSchema:\n"
            "    pass\n"
        )

        result = load_marked_classes(tmp_path)

        assert len(result) == 1
        assert result[0].__name__ == "OrderSchema"

    def test_excludes_unmarked_classes(self, tmp_path: Path) -> None:
        (tmp_path / "schemas.py").write_text(
            "from contract_sentinel.domain.participant import Role, contract\n"
            "\n"
            "@contract(topic='orders', role=Role.PRODUCER)\n"
            "class MarkedSchema:\n"
            "    pass\n"
            "\n"
            "class UnmarkedSchema:\n"
            "    pass\n"
        )

        result = load_marked_classes(tmp_path)

        assert len(result) == 1
        assert result[0].__name__ == "MarkedSchema"

    def test_returns_a_class_once_when_another_module_imports_it(self, tmp_path: Path) -> None:
        (tmp_path / "a_orders.py").write_text(
            "from contract_sentinel.domain.participant import Role, contract\n"
            "\n"
            "@contract(topic='orders', role=Role.PRODUCER)\n"
            "class OrderSchema:\n"
            "    pass\n"
        )
        (tmp_path / "b_api.py").write_text("from a_orders import OrderSchema\n")

        result = load_marked_classes(tmp_path)

        assert [cls.__name__ for cls in result] == ["OrderSchema"]

    def test_runs_a_file_once_when_another_file_imported_it_first(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # Running a module twice redefines its SQLAlchemy tables and resets its extensions.
        monkeypatch.syspath_prepend(str(tmp_path))
        (tmp_path / "a_app.py").write_text("import z_extensions\n")
        (tmp_path / "z_extensions.py").write_text(
            "import pathlib\n"
            "\n"
            "with (pathlib.Path(__file__).parent / 'runs.log').open('a') as log:\n"
            "    log.write('run\\n')\n"
        )

        load_marked_classes(tmp_path)

        assert (tmp_path / "runs.log").read_text() == "run\n"

    def test_a_second_scan_reads_files_changed_since_the_first(self, tmp_path: Path) -> None:
        schema_file = tmp_path / "schemas.py"
        schema = (
            "from contract_sentinel.domain.participant import Role, contract\n"
            "\n"
            "@contract(topic='orders', role=Role.PRODUCER)\n"
            "class {}:\n"
            "    pass\n"
        )
        schema_file.write_text(schema.format("OrderSchema"))
        load_marked_classes(tmp_path)

        schema_file.write_text(schema.format("RenamedSchema"))

        assert [cls.__name__ for cls in load_marked_classes(tmp_path)] == ["RenamedSchema"]

    def test_returns_only_the_classes_decorated_themselves_in_a_hierarchy(
        self, tmp_path: Path
    ) -> None:
        (tmp_path / "schemas.py").write_text(
            "from contract_sentinel.domain.participant import Role, contract\n"
            "\n"
            "class CommonOrder:\n"
            "    pass\n"
            "\n"
            "@contract(topic='orders.created', role=Role.PRODUCER)\n"
            "class SpecificOrder(CommonOrder):\n"
            "    pass\n"
            "\n"
            "class InternalOrder(SpecificOrder):\n"
            "    pass\n"
        )

        result = load_marked_classes(tmp_path)

        assert [cls.__name__ for cls in result] == ["SpecificOrder"]

    def test_ignores_non_py_files(self, tmp_path: Path) -> None:
        (tmp_path / "notes.txt").write_text("not python")
        (tmp_path / "config.json").write_text("{}")

        result = load_marked_classes(tmp_path)

        assert result == []

    def test_returns_empty_list_for_empty_directory(self, tmp_path: Path) -> None:
        result = load_marked_classes(tmp_path)

        assert result == []

    def test_discovers_classes_in_nested_subdirectories(self, tmp_path: Path) -> None:
        subdir = tmp_path / "events"
        subdir.mkdir()
        (subdir / "orders.py").write_text(
            "from contract_sentinel.domain.participant import Role, contract\n"
            "\n"
            "@contract(topic='orders', role=Role.CONSUMER)\n"
            "class OrderConsumerSchema:\n"
            "    pass\n"
        )

        result = load_marked_classes(tmp_path)

        assert len(result) == 1
        assert result[0].__name__ == "OrderConsumerSchema"

    def test_names_a_package_file_by_its_package_so_relative_imports_resolve(
        self, tmp_path: Path
    ) -> None:
        # A src layout: the package starts below the scanned root.
        package = tmp_path / "src" / "shop"
        (package / "events").mkdir(parents=True)
        (package / "__init__.py").write_text("")
        (package / "base.py").write_text("class BaseSchema:\n    pass\n")
        (package / "events" / "__init__.py").write_text("")
        (package / "events" / "orders.py").write_text(
            "from contract_sentinel.domain.participant import Role, contract\n"
            "\n"
            "from ..base import BaseSchema\n"
            "\n"
            "@contract(topic='orders', role=Role.CONSUMER)\n"
            "class OrderSchema(BaseSchema):\n"
            "    pass\n"
        )

        result = load_marked_classes(tmp_path)

        assert [cls.__module__ for cls in result] == ["shop.events.orders"]

    def test_a_scanned_package_module_is_reachable_from_its_package(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.syspath_prepend(str(tmp_path))
        (tmp_path / "pkg").mkdir()
        (tmp_path / "pkg" / "__init__.py").write_text("")
        (tmp_path / "pkg" / "schema.py").write_text("VALUE = 1\n")
        (tmp_path / "uses_pkg.py").write_text("import pkg.schema\n\nVALUE = pkg.schema.VALUE\n")

        load_marked_classes(tmp_path)

        assert sys.modules["uses_pkg"].VALUE == 1

    def test_runs_a_package_init_once_when_another_file_imported_the_package(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.syspath_prepend(str(tmp_path))
        (tmp_path / "pkg").mkdir()
        (tmp_path / "app.py").write_text("import pkg\n")
        (tmp_path / "pkg" / "__init__.py").write_text(
            "import pathlib\n"
            "\n"
            "with (pathlib.Path(__file__).parent / 'runs.log').open('a') as log:\n"
            "    log.write('run\\n')\n"
        )

        load_marked_classes(tmp_path)

        assert (tmp_path / "pkg" / "runs.log").read_text() == "run\n"

    def test_raises_listing_every_file_that_cannot_be_imported(self, tmp_path: Path) -> None:
        (tmp_path / "bad_syntax.py").write_text("this is not: valid ::: python !!!")
        (tmp_path / "missing_dependency.py").write_text("import not_installed_package\n")
        (tmp_path / "good.py").write_text("class Fine:\n    pass\n")

        with pytest.raises(SchemaImportError) as exc_info:
            load_marked_classes(tmp_path)

        lines = str(exc_info.value).splitlines()
        assert lines[0] == "Could not import 2 file(s); fix them or add them to `exclude`:"
        assert lines[1].startswith("  bad_syntax.py: SyntaxError: ")
        assert lines[2] == (
            "  missing_dependency.py: ModuleNotFoundError: No module named 'not_installed_package'"
        )

    def test_cross_file_import_resolves_when_dependency_is_alphabetically_first(
        self, tmp_path: Path
    ) -> None:
        # a_base.py succeeds on the first pass — b_orders.py then resolves immediately
        # on the same pass since a_base is already in sys.modules.
        (tmp_path / "a_base.py").write_text("class BaseSchema:\n    field: str = 'base'\n")
        (tmp_path / "b_orders.py").write_text(
            "from a_base import BaseSchema\n"
            "from contract_sentinel.domain.participant import Role, contract\n"
            "\n"
            "@contract(topic='orders', role=Role.PRODUCER)\n"
            "class OrderSchema(BaseSchema):\n"
            "    pass\n"
        )

        result = load_marked_classes(tmp_path)

        assert len(result) == 1
        assert result[0].__name__ == "OrderSchema"

    def test_marked_class_with_nested_field_type_from_later_module_is_discovered_via_retry(
        self, tmp_path: Path
    ) -> None:
        # b_orders.py sorts before c_address.py — it fails on the first pass since
        # c_address is not yet in sys.modules. The retry loop picks it up on the
        # second pass after c_address.py succeeds.
        (tmp_path / "b_orders.py").write_text(
            "from c_address import AddressField\n"
            "from contract_sentinel.domain.participant import Role, contract\n"
            "\n"
            "@contract(topic='orders', role=Role.PRODUCER)\n"
            "class OrderSchema:\n"
            "    address = AddressField\n"
        )
        (tmp_path / "c_address.py").write_text(
            "class AddressField:\n    street: str\n    city: str\n"
        )

        result = load_marked_classes(tmp_path)

        assert len(result) == 1
        assert result[0].__name__ == "OrderSchema"

    def test_marked_class_with_nested_field_type_from_another_module_is_discovered(
        self, tmp_path: Path
    ) -> None:
        # a_address.py is processed first — AddressField is registered in sys.modules
        # so that the import in b_orders.py succeeds and OrderSchema is not skipped.
        (tmp_path / "a_address.py").write_text(
            "class AddressField:\n    street: str\n    city: str\n"
        )
        (tmp_path / "b_orders.py").write_text(
            "from a_address import AddressField\n"
            "from contract_sentinel.domain.participant import Role, contract\n"
            "\n"
            "@contract(topic='orders', role=Role.PRODUCER)\n"
            "class OrderSchema:\n"
            "    address = AddressField\n"
        )

        result = load_marked_classes(tmp_path)

        assert len(result) == 1
        assert result[0].__name__ == "OrderSchema"

    def test_files_matching_exclude_pattern_are_skipped(self, tmp_path: Path) -> None:
        venv_dir = tmp_path / ".venv" / "lib"
        venv_dir.mkdir(parents=True)
        (venv_dir / "schemas.py").write_text(
            "from contract_sentinel.domain.participant import Role, contract\n"
            "\n"
            "@contract(topic='orders', role=Role.PRODUCER)\n"
            "class VenvSchema:\n"
            "    pass\n"
        )

        result = load_marked_classes(tmp_path, exclude=[r"(^|/)\.venv/"])

        assert result == []

    def test_exclude_skips_only_matching_directories_and_collects_the_rest(
        self, tmp_path: Path
    ) -> None:
        venv_dir = tmp_path / ".venv" / "lib"
        venv_dir.mkdir(parents=True)
        (venv_dir / "excluded.py").write_text(
            "from contract_sentinel.domain.participant import Role, contract\n"
            "\n"
            "@contract(topic='orders', role=Role.PRODUCER)\n"
            "class ExcludedSchema:\n"
            "    pass\n"
        )
        (tmp_path / "included.py").write_text(
            "from contract_sentinel.domain.participant import Role, contract\n"
            "\n"
            "@contract(topic='payments', role=Role.PRODUCER)\n"
            "class IncludedSchema:\n"
            "    pass\n"
        )

        result = load_marked_classes(tmp_path, exclude=[r"(^|/)\.venv/"])

        assert len(result) == 1
        assert result[0].__name__ == "IncludedSchema"

    def test_exclude_skips_matching_files_and_keeps_their_directory(self, tmp_path: Path) -> None:
        consumer_dir = tmp_path / "consumers" / "orders"
        consumer_dir.mkdir(parents=True)
        (consumer_dir / "app.py").write_text("raise RuntimeError('needs an app context')\n")
        (consumer_dir / "schema.py").write_text(
            "from contract_sentinel.domain.participant import Role, contract\n"
            "\n"
            "@contract(topic='orders', role=Role.CONSUMER)\n"
            "class OrderSchema:\n"
            "    pass\n"
        )

        result = load_marked_classes(tmp_path, exclude=[r"(^|/)app\.py$"])

        assert [cls.__name__ for cls in result] == ["OrderSchema"]

    def test_invalid_exclude_pattern_raises_re_error_before_scanning(self, tmp_path: Path) -> None:
        with pytest.raises(re.error):
            load_marked_classes(tmp_path, exclude=["[invalid"])
