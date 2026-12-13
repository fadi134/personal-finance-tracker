"""Spot-check: a random sample of answers the system gave CONFIDENTLY (memory, rule,
dictionary) so you can confirm or correct them. Confirming and correcting both feed the
accuracy report, which otherwise never sees these rows. Pure logic: no database here."""
import random

from app.parsers.base import make_payee_key
from app.services.categorization_service import REVIEW_BELOW

CONFIDENT_SOURCES = ("memory", "rule", "dictionary")
DEFAULT_SAMPLE = 30
MAX_SAMPLE = 100


def pick_spot_check(rows, n: int = DEFAULT_SAMPLE, seed=None, source=None) -> list:
    """One row per payee and direction (the newest), chosen at random. Checking a payee once
    checks every row it has, because they all got the same answer. source='dictionary' (or
    'memory' / 'rule') samples only that layer."""
    n = max(1, min(int(n), MAX_SAMPLE))
    sources = (source,) if source else CONFIDENT_SOURCES

    groups = {}
    for t in rows:
        confident = t.confidence is not None and float(t.confidence) >= REVIEW_BELOW
        if t.category_source not in sources or not confident:
            continue
        key = make_payee_key(t.payee) if t.payee else ""
        groups.setdefault((key or f"row{t.id}", t.transaction_type), []).append(t)

    keys = sorted(groups)
    random.Random(seed).shuffle(keys)

    picked = []
    for key in keys[:n]:
        items = groups[key]
        newest = max(items, key=lambda t: (t.date, t.id))
        picked.append({
            "id": newest.id,
            "date": newest.date,
            "description": newest.description,
            "payee": newest.payee,
            "amount": float(newest.amount),
            "transaction_type": newest.transaction_type,
            "category": newest.category,
            "category_source": newest.category_source,
            "reason": getattr(newest, "category_reason", None),
            "rows_with_this_payee": len(items),
        })
    return picked


def check_confirm(found, requested_ids):
    """Returns (rows to confirm, skipped). Rows you already set are skipped. Raises LookupError
    if an id does not exist (or is not yours)."""
    missing = sorted(set(requested_ids) - {t.id for t in found})
    if missing:
        raise LookupError(f"Transactions not found: {', '.join(map(str, missing))}")

    to_confirm = [t for t in found if t.category_source != "user" and t.category]
    return to_confirm, len(found) - len(to_confirm)
