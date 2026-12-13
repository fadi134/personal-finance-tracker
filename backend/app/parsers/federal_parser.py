"""Federal Bank's ten-column, text-based account statement format."""
import csv
import io
import re
from datetime import datetime
from decimal import Decimal, InvalidOperation

import pdfplumber
from pdfminer.pdfdocument import PDFPasswordIncorrect
from pdfplumber.utils.exceptions import PdfminerException

from app.parsers.base import (
    MAX_DESCRIPTION_LENGTH, ParsedRow, ParseResult, build_details,
    make_payee_key, normalize_slashes, to_decimal,
)
from app.parsers.pdf_reader import PdfPasswordError

BANK = "Federal"
DATE = re.compile(r"^\d{2}-[A-Za-z]{3}-\d{4}$")
MONEY = re.compile(r"^(?:\d+|\d{1,3}(?:,\d{2,3})+)\.\d{2}$")
UPI = re.compile(r"^UPI\s*(IN|OUT)\s*/\s*(\d{9,16})\s*/\s*(.*)$", re.I)
PAGE_NUMBER = re.compile(r"\bPage\s+(\d+)\s+of\s+(\d+)\b", re.I)
TRAN_ID = re.compile(r"^[A-Za-z0-9-]+$")


class FederalPdfError(ValueError):
    """The document cannot be safely read as a Federal Bank statement."""


def _clean(value):
    return " ".join((value or "").split())


def _looks_like_transaction_table(table):
    # The account-details table is not the transaction table. Continuation
    # pages have no column headings, so also recognize dated rows.
    for row in table:
        if len(row) != 10:
            continue
        first, second, particulars = map(_clean, row[:3])
        if (DATE.fullmatch(first) or DATE.fullmatch(second)
                or particulars.lower() in {"opening balance", "closing balance"}
                or (first.lower() == "date" and second.lower() == "value date")):
            return True
    return False


def extract_federal_text_from_pdf(pdf_bytes, password=None):
    """Keep empty debit/credit cells instead of flattening the PDF to words.

    Serialize the ten cells per row as TSV for the existing parser(text)
    interface. Only the transaction table is serialized, never account details.
    """
    output = io.StringIO()
    writer = csv.writer(output, delimiter="\t", lineterminator="\n")
    printed_pages = []
    found_table = False
    try:
        with pdfplumber.open(io.BytesIO(pdf_bytes), password=password) as pdf:
            page_count = len(pdf.pages)
            for page_no, page in enumerate(pdf.pages, 1):
                text = page.extract_text() or ""
                if not text.strip():
                    raise FederalPdfError(
                        f"PDF page {page_no} has no extractable text. "
                        "Upload the original text-based statement; OCR is not enabled."
                    )
                page_match = PAGE_NUMBER.search(text)
                if page_match:
                    printed_pages.append(tuple(map(int, page_match.groups())))
                tables = [table for table in page.extract_tables() or []
                          if _looks_like_transaction_table(table)]
                # Do not silently drop a page whose text looks like transaction rows.
                date_pair = re.search(
                    r"\d{2}-[A-Za-z]{3}-\d{4}\s+\d{2}-[A-Za-z]{3}-\d{4}", text
                )
                if not tables and (date_pair or re.search(r"\bUPI\s*(?:IN|OUT)\s*/", text, re.I)):
                    raise FederalPdfError(
                        f"Could not extract the transaction table on PDF page {page_no}."
                    )
                for table in tables:
                    found_table = True
                    for row in table:
                        writer.writerow([_clean(cell) for cell in row])
            if printed_pages:
                totals = {total for _, total in printed_pages}
                actual = [number for number, _ in printed_pages]
                if (totals != {page_count} or actual != list(range(1, page_count + 1))):
                    raise FederalPdfError(
                        "Statement page numbers are incomplete or out of order. "
                        "Upload the complete statement."
                    )
    except (PDFPasswordIncorrect, PdfminerException) as exc:
        if any(isinstance(item, PDFPasswordIncorrect) for item in [exc, *exc.args]):
            raise PdfPasswordError(
                "PDF is password protected, or the password is wrong."
            ) from exc
        raise
    if not found_table:
        raise FederalPdfError("No Federal Bank transaction table found.")
    return output.getvalue()


def _money(value, optional=False):
    value = value.strip()
    if optional and value in ("", "-", "—"):
        return Decimal("0.00")
    if not MONEY.fullmatch(value):
        raise ValueError("Invalid monetary value.")
    return to_decimal(value)


def _signed_balance(value, marker):
    balance = _money(value)
    marker = marker.upper()
    if marker not in ("CR", "DR"):
        raise ValueError("Missing or invalid balance DR/CR marker.")
    return -balance if marker == "DR" else balance


def _details(raw, direction):
    """Return the shared display description, payee, key and UPI direction."""
    match = UPI.fullmatch(raw)
    if not match:
        description, payee, key, _ = build_details(raw)
        return description, payee, key, None

    upi_direction, _upi_ref, remainder = match.groups()
    # The VPA is sometimes wrapped mid-word; keep the local part, not the
    # payment provider suffix (@oksbi, @ybl, etc.). Retain the full original
    # narration (including the UPI reference) separately in raw_description.
    handle = re.sub(r"\s+", "", remainder.split("/", 1)[0])
    payee = handle.split("@", 1)[0] or None
    key = make_payee_key(payee) or None
    description = "/".join(p for p in (
        "UPI", "CR" if direction == "Income" else "DR", payee
    ) if p)
    return description, payee, key, upi_direction.upper()


def parse_federal_statement(text: str) -> ParseResult:
    """Parse TSV produced by extract_federal_text_from_pdf into ParsedRows.

    Date | Value Date | Particulars | Tran Type | Tran ID | Cheque Details |
    Withdrawals | Deposits | Balance | DR/CR is ten columns in
    the supplied statement: the first two dates are separate cells.
    """
    result = ParseResult()
    previous_balance = None
    seen_refs = set()
    for line_no, cells in enumerate(csv.reader(io.StringIO(text), delimiter="\t"), 1):
        cells = [_clean(cell) for cell in cells]
        if not any(cells):
            continue
        if len(cells) != 10:
            result.errors.append(f"Table row {line_no}: expected 10 columns.")
            previous_balance = None
            continue
        date_text, value_date, particulars, _tran_type, tran_id, _cheque, debit, credit, balance, marker = cells
        if date_text.lower() == "date" and value_date.lower() == "value date":
            continue
        if particulars.lower() in ("opening balance", "closing balance"):
            try:
                stated = _signed_balance(balance, marker)
                if particulars.lower() == "opening balance":
                    previous_balance = stated
                elif previous_balance is not None and stated != previous_balance:
                    result.errors.append(f"Table row {line_no}: closing balance mismatch.")
            except (ValueError, InvalidOperation) as exc:
                result.errors.append(f"Table row {line_no}: {exc}")
            continue
        try:
            if not DATE.fullmatch(date_text) or not DATE.fullmatch(value_date):
                raise ValueError("Missing or invalid transaction/value date.")
            row_date = datetime.strptime(date_text.upper(), "%d-%b-%Y").date()
            datetime.strptime(value_date.upper(), "%d-%b-%Y")
            if not particulars:
                raise ValueError("Missing particulars.")
            if not TRAN_ID.fullmatch(tran_id):
                raise ValueError("Missing or invalid transaction ID.")
            withdrawal, deposit = _money(debit, True), _money(credit, True)
            if (withdrawal > 0) == (deposit > 0):
                raise ValueError("Expected exactly one positive withdrawal or deposit.")
            direction = "Expense" if withdrawal > 0 else "Income"
            amount = withdrawal or deposit
            running_balance = _signed_balance(balance, marker)
            raw = normalize_slashes(particulars)
            description, payee, key, upi_direction = _details(raw, direction)
            # UPI references can occur in both the payment and its reversal.
            # Use the bank's printed transaction ID, date and direction instead.
            ref = f"federal:{row_date.isoformat()}:{tran_id.upper()}:{direction.lower()}"
            if ref in seen_refs:
                raise ValueError("Repeated Federal transaction ID in the statement.")
            seen_refs.add(ref)
        except (ValueError, InvalidOperation) as exc:
            result.errors.append(f"Table row {line_no}: {exc}")
            previous_balance = None
            continue

        warnings = []
        if upi_direction and upi_direction != ("OUT" if direction == "Expense" else "IN"):
            warnings.append("UPI narration disagrees with the debit/credit column; used the column.")
        if len(raw) > MAX_DESCRIPTION_LENGTH:
            warnings.append("Description is unusually long; verify extracted particulars.")
        if previous_balance is not None:
            expected = previous_balance + deposit - withdrawal
            if expected != running_balance:
                message = f"Table row {line_no}: running balance mismatch; a row may be missing or misread."
                warnings.append(message)
                result.errors.append(message)
        result.rows.append(ParsedRow(
            date=row_date, amount=amount, transaction_type=direction,
            balance=running_balance, description=description,
            raw_description=raw, payee=payee, payee_key=key,
            external_ref=ref, bank=BANK, warnings=warnings,
        ))
        result.warnings.extend(f"{row_date} {amount}: {message}" for message in warnings)
        previous_balance = running_balance
    return result
