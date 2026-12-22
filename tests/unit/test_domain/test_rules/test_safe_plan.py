import pytest

from contract_warden.domain.rules.rule import RuleName
from contract_warden.domain.rules.safe_plan import (
    ACCEPT_BOTH_TIMEZONES,
    CONSUMER_FIRST,
    PRODUCER_FIRST,
    SEND_BOTH_FIELDS,
    get_safe_plan,
)


class TestGetSafePlan:
    @pytest.mark.parametrize("producer_changed", [True, False])
    def test_a_field_read_differently_needs_a_new_field(self, producer_changed: bool) -> None:
        plan = get_safe_plan(RuleName.TYPE_MISMATCH, producer_changed=producer_changed)

        assert plan == SEND_BOTH_FIELDS

    @pytest.mark.parametrize("producer_changed", [True, False])
    def test_the_consumer_accepts_both_timezones_before_the_producer_changes(
        self, producer_changed: bool
    ) -> None:
        plan = get_safe_plan(RuleName.TIMEZONE_MISMATCH, producer_changed=producer_changed)

        assert plan == ACCEPT_BOTH_TIMEZONES

    def test_a_field_removed_from_the_producer_is_sent_until_nobody_reads_it(self) -> None:
        plan = get_safe_plan(RuleName.MISSING_FIELD, producer_changed=True)

        assert plan == SEND_BOTH_FIELDS

    def test_the_consumer_goes_first_when_the_producer_gets_looser(self) -> None:
        plan = get_safe_plan(RuleName.NULLABILITY_MISMATCH, producer_changed=True)

        assert plan == CONSUMER_FIRST

    @pytest.mark.parametrize("rule", [RuleName.MISSING_FIELD, RuleName.NULLABILITY_MISMATCH])
    def test_the_producer_goes_first_when_the_consumer_gets_stricter(self, rule: RuleName) -> None:
        assert get_safe_plan(rule, producer_changed=False) == PRODUCER_FIRST
