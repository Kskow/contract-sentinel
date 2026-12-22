import re
import subprocess
from pathlib import Path


def read_git_remote(directory: Path) -> str | None:
    """Return the Git remote as ``host/owner/name``, or None without Git or a remote."""
    command = ["git", "config", "--get", "remote.origin.url"]
    try:
        result = subprocess.run(command, cwd=directory, capture_output=True, text=True)
    except FileNotFoundError:  # Git is not installed
        return None
    # HTTPS and SSH addresses must give the same result, and CI may put a token before the "@".
    address = re.sub(r"^(\w+://)?(.*@)?", "", result.stdout.strip())
    return address.removesuffix(".git").replace(":", "/") or None
