import importlib.util
import inspect
import re
import sys
from collections.abc import Sequence
from pathlib import Path
from types import ModuleType

from contract_warden.domain.errors import SchemaImportError
from contract_warden.domain.participant import get_contract_meta


def load_marked_classes(root: Path, exclude: Sequence[str] = ()) -> list[type]:
    """Import every Python file under *root* and return the classes marked with ``@contract``.

    Files matching an *exclude* regex are skipped. Any other file that cannot be imported raises
    ``SchemaImportError``: after a partial scan, publishing would remove live contracts.
    """
    modules: list[ModuleType] = []
    pending = _find_python_files(root, exclude)
    # A file may need one that is found later, so failed files are retried while any succeed.
    while pending:
        errors: dict[Path, BaseException] = {}
        for file in pending:
            try:
                modules.append(_import_file(file, root))
            except (Exception, SystemExit) as error:  # a script may exit on import
                errors[file] = error
        if len(errors) == len(pending):
            message = f"Could not import {len(errors)} file(s); fix them or add them to `exclude`:"
            for file, error in errors.items():
                message += f"\n  {file.relative_to(root)}: {type(error).__name__}: {error}"
            raise SchemaImportError(message)
        pending = list(errors)

    marked_classes = []
    for module in modules:
        for _, cls in inspect.getmembers(module, inspect.isclass):
            if cls.__module__ == module.__name__ and get_contract_meta(cls) is not None:
                marked_classes.append(cls)
    return marked_classes


def _find_python_files(root: Path, exclude: Sequence[str]) -> list[Path]:
    """Exclude patterns see paths relative to *root*, with "/" at the end of directories."""
    python_files = []
    for directory, subdirectory_names, file_names in root.walk():
        relative_directory = directory.relative_to(root)
        for name in list(subdirectory_names):
            if _is_excluded(f"{(relative_directory / name).as_posix()}/", exclude):
                subdirectory_names.remove(name)  # so that walk() skips it
        for name in file_names:
            relative_path = (relative_directory / name).as_posix()
            if name.endswith(".py") and not _is_excluded(relative_path, exclude):
                python_files.append(directory / name)
    return sorted(python_files)


def _is_excluded(relative_path: str, exclude: Sequence[str]) -> bool:
    return any(re.search(pattern, relative_path) for pattern in exclude)


def _import_file(file: Path, root: Path) -> ModuleType:
    """Import *file* under the name Python gives it, unless another file already did."""
    module_name = _module_name(file, root)
    existing = sys.modules.get(module_name)
    if existing is not None:
        existing_file = getattr(existing, "__file__", None)
        if existing_file and Path(existing_file).resolve() == file.resolve():
            return existing
        # The name is taken, e.g. by the standard library when a project has a json.py.
        module_name = f"_contract_warden_scan.{module_name}"

    spec = importlib.util.spec_from_file_location(module_name, file)
    assert spec is not None and spec.loader is not None  # always set for a .py file
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        del sys.modules[module_name]
        raise

    # As Python does, so that `import package.module` can reach `package.module`.
    package_name, _, child_name = module_name.rpartition(".")
    if package_name in sys.modules:
        setattr(sys.modules[package_name], child_name, module)
    return module


def _module_name(file: Path, root: Path) -> str:
    """Name a file by its package, else by its path under *root*.

    ``src/shop/events/orders.py`` in the package ``shop`` is ``shop.events.orders``.
    """
    package_parent = file.parent
    while (package_parent / "__init__.py").is_file():
        package_parent = package_parent.parent
    is_in_package = package_parent != file.parent
    relative_path = file.relative_to(package_parent if is_in_package else root)
    return ".".join(relative_path.with_suffix("").parts).removesuffix(".__init__")
