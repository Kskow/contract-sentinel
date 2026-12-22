import os
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from contract_sentinel.config import DEFAULT_EXCLUDE_PATTERNS, Config
from contract_sentinel.domain.errors import ConfigurationError


class TestLoad:
    def test_uses_defaults_when_nothing_is_configured(self, project: Path) -> None:
        assert Config.load() == Config(root=project)

    def test_reads_pyproject_toml(self, project: Path) -> None:
        (project / "pyproject.toml").write_text(
            "[tool.sentinel]\n"
            'repository = "svc"\n'
            's3_bucket = "bucket"\n'
            's3_prefix = "/contracts/"\n'
            'store = "S3"\n'
            'exclude = ["generated/"]\n'
        )

        assert Config.load() == Config(
            repository="svc",
            s3_bucket="bucket",
            s3_prefix="contracts",
            exclude=[*DEFAULT_EXCLUDE_PATTERNS, "generated/"],
            root=project,
        )

    @patch.dict(os.environ, {"SENTINEL_REPOSITORY": "", "SENTINEL_S3_BUCKET": "env"})
    def test_a_non_empty_env_var_wins(self, project: Path) -> None:
        (project / "pyproject.toml").write_text(
            '[tool.sentinel]\nrepository = "file"\ns3_bucket = "file"\n'
        )

        config = Config.load()

        assert (config.repository, config.s3_bucket) == ("file", "env")

    @patch.object(Path, "cwd")
    def test_searches_parent_directories_for_a_sentinel_table(
        self, current_directory: MagicMock, project: Path
    ) -> None:
        library = project / "packages" / "library"
        library.mkdir(parents=True)
        (library / "pyproject.toml").write_text('[project]\nname = "library"\n')
        (project / "pyproject.toml").write_text('[tool.sentinel]\nrepository = "svc"\n')
        current_directory.return_value = library

        assert Config.load() == Config(repository="svc", root=project)


class TestInvalidSettings:
    @pytest.mark.parametrize(
        ("table", "message"),
        [
            (
                's3_buckt = "bucket"',
                "Unknown key(s) in [tool.sentinel]: s3_buckt."
                " Valid keys: exclude, repository, s3_bucket, s3_prefix, store.",
            ),
            ("repository = 1", "[tool.sentinel] repository must be a string, got int."),
            ('store = "gcs"', "Unrecognised store 'gcs'. Valid options: 's3'."),
            ('exclude = "generated/"', "[tool.sentinel] exclude must be a list of strings."),
            ("exclude = [1]", "[tool.sentinel] exclude must be a list of strings."),
            (
                'exclude = ["(generated"]',
                "[tool.sentinel] exclude pattern '(generated' is not a valid regex:"
                " missing ), unterminated subpattern at position 0.",
            ),
        ],
    )
    def test_rejects_an_invalid_table(self, project: Path, table: str, message: str) -> None:
        (project / "pyproject.toml").write_text(f"[tool.sentinel]\n{table}\n")

        with pytest.raises(ConfigurationError) as error:
            Config.load()

        assert str(error.value) == message

    def test_rejects_invalid_toml(self, project: Path) -> None:
        (project / "pyproject.toml").write_text("[tool.sentinel\n")

        with pytest.raises(ConfigurationError, match=r"pyproject\.toml is not valid TOML"):
            Config.load()

    def test_requires_a_repository(self) -> None:
        with pytest.raises(ConfigurationError, match="set 'repository'"):
            Config().require_repository()

    def test_rejects_a_repository_with_a_slash(self) -> None:
        with pytest.raises(ConfigurationError, match="must not contain '/'"):
            Config(repository="team/svc").require_repository()
