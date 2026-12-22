import sys
from unittest.mock import patch

import pytest

from contract_sentinel.config import Config
from contract_sentinel.domain.errors import ConfigurationError, MissingDependencyError
from contract_sentinel.domain.framework import Framework
from contract_sentinel.factory import get_parser, get_store


class TestGetParser:
    @patch.dict(sys.modules, {"contract_sentinel.adapters.schema_parsers.marshmallow": None})
    def test_names_the_extra_to_install_without_marshmallow(self) -> None:
        with pytest.raises(MissingDependencyError) as error:
            get_parser(Framework.MARSHMALLOW, "svc")

        assert str(error.value) == (
            "framework 'marshmallow' requires the marshmallow extra.\n"
            "Install it with: pip install contract-sentinel[marshmallow]"
        )


class TestGetStore:
    def test_requires_a_bucket(self) -> None:
        with pytest.raises(ConfigurationError, match="store 's3' requires a bucket"):
            get_store(Config())

    @patch.dict(sys.modules, {"boto3": None})
    def test_names_the_extra_to_install_without_boto3(self) -> None:
        with pytest.raises(MissingDependencyError) as error:
            get_store(Config(s3_bucket="contracts"))

        assert str(error.value) == (
            "store 's3' requires the s3 extra.\nInstall it with: pip install contract-sentinel[s3]"
        )
