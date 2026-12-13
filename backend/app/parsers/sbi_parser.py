import re
from datetime import datetime

from app.parsers.base import (
    END_OF_TABLE, MAX_DESCRIPTION_LENGTH, ParsedRow, ParseResult, build_details, check_balances, normalize_slashes, to_decimal,
)

BANK = "SBI"

AMOUNT = r"(?:-|[\d,]+\.\d{2})"

# Txn Date | Value Date | Description | Ref/Cheque No | Debit | Credit | Balance
ROW = re.compile(
    r"^(\d{2}/\d{2}/\d{4})\s+\d{2}/\d{2}/\d{4}\s+(.*?)\s+(\S+)\s+"
    + rf"({AMOUNT})\s+({AMOUNT})\s+([\d,]+\.\d{{2}})$"
)
STARTS_WITH_DATES = re.compile(r"^\d{2}/\d{2}/\d{4}\s+\d{2}/\d{2}/\d{4}")

TYPE_LABEL = re.compile(r"^(WDL|DEP|TO|BY)\s+(TFR|TRANSFER)$", re.I)   # printed ABOVE the next row
BRANCH_LINE = re.compile(r"^\d+\s+AT\s+\d+$", re.I)                     # '0097735162098 AT 70979'
PAGE_FOOTER = re.compile(r"^page\s*no\.?\s*\d+", re.I)
MAX_CONTINUATION_LINES = 4
HEADER_NOISE = re.compile(
    r"^(balance|debit|credit|txn date.*|value date.*|description.*|ref no.*)$", re.I
)


def parse_sbi_statement(text: str) -> ParseResult:
    result = ParseResult()
    blocks = []
    current = None

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue

        if PAGE_FOOTER.match(line) or END_OF_TABLE.match(line):
            if current:
                current["closed"] = True      # disclaimer / closing text is not a description
            continue

        match = ROW.match(line)
        if match:
            current = {
                "date": match.group(1),
                "desc": match.group(2),
                "debit": match.group(4),
                "credit": match.group(5),
                "balance": match.group(6),
                "parts": [],
                "closed": False,
            }
            blocks.append(current)
            continue

        if STARTS_WITH_DATES.match(line):
            result.warnings.append(f"Could not read this line: {line[:80]}")
            current = None
            continue

        if current is None or current["closed"]:
            continue
        if TYPE_LABEL.match(line) or HEADER_NOISE.match(line):
            continue
        if BRANCH_LINE.match(line):
            current["closed"] = True      # branch name follows; not part of the description
            continue

        if len(current["parts"]) >= MAX_CONTINUATION_LINES:
            current["closed"] = True
            continue

        current["parts"].append(line)

    for block in blocks:
        debit, credit = block["debit"], block["credit"]

        if debit != "-" and credit == "-":
            transaction_type, amount = "Expense", to_decimal(debit)
        elif credit != "-" and debit == "-":
            transaction_type, amount = "Income", to_decimal(credit)
        else:
            result.warnings.append(
                f"{block['date']}: could not tell debit from credit ({debit} / {credit})."
            )
            continue

        try:
            row_date = datetime.strptime(block["date"], "%d/%m/%Y").date()
        except ValueError:
            result.warnings.append(f"Invalid date: {block['date']}")
            continue

        raw = normalize_slashes(" ".join([block["desc"]] + block["parts"]))
        description, payee, payee_key, ref = build_details(raw)

        warnings = []
        if len(raw) > MAX_DESCRIPTION_LENGTH:
            warnings.append("Description is unusually long; text from outside the table may be mixed in.")
            result.warnings.append(f"{row_date} {amount}: {warnings[0]}")

        result.rows.append(
            ParsedRow(
                date=row_date,
                amount=amount,
                transaction_type=transaction_type,
                balance=to_decimal(block["balance"]),
                description=description,
                raw_description=raw,
                payee=payee,
                payee_key=payee_key,
                external_ref=ref,
                bank=BANK,
                warnings=warnings,
            )
        )

    result.warnings.extend(check_balances(result.rows))
    return result
