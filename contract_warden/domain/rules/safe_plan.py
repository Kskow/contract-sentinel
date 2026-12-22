from contract_warden.domain.rules.violation import RuleName

SEND_BOTH_FIELDS = (
    "send the new field next to the old one, and remove the old one when no consumer reads it."
)
ACCEPT_BOTH_TIMEZONES = (
    "make the consumer accept naive and timezone-aware datetimes, deploy it,"
    " then change what the producer sends."
)
CONSUMER_FIRST = "change what the consumer accepts, deploy it, then merge this change."
PRODUCER_FIRST = "change what the producer sends, deploy it, then merge this change."


def get_safe_plan(rule: RuleName, *, producer_changed: bool) -> str:
    """Tell how to roll out a change that breaks *rule* without rejected messages or lost data."""
    if rule in [RuleName.TYPE_MISMATCH, RuleName.FORMAT_MISMATCH]:
        return SEND_BOTH_FIELDS
    if rule is RuleName.TIMEZONE_MISMATCH:
        return ACCEPT_BOTH_TIMEZONES
    if not producer_changed:
        return PRODUCER_FIRST
    if rule is RuleName.MISSING_FIELD:
        return SEND_BOTH_FIELDS
    return CONSUMER_FIRST
