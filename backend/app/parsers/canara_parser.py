import re
from datetime import datetime

from app.parsers.base import (
    END_OF_TABLE, MAX_DESCRIPTION_LENGTH, ParsedRow, ParseResult,
    build_details, normalize_slashes, to_decimal,
)

BANK = "Canara"

# Date | Particulars | Deposits or Withdrawals (one amount, no marker) | Balance
ROW = re.compile(r"^(\d{2}-\d{2}-\d{4})\s*(.*?)\s*([\d,]+\.\d{2})\s+([\d,]+\.\d{2})$")
STARTS_WITH_DATE = re.compile(r"^\d{2}-\d{2}-\d{4}")

HEADER = re.compile(r"^date\s+particulars", re.I)
PAGE_FOOTER = re.compile(r"^page\s*\d+", re.I)
OPENING = re.compile(r"^opening\s+balance\s+([\d,]+\.\d{2})", re.I)
CHQ = re.compile(r"^chq\s*:", re.I)

# Leftovers of the bank's hash/date/time, printed around the row line:
# '21:30:51', '26 13:59:23', '09/2026 10:48:24', 'A12B/17/09/2026', '9/2026'
FRAGMENT = re.compile(
    r"^(?:\S*\s*\d{2}:\d{2}:\d{2}"
    r"|\S*/\d{1,2}/\d{4}"
    r"|\d{1,2}/\d{4})$"
)

UPI_DIRECTION = re.compile(r"UPI/(DR|CR)/", re.I)


def _table_entries(text):
    """Lines inside the transaction table, each tagged with its kind."""
    lines = [raw.strip() for raw in text.splitlines()]

    # Details above the table header and the disclaimer below the last row are ignored.
    # No header at all (e.g. a cropped page): parse everything.
    in_table = not any(HEADER.match(line) for line in lines)
    entries = []

    for line in lines:
        if not line:
            continue
        if HEADER.match(line):
            in_table = True
            continue
        if END_OF_TABLE.match(line):
            in_table = False
            continue
        if not in_table or PAGE_FOOTER.match(line):
            continue

        opening = OPENING.match(line)
        if opening:
            entries.append(("opening", line, opening))
        elif ROW.match(line):
            entries.append(("row", line, ROW.match(line)))
        elif CHQ.match(line):
            entries.append(("chq", line, None))
        elif STARTS_WITH_DATE.match(line):
            entries.append(("bad", line, None))
        else:
            entries.append(("text", line, None))

    return entries


def parse_canara_statement(text: str) -> ParseResult:
    result = ParseResult()
    entries = _table_entries(text)

    items = []
    opening_balance = None
    pending = []
    i = 0

    while i < len(entries):
        kind, line, match = entries[i]

        if kind == "opening":
            opening_balance = to_decimal(match.group(1))
            pending = []
            i += 1
        elif kind == "bad":
            result.warnings.append(f"Could not read this line: {line[:80]}")
            pending = []
            i += 1
        elif kind in ("text", "chq"):
            if kind == "text":
                pending.append(line)
            i += 1
        else:  # row
            # A description can continue BELOW the row line (it is printed centred on it).
            # Everything up to the row's "Chq:" line belongs to this row, if that line
            # comes before the next row line.
            end = i + 1
            while end < len(entries) and entries[end][0] not in ("row", "chq"):
                end += 1

            if end < len(entries) and entries[end][0] == "chq":
                tail = [e[1] for e in entries[i + 1:end] if e[0] == "text"]
                next_i = end + 1
            else:
                tail = []
                next_i = i + 1
                while next_i < len(entries) and entries[next_i][0] == "text" and FRAGMENT.match(entries[next_i][1]):
                    next_i += 1

            tail = [t for t in tail if not FRAGMENT.match(t)]
            middle = [match.group(2)] if match.group(2) else []

            items.append(
                {
                    "date": match.group(1),
                    "raw": normalize_slashes(" ".join(pending + middle + tail)),
                    "amount": match.group(3),
                    "balance": match.group(4),
                }
            )
            pending = []
            i = next_i

    previous_balance = opening_balance

    for item in items:
        amount = to_decimal(item["amount"])
        balance = to_decimal(item["balance"])
        warnings = []

        keyword = None
        found = UPI_DIRECTION.search(item["raw"])
        if found:
            keyword = "Income" if found.group(1).upper() == "CR" else "Expense"

        by_balance = None
        if previous_balance is not None:
            delta = balance - previous_balance
            if delta == amount:
                by_balance = "Income"
            elif delta == -amount:
                by_balance = "Expense"

        if by_balance:
            transaction_type = by_balance
            if keyword and keyword != by_balance:
                warnings.append(f"Text says {keyword}, balance says {by_balance}; used balance.")
        else:
            if previous_balance is not None:
                warnings.append(
                    "Balance does not follow the previous row. A row may be missing or out of order."
                )
            transaction_type = keyword or "Expense"
            if keyword is None:
                warnings.append("Could not tell deposit from withdrawal; assumed Expense.")

        try:
            row_date = datetime.strptime(item["date"], "%d-%m-%Y").date()
        except ValueError:
            result.warnings.append(f"Invalid date: {item['date']}")
            previous_balance = balance
            continue

        if len(item["raw"]) > MAX_DESCRIPTION_LENGTH:
            warnings.append(
                "Description is unusually long; text from outside the table may be mixed in."
            )

        description, payee, payee_key, ref = build_details(item["raw"])

        result.rows.append(
            ParsedRow(
                date=row_date,
                amount=amount,
                transaction_type=transaction_type,
                balance=balance,
                description=description,
                raw_description=item["raw"],
                payee=payee,
                payee_key=payee_key,
                external_ref=ref,
                bank=BANK,
                warnings=warnings,
            )
        )
        previous_balance = balance

    for row in result.rows:
        for message in row.warnings:
            result.warnings.append(f"{row.date} {row.amount}: {message}")

    return result
