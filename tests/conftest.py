import os
from collections.abc import Iterator
from pathlib import Path
from unittest.mock import patch

import pytest

# An empty variable counts as not set.
_NO_SETTINGS = {
    "CONTRACT_WARDEN_REPOSITORY": "",
    "CONTRACT_WARDEN_S3_BUCKET": "",
    "CONTRACT_WARDEN_S3_PREFIX": "",
    "CONTRACT_WARDEN_STORE": "",
}


@pytest.fixture()
def project(tmp_path: Path) -> Iterator[Path]:
    """An empty project as the current directory, without settings in the environment."""
    with patch.dict(os.environ, _NO_SETTINGS), patch.object(Path, "cwd", return_value=tmp_path):
        yield tmp_path
