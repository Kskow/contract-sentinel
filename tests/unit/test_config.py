from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from contract_sentinel.config import DEFAULT_EXCLUDE_PATTERNS, Config, StoreBackend
from contract_sentinel.domain.errors import ConfigurationError

if TYPE_CHECKING:
    from pathlib import Path

_SENTINEL_ENV_VARS = (
    "SENTINEL_REPOSITORY",
    "SENTINEL_S3_BUCKET",
    "SENTINEL_S3_PREFIX",
    "SENTINEL_STORE",
)


@pytest.fixture()
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """An empty project directory as cwd, with no SENTINEL_* variables set."""
    for var in _SENTINEL_ENV_VARS:
        monkeypatch.delenv(var, raising=False)
    monkeypatch.chdir(tmp_path)
    return tmp_path


def _write_pyproject(project: Path, table: str) -> None:
    (project / "pyproject.toml").write_text(f"[tool.sentinel]\n{table}\n")


class TestConfigLoad:
    def test_uses_defaults_when_nothing_is_configured(self, project: Path) -> None:
        assert Config.load() == Config()

    def test_reads_every_setting_from_pyproject_toml(self, project: Path) -> None:
        _write_pyproject(
            project,
            'repository = "svc"\ns3_bucket = "bucket"\ns3_prefix = "path"\nexclude = ["gen/"]',
        )

        assert Config.load() == Config(
            repository="svc",
            s3_bucket="bucket",
            s3_prefix="path",
            exclude=[*DEFAULT_EXCLUDE_PATTERNS, "gen/"],
        )

    def test_reads_every_setting_from_env_vars(
        self, project: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("SENTINEL_REPOSITORY", "svc")
        monkeypatch.setenv("SENTINEL_S3_BUCKET", "bucket")
        monkeypatch.setenv("SENTINEL_S3_PREFIX", "path")

        assert Config.load() == Config(repository="svc", s3_bucket="bucket", s3_prefix="path")

    def test_env_vars_take_precedence_over_pyproject_toml(
        self, project: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _write_pyproject(project, 'repository = "toml"\ns3_bucket = "toml"\ns3_prefix = "toml"')
        monkeypatch.setenv("SENTINEL_REPOSITORY", "env")
        monkeypatch.setenv("SENTINEL_S3_BUCKET", "env")
        monkeypatch.setenv("SENTINEL_S3_PREFIX", "env")

        assert Config.load() == Config(repository="env", s3_bucket="env", s3_prefix="env")

    def test_an_empty_env_var_falls_back_to_pyproject_toml(
        self, project: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _write_pyproject(project, 'repository = "toml"')
        monkeypatch.setenv("SENTINEL_REPOSITORY", "")

        assert Config.load().repository == "toml"

    def test_finds_pyproject_toml_in_a_parent_directory_and_scans_from_there(
        self, project: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _write_pyproject(project, 'repository = "root"')
        subdirectory = project / "src" / "app"
        subdirectory.mkdir(parents=True)
        monkeypatch.chdir(subdirectory)

        config = Config.load()

        assert config.repository == "root"
        assert config.root.resolve() == project.resolve()

    def test_skips_a_nearer_pyproject_toml_without_a_sentinel_table(
        self, project: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _write_pyproject(project, 'repository = "root"')
        package = project / "packages" / "lib"
        package.mkdir(parents=True)
        (package / "pyproject.toml").write_text('[project]\nname = "lib"\n')
        monkeypatch.chdir(package)

        assert Config.load().repository == "root"

    @pytest.mark.parametrize(("s3_prefix", "expected"), [("/a/b/", "a/b"), ("/", "contract_tests")])
    def test_s3_prefix_is_stripped_of_slashes(
        self, project: Path, monkeypatch: pytest.MonkeyPatch, s3_prefix: str, expected: str
    ) -> None:
        monkeypatch.setenv("SENTINEL_S3_PREFIX", s3_prefix)

        assert Config.load().s3_prefix == expected

    def test_exclude_drops_a_user_pattern_that_repeats_a_default(self, project: Path) -> None:
        _write_pyproject(project, 'exclude = ["(^|/)__pycache__/"]')

        assert Config.load().exclude == DEFAULT_EXCLUDE_PATTERNS

    def test_store_is_read_from_pyproject_toml(self, project: Path) -> None:
        _write_pyproject(project, 'store = "s3"')

        assert Config.load().store is StoreBackend.S3

    def test_store_is_case_insensitive(
        self, project: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("SENTINEL_STORE", "S3")

        assert Config.load().store is StoreBackend.S3

    def test_raises_for_an_unrecognised_store(
        self, project: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("SENTINEL_STORE", "gcs")

        with pytest.raises(ConfigurationError) as exc_info:
            Config.load()

        assert str(exc_info.value) == "Unrecognised store 'gcs'. Valid options: 's3'."


class TestConfigLoadRejectsAnInvalidSentinelTable:
    @pytest.mark.parametrize(
        ("table", "message"),
        [
            (
                's3_buckt = "bucket"',
                "Unknown key(s) in [tool.sentinel]: s3_buckt."
                " Valid keys: exclude, repository, s3_bucket, s3_prefix, store.",
            ),
            ("repository = 1", "[tool.sentinel] repository must be a string, got int."),
            ('exclude = "gen/"', "[tool.sentinel] exclude must be a list of strings."),
            (
                'exclude = ["(gen"]',
                "[tool.sentinel] exclude pattern '(gen' is not a valid regex:"
                " missing ), unterminated subpattern at position 0.",
            ),
        ],
    )
    def test_raises_a_configuration_error(self, project: Path, table: str, message: str) -> None:
        _write_pyproject(project, table)

        with pytest.raises(ConfigurationError) as exc_info:
            Config.load()

        assert str(exc_info.value) == message

    def test_raises_a_configuration_error_for_invalid_toml(self, project: Path) -> None:
        (project / "pyproject.toml").write_text("[tool.sentinel\n")

        with pytest.raises(ConfigurationError, match=r"pyproject\.toml is not valid TOML"):
            Config.load()


class TestRequireRepository:
    def test_returns_the_configured_repository(self) -> None:
        assert Config(repository="svc").require_repository() == "svc"

    def test_raises_when_no_repository_is_configured(self) -> None:
        with pytest.raises(ConfigurationError, match="set 'repository' in \\[tool\\.sentinel\\]"):
            Config().require_repository()

    def test_raises_when_the_repository_contains_a_slash(self) -> None:
        with pytest.raises(ConfigurationError, match="must not contain '/'"):
            Config(repository="team/svc").require_repository()
