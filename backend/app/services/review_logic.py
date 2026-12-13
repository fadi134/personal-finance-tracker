from collections import Counter
from decimal import Decimal

from app.constants.categories import check_category_direction
from app.parsers.base import make_payee_key, same_payee
from app.services.categorization_service import REVIEW_BELOW

TOP_UNREVIEWED = 10
SORTS = ('count', 'amount')
MIN_BATCH = 3          # payments to this many different people, same day, same amount
MAX_BATCHES = 20


def group_for_review(transactions, sort: str = 'count') -> dict:
    """Groups unconfirmed transactions by payee and direction.

    Spellings of one payee that different banks cut differently ('ANNS RES', 'ANNS REST')
    are shown as ONE group. Answer it with POST /transactions/review-groups/apply (all its
    transaction_ids), or answer a single row with PUT, which fixes only that exact spelling.
    sort='count' (default): most rows first, so each answer clears as many rows as possible.
    sort='amount': most money first, so the answers that matter most for your totals come first.
    Rows without a payee cannot be grouped and are only counted.
    """
    if sort not in SORTS:
        raise ValueError(f"sort must be one of: {', '.join(SORTS)}")

    buckets = {}                                   # (key, direction) -> transactions
    ungrouped = 0

    for t in transactions:
        key = make_payee_key(t.payee)
        if not key:
            ungrouped += 1
            continue
        buckets.setdefault((key, t.transaction_type), []).append(t)

    # The biggest spelling leads. Another spelling joins a group only if it matches the LEAD,
    # not just any member, so 'a' ~ 'b' ~ 'c' cannot chain unrelated names together.
    clusters = []
    for (key, direction), items in sorted(buckets.items(), key=lambda kv: (-len(kv[1]), kv[0][0])):
        for cluster in clusters:
            if cluster["direction"] == direction and same_payee(cluster["key"], key):
                cluster["buckets"].append(items)
                break
        else:
            clusters.append({"key": key, "direction": direction, "buckets": [items]})

    result = []
    for cluster in clusters:
        items = sorted((t for bucket in cluster["buckets"] for t in bucket), key=lambda t: (t.date, t.id))
        total = sum((Decimal(str(t.amount)) for t in items), Decimal("0"))
        categories = Counter(t.category for t in items)

        # one display name per spelling (its most common form), biggest spelling first
        payees = [Counter(t.payee for t in bucket).most_common(1)[0][0] for bucket in cluster["buckets"]]

        result.append(
            {
                "payee": payees[0],
                "payees": payees,
                "direction": cluster["direction"],
                "count": len(items),
                "total_amount": float(total),
                "suggested_category": categories.most_common(1)[0][0],
                "reason": getattr(items[-1], "category_reason", None),
                "example_transaction_id": items[-1].id,          # the newest one
                "transaction_ids": [t.id for t in items],
                "first_date": items[0].date,
                "last_date": items[-1].date,
            }
        )

    if sort == "amount":
        result.sort(key=lambda g: (-g["total_amount"], -g["count"], g["payee"].lower()))
    else:
        result.sort(key=lambda g: (-g["count"], -g["total_amount"], g["payee"].lower()))

    return {
        "groups": result,
        "ungrouped": ungrouped,
        "total_needing_review": sum(g["count"] for g in result) + ungrouped,
    }


def _count_payees(keys) -> int:
    """Distinct payees, treating bank spellings of one payee as one."""
    leads = []
    for key in sorted(set(keys)):
        if not any(same_payee(lead, key) for lead in leads):
            leads.append(key)
    return len(leads)


def find_batches(transactions, min_size: int = MIN_BATCH) -> list:
    """Payments of the same amount, on the same day, in the same direction, to several
    DIFFERENT payees (six 50-rupee payments to six people one evening). One answer for the
    whole batch can be sent with POST /transactions/review-groups/apply. Only a suggestion:
    three 20-rupee teas at three shops would also show up, and you can ignore those."""
    buckets = {}
    for t in transactions:
        key = make_payee_key(t.payee)
        if not key:
            continue
        buckets.setdefault((t.date, Decimal(str(t.amount)), t.transaction_type), []).append((key, t))

    batches = []
    for (day, amount, direction), items in buckets.items():
        if _count_payees(key for key, _ in items) < min_size:
            continue

        by_key = {}
        for key, t in items:
            by_key.setdefault(key, []).append(t)
        payees = [
            Counter(t.payee for t in ts).most_common(1)[0][0]
            for _, ts in sorted(by_key.items(), key=lambda kv: (-len(kv[1]), kv[0]))
        ]
        rows = sorted((t for _, t in items), key=lambda t: t.id)
        batches.append(
            {
                "date": day,
                "amount": float(amount),
                "direction": direction,
                "count": len(rows),
                "total_amount": float(amount * len(rows)),
                "payees": payees,
                "suggested_category": Counter(t.category for t in rows).most_common(1)[0][0],
                "transaction_ids": [t.id for t in rows],
            }
        )

    batches.sort(key=lambda b: (-b["count"], -b["amount"], b["date"]))
    return batches[:MAX_BATCHES]


def build_review_view(transactions, sort: str = "count") -> dict:
    rows = list(transactions)
    view = group_for_review(rows, sort)
    view["batches"] = find_batches(rows)
    return view


def check_group(found, requested_ids, category):
    """Checks an 'answer this whole group' request. Returns (transactions to update, how many
    were skipped because you already confirmed them). Raises LookupError / ValueError."""
    missing = sorted(set(requested_ids) - {t.id for t in found})
    if missing:
        raise LookupError(f"Transactions not found: {', '.join(map(str, missing))}")

    directions = {t.transaction_type for t in found}
    if len(directions) != 1:
        raise ValueError("A group is either all income or all expense; send them separately.")
    check_category_direction(category, directions.pop())

    to_update = [t for t in found if t.category_source != "user"]
    return to_update, len(found) - len(to_update)


MIN_RELIABLE = 30      # fewer checked rows than this and the percentage means little


def _band(confidence) -> str:
    value = Decimal(str(confidence))
    if value < Decimal(str(REVIEW_BELOW)):
        return "below_0.7"
    if value < Decimal("0.9"):
        return "0.7_to_0.9"
    return "0.9_and_up"


def _rate(items) -> dict:
    n = len(items)
    correct = sum(1 for t in items if t.predicted_category == t.category)
    return {
        "checked": n,
        "correct": correct,
        "accuracy": round(correct / n, 3) if n else None,
        "enough_data": n >= MIN_RELIABLE,
    }


def measure_accuracy(transactions) -> dict:
    """How often the system's first guess matched what the user finally chose.

    Only rows the user confirmed or edited count (category_source == "user") and that have a
    stored prediction. Rows nobody looked at are not measured, and people mostly look at the
    uncertain ones, so this is accuracy on the rows that were checked, not on everything."""
    checked = [
        t for t in transactions
        if t.category_source == "user" and getattr(t, "predicted_category", None)
    ]

    by_source, by_band = {}, {}
    for t in checked:
        by_source.setdefault(t.predicted_source or "unknown", []).append(t)
        confidence = getattr(t, "predicted_confidence", None)
        if confidence is not None:
            by_band.setdefault(_band(confidence), []).append(t)

    return {
        **_rate(checked),
        "by_predicted_source": {k: _rate(v) for k, v in sorted(by_source.items())},
        "by_predicted_confidence": {k: _rate(v) for k, v in sorted(by_band.items())},
        "note": (
            "Counts only transactions you confirmed or changed. Rows you never looked at are "
            "not measured, so high-confidence guesses are under-sampled unless you spot-check some."
        ),
    }


def summarize_categorization(transactions) -> dict:
    """How the transactions got their category. This measures COVERAGE (how much needed
    the user), not accuracy: a confident wrong guess still counts as automatic."""
    rows = list(transactions)
    total = len(rows)

    def share(n):
        return round(n / total, 3) if total else 0.0

    by_source = Counter((t.category_source or "none") for t in rows)
    by_import = Counter((t.source or "unknown") for t in rows)

    needs_review = [
        t for t in rows
        if t.category_source != "user"
        and (t.confidence is None or Decimal(str(t.confidence)) < Decimal(str(REVIEW_BELOW)))
    ]

    automatic = by_source.get("memory", 0) + by_source.get("dictionary", 0) + by_source.get("rule", 0)
    confident_automatic = sum(
        1 for t in rows
        if t.category_source in ("memory", "dictionary", "rule")
        and t.confidence is not None
        and Decimal(str(t.confidence)) >= Decimal(str(REVIEW_BELOW))
    )

    return {
        "total": total,
        "by_category_source": {
            source: {"count": count, "share": share(count)}
            for source, count in sorted(by_source.items(), key=lambda kv: -kv[1])
        },
        "by_import_source": dict(by_import),
        "confirmed_by_user": by_source.get("user", 0),
        "automatic_confident": {"count": confident_automatic, "share": share(confident_automatic)},
        "automatic_any": {"count": automatic, "share": share(automatic)},
        "needs_review": {"count": len(needs_review), "share": share(len(needs_review))},
        "top_unreviewed_payees": [
            {"payee": g["payee"], "direction": g["direction"], "count": g["count"],
             "total_amount": g["total_amount"]}
            for g in group_for_review(needs_review)["groups"][:TOP_UNREVIEWED]
        ],
        "accuracy": measure_accuracy(rows),
        "note": "The counts above are coverage (how much needed you). See 'accuracy' for how often guesses were right.",
    }
