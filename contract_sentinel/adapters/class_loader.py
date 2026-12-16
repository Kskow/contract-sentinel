from __future__ import annotations

import importlib.util
import inspect
import re
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from contract_sentinel.domain.errors import SchemaImportError
from contract_sentinel.domain.participant import get_contract_meta

if TYPE_CHECKING:
    from types import ModuleType

# Prefix for scanned files whose module name is already taken by another module.
_PRIVATE_PACKAGE = "_contract_sentinel_scan"


def load_marked_classes(path: Path, exclude: list[str] | None = None) -> list[type]:
    """Walk *path* recursively and return all classes decorated with ``@contract``.

    Files are imported using a retry loop: each pass attempts all previously
    failed imports. A file that failed because its dependency had not been
    imported yet will succeed on the next pass once that dependency is in
    ``sys.modules``. The loop terminates when a full pass produces no new
    successes; any file still failing then raises ``SchemaImportError``, because
    a partial scan would let validation pass and publish prune live contracts.

    Non-``.py`` files and files matching any *exclude* pattern are silently
    ignored. Raises ``re.error`` immediately on an invalid pattern before any
    file is scanned.
    """
    pending = _collect_py_files(path, exclude or [])
    preloaded = set(sys.modules)
    successful_modules: list[ModuleType] = []
    errors: dict[Path, BaseException] = {}

    while pending:
        errors = {}
        for py_file in pending:
            try:
                successful_modules.append(_import(py_file, path, preloaded))
            # SystemExit too: a script such as setup.py may exit on import.
            except (Exception, SystemExit) as exc:
                errors[py_file] = exc
        if len(errors) == len(pending):
            break
        pending = list(errors)

    if errors:
        details = "".join(
            f"\n  {file.relative_to(path)}: {type(exc).__name__}: {exc}"
            for file, exc in errors.items()
        )
        raise SchemaImportError(
            f"Could not import {len(errors)} file(s); fix them or add them to `exclude`:{details}"
        )

    marked: list[type] = []
    for module in successful_modules:
        for _, obj in inspect.getmembers(module, inspect.isclass):
            # Skip classes a module only imports, so each class is found once.
            if get_contract_meta(obj) is not None and obj.__module__ == module.__name__:
                marked.append(obj)

    return marked


def _collect_py_files(root: Path, exclude: list[str]) -> list[Path]:
    """Return all ``.py`` files under *root*, sorted, minus excluded directories and files.

    Patterns see paths relative to *root* with "/" on every platform, and a trailing "/" on
    directories.
    """
    exclude_regex = re.compile("|".join(exclude)) if exclude else None

    def is_kept(relative: Path, suffix: str = "") -> bool:
        return exclude_regex is None or not exclude_regex.search(f"{relative.as_posix()}{suffix}")

    result = []
    for dirpath, dirs, files in root.walk(top_down=True):
        base = dirpath.relative_to(root)
        dirs[:] = [d for d in dirs if is_kept(base / d, "/")]
        result.extend(dirpath / f for f in files if f.endswith(".py") and is_kept(base / f))
    return sorted(result)


def _import(file: Path, root: Path, preloaded: set[str]) -> ModuleType:
    """Import *file* under the name Python gives it; any failure propagates to the caller.

    The module is registered in ``sys.modules`` before execution so that
    partially-initialised modules are visible to other files during the same pass.

    A file another file imported during this scan is returned as is: running it again would
    redefine its classes. When the name belongs to a module from another file, such as
    ``json.py`` shadowing the standard library, *file* is imported under a private name instead.
    """
    module_name = _module_name(file, root)
    existing = sys.modules.get(module_name)
    if existing is not None:
        if not _is_module_of(existing, file):
            module_name = f"{_PRIVATE_PACKAGE}.{module_name}"
        elif module_name not in preloaded:
            return existing
    spec = importlib.util.spec_from_file_location(module_name, file)
    if spec is None or spec.loader is None:
        raise ImportError(f"No module loader for {file}")

    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        del sys.modules[module_name]
        raise
    # As the import system does, so ``import pkg.schema`` can reach ``pkg.schema``.
    package, _, child = module_name.rpartition(".")
    if package in sys.modules:
        setattr(sys.modules[package], child, module)
    return module


def _module_name(file: Path, root: Path) -> str:
    """Name *file* through its packages (directories with ``__init__.py``), else by its path
    under *root*: ``src/shop/events/orders.py`` in package ``shop`` is ``shop.events.orders``.
    """
    base = file.parent
    while (base / "__init__.py").is_file():
        base = base.parent
    parts = file.relative_to(root if base == file.parent else base).with_suffix("").parts
    return ".".join(parts[:-1] if parts[-1] == "__init__" else parts)


def _is_module_of(module: ModuleType, file: Path) -> bool:
    module_file = getattr(module, "__file__", None)
    return module_file is not None and Path(module_file).resolve() == file.resolve()
