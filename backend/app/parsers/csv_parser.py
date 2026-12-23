import csv
import io
import re
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Dict, List, Optional, Tuple

from app.parsers.base import (
    END_OF_TABLE, ParsedRow, ParseResult, build_details, check_balances,
)
from app.constants.categories import check_category_direction
from app.schemas.transaction import canonical_category
from app.utils.money_validation import validate_statement_money

BANK = "CSV"
MAX_ROWS = 5000
HEADER_SEARCH_ROWS = 30

# Column names seen in app templates and bank exports, best match first
COLUMN_NAMES = {
    "date": ["date", "txn date", "transaction date", "tran date", "posting date", "post date", "value date"],
    "description": ["description", "narration", "particulars", "transaction details", "details",
                    "transaction remarks", "remarks"],
    "amount": ["amount", "transaction amount"],
    "debit": ["debit", "withdrawal", "withdrawals", "withdrawal amt", "withdrawal amount", "debit amount", "dr"],
    "credit": ["credit", "deposit", "deposits", "deposit amt", "deposit amount", "credit amount", "cr"],
    "type": ["transaction type", "type", "dr/cr", "cr/dr"],
    "balance": ["balance", "closing balance", "running balance"],
    "category": ["category"],
    "notes": ["notes", "note"],
}

DATE_FORMATS = [
    "%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%d/%m/%y", "%d-%m-%y",
    "%d-%b-%Y", "%d %b %Y", "%d-%b-%y", "%d %b %y",
]

INCOME_WORDS = {"income", "credit", "cr", "deposit", "in"}
EXPENSE_WORDS = {"expense", "debit", "dr", "withdrawal", "out"}


def _norm(header: str) -> str:
    return " ".join((header or "").replace("_", " ").lower().split())


def _decode(data: bytes) -> str:
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1")


def _read_rows(text: str) -> List[List[str]]:
    sample = text[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    return list(csv.reader(io.StringIO(text, newline=""), dialect))


def _map_columns(cells: List[str]) -> Dict[str, int]:
    headers = [_norm(c) for c in cells]
    found = {}
    for field, names in COLUMN_NAMES.items():
        for name in names:
            if name in headers:
                found[field] = headers.index(name)
                break
    return found


def _find_header(rows) -> Tuple[Optional[int], Dict[str, int]]:
    # bank exports start with account details: look for the real header row
    for index, cells in enumerate(rows[:HEADER_SEARCH_ROWS]):
        columns = _map_columns(cells)
        has_money = "amount" in columns or "debit" in columns or "credit" in columns
        if "date" in columns and "description" in columns and has_money:
            return index, columns
    return None, {}


def parse_date(value: str):
    text = (value or "").strip()
    text = re.sub(r"[ T]\d{1,2}:\d{2}(:\d{2})?.*$", "", text)     # drop a time of day
    for pattern in DATE_FORMATS:
        try:
            return datetime.strptime(text, pattern).date()
        except ValueError:
            continue
    return None


def parse_amount(value: str) -> Tuple[Optional[Decimal], Optional[str]]:
    """Returns (signed amount or None, 'Income'/'Expense' if the cell says Cr/Dr)."""
    text = (value or "").strip()
    if not text or text in ("-", "--"):
        return None, None

    hint = None
    match = re.search(r"\s*(dr|cr)\.?$", text, re.I)
    if match:
        hint = "Expense" if match.group(1).lower() == "dr" else "Income"
        text = text[:match.start()]

    text = text.strip()
    # Accept standard Indian/Western grouping, a single sign or parentheses,
    # and familiar currency prefixes. Do not turn "12oops34" into 1234.
    parenthesized = text.startswith("(") and text.endswith(")")
    if parenthesized:
        text = text[1:-1].strip()
    sign = ""
    if text[:1] in ("-", "+"):
        sign, text = text[0], text[1:].strip()
    text = re.sub(r"^(?:₹|INR\b|Rs\.?(?![A-Za-z]))\s*", "", text, flags=re.I)
    if not sign and text[:1] in ("-", "+"):
        sign, text = text[0], text[1:].strip()
    if (parenthesized and sign) or not re.fullmatch(
        r"(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+|[0-9]{1,2}(?:,[0-9]{2})+,[0-9]{3})(?:\.[0-9]+)?", text
    ):
        raise ValueError("Invalid monetary amount.")
    try:
        amount = Decimal(text.replace(",", ""))
    except InvalidOperation as exc:
        raise ValueError("Invalid monetary amount.") from exc
    return (-amount if parenthesized or sign == "-" else amount), hint


def _cell(cells, columns, field):
    index = columns.get(field)
    if index is None or index >= len(cells):
        return ""
    return (cells[index] or "").strip()


def parse_csv(data: bytes) -> ParseResult:
    result = ParseResult()
    rows = _read_rows(_decode(data))

    header_index, columns = _find_header(rows)
    if header_index is None:
        result.errors.append(
            "Could not find the header row. The file needs a date column, a description "
            "column and either an amount column or debit/credit columns."
        )
        return result

    unknown_categories = set()
    inferred_from_sign = []
    body = rows[header_index + 1:]

    if len(body) > MAX_ROWS:
        result.errors.append(f"Too many rows ({len(body)}). The limit is {MAX_ROWS}.")
        return result

    for offset, cells in enumerate(body):
        line = header_index + offset + 2          # line number in the file, starting at 1
        if not any((c or "").strip() for c in cells):
            continue

        label = f"Row {line}"
        date_text = _cell(cells, columns, "date")
        first_text = next((c.strip() for c in cells if c and c.strip()), "")

        if END_OF_TABLE.match(first_text):
            break                                    # disclaimer / closing lines
        if not date_text:
            continue                                 # totals, notes, blank-date lines

        row_date = parse_date(date_text)
        if row_date is None:
            result.errors.append(f"{label}: invalid date '{date_text}'.")
            continue

        description = " ".join(_cell(cells, columns, "description").split())
        if not description:
            result.errors.append(f"{label}: description is required.")
            continue

        try:
            transaction_type, amount, from_sign = _resolve_amount(cells, columns)
            amount = validate_statement_money(amount, max_digits=12, positive=True)
        except ValueError as exc:
            result.errors.append(f"{label}: {exc}")
            continue

        balance = None
        balance_text = _cell(cells, columns, "balance")
        if balance_text:
            try:
                balance = parse_amount(balance_text)[0]
                if balance is not None:
                    balance = validate_statement_money(balance, max_digits=14)
            except ValueError:
                result.errors.append(f"{label}: invalid balance; fix or explicitly skip this row.")
                continue

        category = None
        category_text = _cell(cells, columns, "category")
        if category_text:
            try:
                category = canonical_category(category_text)
            except ValueError:
                unknown_categories.add(category_text)

        if category:
            try:
                check_category_direction(category, transaction_type)
            except ValueError as exc:
                result.errors.append(f"{label}: {exc}")
                continue

        cleaned, payee, payee_key, ref = build_details(description)
        if ref is None:
            cleaned = description                    # not a UPI line: keep the text as written

        row = ParsedRow(
            date=row_date,
            amount=amount,
            transaction_type=transaction_type,
            balance=balance,
            description=cleaned[:255],
            raw_description=description,
            payee=payee,
            payee_key=payee_key,
            external_ref=ref,
            bank=BANK,
            category=category,
            notes=_cell(cells, columns, "notes") or None,
        )
        result.rows.append(row)
        if from_sign:
            inferred_from_sign.append(row)

    # An Amount column with neither a type column nor Dr/Cr marks: negative = expense. If
    # nothing is negative we cannot tell, and guessing would call every expense income.
    if inferred_from_sign and all(r.transaction_type == "Income" for r in inferred_from_sign):
        result.rows = []
        result.errors.append(
            "Cannot tell income from expense: the Amount column has no negative values and "
            "there is no type column. Add a 'transaction_type' column (Income/Expense)."
        )
        return result

    if inferred_from_sign:
        result.warnings.append("Income/expense was taken from the sign of Amount (negative = expense).")

    if unknown_categories:
        names = ", ".join(sorted(unknown_categories))
        result.warnings.append(
            f"Categories not recognised and categorized automatically instead: {names}."
        )

    if result.rows and all(r.balance is not None for r in result.rows):
        ordered = result.rows if result.rows[0].date <= result.rows[-1].date else list(reversed(result.rows))
        result.warnings.extend(check_balances(ordered))

    return result


def _resolve_amount(cells, columns) -> Tuple[str, Decimal, bool]:
    """Returns (type, positive amount, inferred_from_sign)."""
    if "debit" in columns or "credit" in columns:
        debit = parse_amount(_cell(cells, columns, "debit"))[0]
        credit = parse_amount(_cell(cells, columns, "credit"))[0]
        debit = debit if debit else None
        credit = credit if credit else None

        if debit and credit:
            raise ValueError("both debit and credit have an amount.")
        if debit:
            return "Expense", abs(debit), False
        if credit:
            return "Income", abs(credit), False
        if "amount" not in columns:
            raise ValueError("no debit or credit amount.")

    amount, hint = parse_amount(_cell(cells, columns, "amount"))
    if not amount:
        raise ValueError("amount is missing or zero.")

    type_text = _cell(cells, columns, "type").lower().strip()
    if type_text:
        if type_text in INCOME_WORDS:
            return "Income", abs(amount), False
        if type_text in EXPENSE_WORDS:
            return "Expense", abs(amount), False
        raise ValueError(f"unknown transaction type '{type_text}' (use Income or Expense).")

    if hint:
        return hint, abs(amount), False

    return ("Expense" if amount < 0 else "Income"), abs(amount), True
