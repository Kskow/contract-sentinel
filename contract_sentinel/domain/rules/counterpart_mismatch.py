from contract_sentinel.domain.rules.rule import RuleName
from contract_sentinel.domain.rules.violation import Severity, Violation
from contract_sentinel.domain.schema import ContractSchema


def check_counterpart_mismatch(
    producers: list[ContractSchema], consumers: list[ContractSchema]
) -> Violation | None:
    """Warns when a topic has producers but no consumers, or the other way round."""
    if producers and not consumers:
        topic = producers[0].topic
        message = f"Topic '{topic}' has {len(producers)} producer(s) but no matching consumer."
    elif consumers and not producers:
        topic = consumers[0].topic
        message = f"Topic '{topic}' has {len(consumers)} consumer(s) but no matching producer."
    else:
        return None

    return Violation(
        rule=RuleName.COUNTERPART_MISMATCH,
        severity=Severity.WARNING,
        field_path="",
        message=message,
    )
