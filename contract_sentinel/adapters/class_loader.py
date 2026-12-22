import importlib.util
import inspect
import re
import sys
from collections.abc import Sequence
from pathlib import Path
from types import ModuleType

from contract_sentinel.domain.errors import SchemaImportError
from contract_sentinel.domain.participant import get_contract_meta


def load_marked_classes(root: Path, exclude: Sequence[str] = ()) -> list[type]:
    """Import every Python file under *root* and return the classes marked with ``@contract``.

    Files matching an *exclude* regex are skipped. Any other file that cannot be imported raises
    ``SchemaImportError``: after a partial scan, publishing would remove live contracts.
    """
    modules: list[ModuleType] = []
    errors: dict[Path, BaseException] = {}
    pending = _find_python_files(root, exclude)

    # A file may import another one that is found later, so failed files are tried again for as
    # long as each pass imports at least one more.
    while pending:
        errors = {}
        for file in pending:
            try:
                modules.append(_import_file(file, root))
            except (Exception, SystemExit) as error:  # a script may exit on import
                errors[file] = error
        if len(errors) == len(pending):
            break
        pending = list(errors)

    if errors:
        message = f"Could not import {len(errors)} file(s); fix them or add them to `exclude`:"
        for file, error in errors.items():
            message += f"\n  {file.relative_to(root)}: {type(error).__name__}: {error}"
        raise SchemaImportError(message)

    marked_classes = []
    for module in modules:
        for _, cls in inspect.getmembers(module, inspect.isclass):
            is_defined_here = cls.__module__ == module.__name__
            if is_defined_here and get_contract_meta(cls) is not None:
                marked_classes.append(cls)
    return marked_classes


def _find_python_files(root: Path, exclude: Sequence[str]) -> list[Path]:
    """Exclude patterns see paths relative to *root*, with "/" at the end of directories."""
    patterns = [re.compile(pattern) for pattern in exclude]
    python_files = []
    for directory, subdirectory_names, file_names in root.walk():
        relative_directory = directory.relative_to(root)
        for name in list(subdirectory_names):
            if _is_excluded(f"{(relative_directory / name).as_posix()}/", patterns):
                subdirectory_names.remove(name)  # so that walk() skips it
        for name in file_names:
            relative_path = (relative_directory / name).as_posix()
            if name.endswith(".py") and not _is_excluded(relative_path, patterns):
                python_files.append(directory / name)
    return sorted(python_files)


def _is_excluded(relative_path: str, patterns: list[re.Pattern[str]]) -> bool:
    return any(pattern.search(relative_path) for pattern in patterns)


def _import_file(file: Path, root: Path) -> ModuleType:
    """Import *file* under the name Python gives it, unless another file already did."""
    module_name = _module_name(file, root)
    existing = sys.modules.get(module_name)
    if existing is not None:
        if _is_loaded_from(existing, file):
            return existing
        # The name is taken, e.g. by the standard library when a project has a json.py.
        module_name = f"_contract_sentinel_scan.{module_name}"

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


def _is_loaded_from(module: ModuleType, file: Path) -> bool:
    module_file = getattr(module, "__file__", None)
    return module_file is not None and Path(module_file).resolve() == file.resolve()
