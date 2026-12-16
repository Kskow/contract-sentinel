from __future__ import annotations

import functools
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
    names = _module_names(pending, path)
    preloaded = set(sys.modules)
    successful_modules: list[ModuleType] = []
    errors: dict[Path, BaseException] = {}

    while pending:
        errors = {}
        for py_file in pending:
            try:
                successful_modules.append(_import(py_file, names[py_file], preloaded))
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


def _import(file: Path, name: str, preloaded: set[str]) -> ModuleType:
    """Import *file* as module *name*, the way Python would; any failure propagates.

    A module another file imported during this scan is reused: running it again would redefine
    its classes. One imported before the scan runs again, so a second scan reads edited files.
    A name Python resolves to another file, such as ``json.py`` shadowing the standard library,
    gets a private name instead.
    """
    module = sys.modules.get(name)
    if module is not None and _is_same_file(getattr(module, "__file__", None), file):
        return module if name not in preloaded else _exec_file(file, name)
    if module is None:
        origin = _find_origin(name)
        if origin is None:
            return _exec_file(file, name)
        if _is_same_file(origin, file):
            return importlib.import_module(name)
    return _exec_file(file, f"{_PRIVATE_PACKAGE}.{name}")


def _module_names(files: list[Path], root: Path) -> dict[Path, str]:
    """Return each file's module name, putting the directories packages start in on sys.path.

    A file in a package (a directory with ``__init__.py``) is named through its packages, even
    above *root*. Any other file is named after its path under *root*.
    """

    @functools.cache
    def is_package(directory: Path) -> bool:
        return (directory / "__init__.py").is_file()

    names = {}
    for file in files:
        parts = [] if file.name == "__init__.py" else [file.stem]
        base = file.parent
        while is_package(base):
            parts.insert(0, base.name)
            base = base.parent
        if base == file.parent:
            names[file] = ".".join(file.relative_to(root).with_suffix("").parts)
            continue
        names[file] = ".".join(parts)
        # Appended, so the package imports by its own name without shadowing other modules.
        if str(base) not in sys.path:
            sys.path.append(str(base))
    return names


def _find_origin(name: str) -> str | None:
    """Return the file Python would import *name* from, or None when it finds none."""
    try:
        spec = importlib.util.find_spec(name)
    except ImportError:
        return None
    return spec.origin if spec is not None and spec.has_location else None


def _exec_file(file: Path, name: str) -> ModuleType:
    """Run *file* as module *name*, registered first so files it imports can see it."""
    spec = importlib.util.spec_from_file_location(name, file)
    if spec is None or spec.loader is None:
        raise ImportError(f"No module loader for {file}")

    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        del sys.modules[name]
        raise
    return module


def _is_same_file(path: str | None, file: Path) -> bool:
    # Resolving costs file system calls, so only paths that differ as written are resolved.
    return path is not None and (Path(path) == file or Path(path).resolve() == file.resolve())
