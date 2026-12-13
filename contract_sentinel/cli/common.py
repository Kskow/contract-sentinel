from __future__ import annotations

import functools
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Annotated

import typer

from contract_sentinel.adapters.class_loader import load_marked_classes
from contract_sentinel.domain.errors import SentinelError

if TYPE_CHECKING:
    from collections.abc import Callable

    from contract_sentinel.config import Config

ScanPath = Annotated[Path, typer.Option("--path", help="Directory to scan for @contract classes.")]
Verbose = Annotated[bool, typer.Option("--verbose", help="Also list unchanged / passed contracts.")]


def reports_errors[**P](command: Callable[P, None]) -> Callable[P, None]:
    """Print a SentinelError as one ``Error: …`` line and exit 1, instead of a traceback."""

    @functools.wraps(command)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> None:
        try:
            command(*args, **kwargs)
        except SentinelError as exc:
            typer.echo(f"Error: {exc}", err=True)
            raise typer.Exit(code=1) from exc

    return wrapper


def class_loader(path: Path, config: Config) -> Callable[[], list[type]]:
    """Return a loader for the @contract classes under *path*.

    cwd and *path* go on ``sys.path``, so schema files can import project modules relative to
    either, as they would when the project runs.
    """
    root = path.resolve()
    for entry in (str(root), str(Path.cwd())):
        if entry not in sys.path:
            sys.path.insert(0, entry)
    return functools.partial(load_marked_classes, root, exclude=config.exclude)
