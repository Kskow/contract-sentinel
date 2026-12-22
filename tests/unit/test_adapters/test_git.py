import subprocess
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from contract_warden.adapters.git import read_git_remote


class TestReadGitRemote:
    @pytest.mark.parametrize(
        "url",
        [
            "https://github.com/acme/orders",
            "https://github.com/acme/orders.git\n",
            "https://ci-token:secret@github.com/acme/orders.git",
            "git@github.com:acme/orders.git",
            "ssh://git@github.com/acme/orders.git",
        ],
    )
    @patch.object(subprocess, "run")
    def test_every_address_of_a_repository_gives_the_same_name(
        self, run: MagicMock, url: str
    ) -> None:
        run.return_value.stdout = url

        assert read_git_remote(Path()) == "github.com/acme/orders"

    @patch.object(subprocess, "run")
    def test_returns_none_without_a_remote(self, run: MagicMock) -> None:
        run.return_value.stdout = ""

        assert read_git_remote(Path()) is None

    @patch.object(subprocess, "run", new=MagicMock(side_effect=FileNotFoundError))
    def test_returns_none_when_git_is_not_installed(self) -> None:
        assert read_git_remote(Path()) is None
