from __future__ import annotations

from contract_sentinel.domain.rules.rule import RuleName
from contract_sentinel.domain.rules.violation import Severity, Violation
from contract_sentinel.domain.schema import UnknownFieldBehaviour


class UndeclaredFieldRule:
    """Fails when the producer sends a field the consumer has not declared and forbids unknowns.

    Intentionally does **not** extend ``Rule`` — its second argument is not a peer field but
    the consumer container's unknown policy, which is a fundamentally different concept.

    ``FORBID`` → violation (consumer will reject the field).
    ``IGNORE`` / ``ALLOW`` / ``None`` → passes silently.
    """

    def check(self, field_path: str, unknown: UnknownFieldBehaviour | None) -> Violation | None:
        if unknown != UnknownFieldBehaviour.FORBID:
            return None

        return Violation(
            rule=RuleName.UNDECLARED_FIELD,
            severity=Severity.CRITICAL,
            field_path=field_path,
            producer={"exists": True},
            consumer={"exists": False, "unknown": unknown.value},
            message=(
                f"Field '{field_path}' is sent by Producer but is not declared"
                " in Consumer (unknown=forbid)."
            ),
            producer_fix=(
                f"Remove field '{field_path}' from your schema,"
                " or rename it to match a field declared in the consumer."
            ),
            consumer_fix=(
                f"Declare field '{field_path}' in your schema,"
                " or change the unknown field policy from 'forbid' to 'ignore' or 'allow'."
            ),
        )
