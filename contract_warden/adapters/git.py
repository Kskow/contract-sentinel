import re
import subprocess
from pathlib import Path


def read_git_remote(directory: Path) -> str | None:
    """Return the Git remote as ``host/owner/name``, or None without Git or a remote.

    HTTPS and SSH addresses give the same result, and a CI token in the address is left out.
    """
    command = ["git", "config", "--get", "remote.origin.url"]
    try:
        result = subprocess.run(command, cwd=directory, capture_output=True, text=True)
    except FileNotFoundError:
        return None
    address = re.sub(r"^(\w+://)?(.*@)?", "", result.stdout.strip())
    return address.removesuffix(".git").replace(":", "/") or None
