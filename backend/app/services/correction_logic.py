"""The correction log: one record each time YOU set a category, with what the system had
guessed. It is the evidence for how good the guesses are, and later the training data for
a model. Pure functions only, so they can be tested without a database."""
from decimal import Decimal
from typing import Optional

from app.parsers.base import make_payee_key

YOU_SET_THIS = "you set this category"


def build_correction(t, new_category: str, via: str) -> Optional[dict]:
    """The record for 'you set `new_category` on transaction t', or None when it adds nothing
    (you confirmed a row you had already set to the same category).

    Call it BEFORE the row is changed: it reads what the row had until now."""
    if t.category_source == "user" and t.category == new_category:
        return None

    return {
        "transaction_id": t.id,
        "payee_key": make_payee_key(t.payee),
        "description": (t.description or "")[:255],
        "amount": Decimal(str(t.amount)),
        "direction": t.transaction_type,
        "old_category": t.category,
        "old_source": t.category_source,
        "predicted_category": getattr(t, "predicted_category", None),
        "predicted_source": getattr(t, "predicted_source", None),
        "predicted_confidence": getattr(t, "predicted_confidence", None),
        "new_category": new_category,
        "changed": t.category != new_category,      # False: the guess was right and you confirmed it
        "via": via,                                  # 'edit' (one row) or 'group' (review group / batch)
    }


def summarize_corrections(rows) -> dict:
    """Counts for the API: how often you confirmed a guess vs changed it, and which categories
    you move rows OUT of most (the guesses that are most often wrong)."""
    changed = [r for r in rows if r.changed]
    wrong_from = {}
    for r in changed:
        key = (r.old_category or "none", r.new_category)
        wrong_from[key] = wrong_from.get(key, 0) + 1

    top = sorted(wrong_from.items(), key=lambda kv: (-kv[1], kv[0]))[:10]
    return {
        "total": len(rows),
        "confirmed_guess": len(rows) - len(changed),
        "changed_guess": len(changed),
        "most_common_changes": [
            {"from": old, "to": new, "count": count} for (old, new), count in top
        ],
    }
