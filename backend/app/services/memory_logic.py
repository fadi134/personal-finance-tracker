from decimal import Decimal

from app.parsers.base import make_payee_key

CONFIRMED = Decimal("1.000")


def set_system_answer(t, category: str, source: str, confidence, reason: str) -> None:
    """Gives a row the SYSTEM's answer (memory, rule, dictionary, hint or default) and records
    it as the row's current prediction. If you later confirm or change the row, the accuracy
    report then measures exactly what the system said when you looked at it, not an older
    guess from import day."""
    confidence = Decimal(str(round(float(confidence), 3)))
    t.category = category
    t.category_source = source
    t.confidence = confidence
    t.category_reason = reason
    t.predicted_category = category
    t.predicted_source = source
    t.predicted_confidence = confidence


def propagation_targets(candidates, key: str, category: str):
    """Read-only selection shared by the preview and the actual propagation."""
    targets = []
    for other in candidates:
        if make_payee_key(other.payee) != key or other.category_source == "user":
            continue
        already_confirmed = (
            other.category == category
            and other.category_source == "memory"
            and other.confidence is not None
            and Decimal(str(other.confidence)) == CONFIRMED
        )
        if not already_confirmed:
            targets.append(other)
    return targets


def propagate_category(candidates, key: str, category: str) -> int:
    """Apply the category to precisely the rows selected by the preview rule."""
    targets = propagation_targets(candidates, key, category)
    for other in targets:
        set_system_answer(other, category, "memory", CONFIRMED,
                          f"memory: you categorized this payee as {category}")
    return len(targets)
