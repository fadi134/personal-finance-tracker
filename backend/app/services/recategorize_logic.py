"""Re-runs the categorizer on rows you have NOT confirmed, so a new rule, dictionary entry or
hint also reaches rows that were imported before it existed. Rows you set yourself
(category_source == 'user') are never touched. Pure logic: no database here."""
from app.parsers.base import make_payee_key
from app.services.categorization_service import REVIEW_BELOW
from app.services.memory_logic import set_system_answer

MAX_EXAMPLES = 25


def recategorize(rows, categorizer, apply: bool = False) -> dict:
    checked = changed = became_confident = became_unsure = 0
    examples = []

    for t in sorted(rows, key=lambda r: r.id):
        if t.category_source == "user":
            continue

        key = make_payee_key(t.payee) if t.payee else None
        result = categorizer.categorize(t.description, key, t.transaction_type)
        checked += 1

        before = float(t.confidence) if t.confidence is not None else 0.0
        after = round(result.confidence, 3)

        if result.category != t.category:
            changed += 1
            if len(examples) < MAX_EXAMPLES:
                examples.append({
                    "id": t.id,
                    "description": t.description,
                    "from": t.category,
                    "to": result.category,
                    "reason": result.reason,
                })
        if after >= REVIEW_BELOW > before:
            became_confident += 1
        if before >= REVIEW_BELOW > after:
            became_unsure += 1

        if apply:
            set_system_answer(t, result.category, result.source, result.confidence, result.reason)

    return {
        "applied": apply,
        "checked": checked,
        "changed_category": changed,
        "became_confident": became_confident,      # no longer needs your review
        "became_unsure": became_unsure,            # now needs your review
        "examples": examples,
    }
