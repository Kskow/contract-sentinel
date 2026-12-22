from contract_warden.domain.rules.violation import RuleName, Severity, Violation
from contract_warden.domain.schema import ContractSchema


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
    return Violation(RuleName.COUNTERPART_MISMATCH, Severity.WARNING, "", message)
