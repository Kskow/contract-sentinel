from contract_warden.domain.rules.rule import RuleName
from contract_warden.domain.rules.violation import Severity, Violation
from contract_warden.domain.schema import ContractSchema


def check_counterpart_mismatch(
    producers: list[ContractSchema], consumers: list[ContractSchema]
) -> Violation | None:
    """Warns when a topic or message type has producers but no consumers, or the other way round."""
    if producers and not consumers:
        subject = _describe(producers[0])
        message = f"{subject} has {len(producers)} producer(s) but no matching consumer."
    elif consumers and not producers:
        subject = _describe(consumers[0])
        message = f"{subject} has {len(consumers)} consumer(s) but no matching producer."
    else:
        return None

    return Violation(
        rule=RuleName.COUNTERPART_MISMATCH,
        severity=Severity.WARNING,
        field_path="",
        message=message,
    )


def _describe(schema: ContractSchema) -> str:
    if schema.message_type is None:
        return f"Topic '{schema.topic}'"
    return f"Message type '{schema.message_type}' on topic '{schema.topic}'"
