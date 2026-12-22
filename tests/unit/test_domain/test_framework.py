import marshmallow
import pytest

from contract_sentinel.domain.errors import UnsupportedFrameworkError
from contract_sentinel.domain.framework import Framework, detect_framework


class TestDetectFramework:
    def test_detects_marshmallow(self) -> None:
        class OrderSchema(marshmallow.Schema):
            pass

        assert detect_framework(OrderSchema) is Framework.MARSHMALLOW

    def test_rejects_a_class_from_a_package_with_a_similar_name(self) -> None:
        class OrderSchema:
            __module__ = "marshmallow_helpers"

        with pytest.raises(UnsupportedFrameworkError) as error:
            detect_framework(OrderSchema)

        assert str(error.value) == (
            "Cannot detect schema framework for 'OrderSchema'. Supported frameworks: marshmallow."
        )
