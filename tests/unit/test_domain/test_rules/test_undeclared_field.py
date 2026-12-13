from contract_sentinel.domain.report import FixSuggestion
from contract_sentinel.domain.rules.rule import RuleName
from contract_sentinel.domain.rules.undeclared_field import UndeclaredFieldRule
from contract_sentinel.domain.schema import UnknownFieldBehaviour
from tests.unit.helpers import create_violation


class TestUndeclaredFieldRule:
    def test_returns_violation_when_consumer_forbids_unknowns(self) -> None:
        violation = UndeclaredFieldRule().check("extra", UnknownFieldBehaviour.FORBID)

        assert violation is not None
        assert violation.to_dict() == {
            "rule": "UNDECLARED_FIELD",
            "severity": "CRITICAL",
            "field_path": "extra",
            "producer": {"exists": True},
            "consumer": {"exists": False, "unknown": "forbid"},
            "message": (
                "Field 'extra' is sent by Producer but is not declared"
                " in Consumer (unknown=forbid)."
            ),
        }

    def test_returns_empty_when_consumer_ignores_unknowns(self) -> None:
        assert UndeclaredFieldRule().check("extra", UnknownFieldBehaviour.IGNORE) is None

    def test_returns_empty_when_consumer_allows_unknowns(self) -> None:
        assert UndeclaredFieldRule().check("extra", UnknownFieldBehaviour.ALLOW) is None

    def test_returns_empty_when_unknown_is_none(self) -> None:
        assert UndeclaredFieldRule().check("extra", None) is None

    def test_suggest_fix_returns_undeclared_field_instructions(self) -> None:
        violation = create_violation(RuleName.UNDECLARED_FIELD, field_path="extra_field")

        assert UndeclaredFieldRule().suggest_fix(violation) == FixSuggestion(
            producer_suggestion=(
                "Remove field 'extra_field' from your schema,"
                " or rename it to match a field declared in the consumer."
            ),
            consumer_suggestion=(
                "Declare field 'extra_field' in your schema,"
                " or change the unknown field policy from 'forbid' to 'ignore' or 'allow'."
            ),
        )
