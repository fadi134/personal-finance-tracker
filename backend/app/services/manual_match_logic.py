"""A transaction you typed in by hand and the same one in a bank statement you upload later
(or the other way round) are ONE payment. This decides when they match and how they merge.
Pure logic: no database here.

A match needs the same amount, the same direction and a date within WINDOW_DAYS (banks
sometimes post a day later than you paid). Each hand-typed row can match at most ONE
statement row, so two real 50-rupee teas stay two rows."""
from collections import defaultdict, deque
from datetime import date as _date
from decimal import Decimal

WINDOW_DAYS = 1


def is_manual(t) -> bool:
    """Typed in by hand: no bank reference and not imported from a file."""
    return (t.source or "manual").strip().lower() == "manual" and not t.external_ref


def _gap(a, b) -> int:
    return abs((a - b).days)


def find_manual_match(row, manual_rows, used_ids=(), window_days: int = WINDOW_DAYS):
    """The hand-typed transaction that this statement row is, or None. The closest date wins;
    rows already matched to an earlier statement row (used_ids) are not offered again."""
    best = None
    for t in manual_rows:
        if t.id in used_ids or t.transaction_type != row.transaction_type:
            continue
        if Decimal(str(t.amount)) != Decimal(str(row.amount)):
            continue
        gap = _gap(t.date, row.date)
        if gap > window_days:
            continue
        rank = (gap, t.id)
        if best is None or rank < best[0]:
            best = (rank, t)
    return best[1] if best else None


class ManualMatchIndex:
    """Consume matches with the same (date gap, id) ordering as the linear scan.

    Index by amount, direction and day, so repeated identical payments also
    require only a constant number of bucket lookups per statement row.
    """
    def __init__(self, manual_rows):
        self.buckets = defaultdict(deque)
        for row in sorted(manual_rows, key=lambda row: row.id):
            key = (row.transaction_type, Decimal(str(row.amount)), row.date.toordinal())
            self.buckets[key].append(row)

    def take(self, row):
        prefix = (row.transaction_type, Decimal(str(row.amount)))
        day = row.date.toordinal()
        best = None
        for offset in range(-WINDOW_DAYS, WINDOW_DAYS + 1):
            bucket = self.buckets.get((*prefix, day + offset))
            if bucket:
                rank = (abs(offset), bucket[0].id)
                if best is None or rank < best[0]:
                    best = rank, bucket
        return best[1].popleft() if best else None


def merge_into_manual(t, row, source: str) -> bool:
    """Gives the hand-typed row the bank's details, so it becomes exactly what an import would
    have created (same description, date, balance, reference): uploading the same statement
    again then recognises it and skips it. Your category and notes are kept, and what you
    typed is saved in notes as 'Entered as: ...'.

    Returns True when the category was only an automatic guess, so the caller should ask the
    categorizer again, now that the payee is known. A category you set yourself is kept."""
    entered_as = (t.description or "").strip()

    t.description = row.description[:255]
    t.raw_description = row.raw_description
    t.payee = row.payee
    t.balance = row.balance
    t.external_ref = row.external_ref
    t.date = row.date
    t.source = source

    if entered_as and entered_as.lower() != (row.description or "").strip().lower():
        line = f"Entered as: {entered_as}"
        t.notes = f"{t.notes}\n{line}" if t.notes else line

    return t.category_source != "user"


def find_possible_duplicate(candidates, day: _date, amount, transaction_type, window_days: int = WINDOW_DAYS):
    """When you type a transaction in, an IMPORTED one with the same amount, direction and
    date (give or take a day) probably already covers it. Returns that transaction or None."""
    best = None
    for t in candidates:
        if is_manual(t) or t.transaction_type != transaction_type:
            continue
        if Decimal(str(t.amount)) != Decimal(str(amount)):
            continue
        gap = _gap(t.date, day)
        if gap > window_days:
            continue
        rank = (gap, t.id)
        if best is None or rank < best[0]:
            best = (rank, t)
    return best[1] if best else None
