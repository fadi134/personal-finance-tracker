import re
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import List, Optional


@dataclass
class ParsedRow:
    date: date
    amount: Decimal
    transaction_type: str             # "Income" or "Expense"
    balance: Optional[Decimal]
    description: str                  # cleaned: used for display and merchant matching
    raw_description: str              # as printed on the statement (wrapping and noise removed)
    payee: Optional[str]              # name as printed
    payee_key: Optional[str]          # lowercase letters/digits only: stable across line wraps
    external_ref: Optional[str]       # UPI reference number: used for de-duplication
    bank: str
    warnings: List[str] = field(default_factory=list)
    category: Optional[str] = None    # only when the file itself says so (CSV)
    notes: Optional[str] = None


@dataclass
class ParseResult:
    rows: List[ParsedRow] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)     # rows that could not be read


# Lines that mean "the transaction table is over" (disclaimers, closing notes).
# Phrases are common Indian-bank wording; extend the list from real statements.
END_OF_TABLE = re.compile(
    r"^(disclaimer|unless the constituent|this is a computer|computer generated|"
    r"end of statement|\*+\s*end of|closing balance|statement summary|"
    r"for any (query|queries|clarification)|toll[\s-]*free)",
    re.I,
)

MAX_DESCRIPTION_LENGTH = 250


def make_payee_key(name) -> str:
    """'SREERAG K' -> 'sreeragk'. Same key however the bank wrapped the line."""
    return re.sub(r"[^a-z0-9]", "", (name or "").lower())


PAYEE_PREFIX_MIN = 6      # a name this short is too easy to confuse with another person


def same_payee(a, b) -> bool:
    """Two payee keys that are the same payee: identical, or one is a bank-cut version of the
    other ('annsres' / 'annsrest'). Used for memory hints and for merging review groups."""
    if not a or not b:
        return False
    if a == b:
        return True
    short, long_ = sorted((a, b), key=len)
    return (
        len(short) >= PAYEE_PREFIX_MIN
        and long_.startswith(short)
        and len(long_) <= len(short) * 2
    )


def to_decimal(text: str) -> Decimal:
    return Decimal(text.replace(",", ""))


def normalize_slashes(text: str) -> str:
    """Collapse whitespace and remove spaces around '/' (statements wrap lines mid-field)."""
    return re.sub(r"\s*/\s*", "/", " ".join(text.split()))


def _parse_upi(text: str) -> Optional[dict]:
    # UPI/{DR|CR}/{reference}/{name}/{bank}/{vpa}/{remark}
    parts = text.split("/")
    if len(parts) < 4 or parts[0].strip().upper() != "UPI":
        return None
    direction = parts[1].strip().upper()
    ref = parts[2].strip()
    if direction not in ("DR", "CR") or not re.fullmatch(r"\d{9,16}", ref):
        return None

    def part(i):
        return parts[i].strip() if len(parts) > i else ""

    return {"direction": direction, "ref": ref, "name": part(3), "vpa": part(5).replace(" ", "")}


MONTHS = {"JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "SEPT", "OCT", "NOV", "DEC"}

# Words that say how money moved, not who it moved to
GENERIC_WORDS = {
    "NEFT", "IMPS", "RTGS", "UPI", "CR", "DR", "BY", "TO", "FROM", "TRANSFER", "TRF", "TFR",
    "THE", "FOR", "OF", "AND", "ON", "IN", "NO", "ENTRY", "DATED", "PAYMENT", "PAID", "POS",
    "ECOM", "DEBIT", "CREDIT", "CASH", "CHQ", "CHEQUE", "DEPOSIT", "WITHDRAWAL", "WDL", "DEP", "ATM",
}

MIN_STABLE_KEY = 8

# An Indian mobile number: 10 digits starting 6-9, not part of a longer number (a 12-digit
# reference contains one, so the look-arounds matter)
PHONE = re.compile(r"(?<!\d)[6-9]\d{9}(?!\d)")


def stable_payee(text: str):
    """(label, key) for a row that is not UPI, so it can still be remembered and grouped.

    Reference numbers, dates, times and months change on every statement line; what is left
    ('SMS CHARGES ON ACTUAL BASIS', 'NEFT CR EC NEFT PARKING BGL A C ...') repeats. Returns
    (None, None) when nothing but generic words is left, because 'NEFT CR' alone would
    lump unrelated payers together."""
    tokens = re.findall(r"[A-Za-z0-9]+", text)
    kept = [t for t in tokens if not re.search(r"\d", t) and t.upper() not in MONTHS]
    meaningful = [t for t in kept if len(t) >= 3 and t.upper() not in GENERIC_WORDS]

    if not meaningful:
        # 'IMPS/P2A/<ref>/9876543210': the number IS the payer. Only when nothing else names them.
        phone = PHONE.search(text)
        if phone:
            kept.append(phone.group())
            meaningful = [phone.group()]

    label = " ".join(kept)[:MAX_DESCRIPTION_LENGTH].strip()
    key = make_payee_key(label)       # from the stored label, so the key can always be rebuilt from it
    if not meaningful or len(key) < MIN_STABLE_KEY:
        return None, None
    return label, key


def build_details(raw_text: str):
    """Returns (description, payee, payee_key, external_ref) from the joined description text."""
    text = normalize_slashes(raw_text)

    if text.upper().startswith("UPI/"):
        upi = _parse_upi(text.split("//")[0])   # everything after '//' is a bank hash
        if upi:
            payee = upi["name"] or None
            key = make_payee_key(payee)
            # keep the part before '@': the bank handle (@oksbi, @cnrb) would match bank names
            vpa_name = upi["vpa"].split("@")[0]
            if vpa_name.startswith("**"):      # Canara masks the VPA ('**84361'): no information
                vpa_name = ""
            description = "/".join(
                p for p in ("UPI", upi["direction"], upi["name"], vpa_name) if p
            )
            return description, payee, (key or None), upi["ref"]

    label, key = stable_payee(text)
    return text, label, key, None


def check_balances(rows: List[ParsedRow]) -> List[str]:
    """previous balance +/- amount must equal this row's balance."""
    warnings = []
    for prev, row in zip(rows, rows[1:]):
        if prev.balance is None or row.balance is None:
            continue
        if row.transaction_type == "Income":
            expected = prev.balance + row.amount
        else:
            expected = prev.balance - row.amount
        if expected != row.balance:
            message = (
                f"{row.date} {row.amount}: balance {row.balance} does not follow "
                f"previous balance {prev.balance}. A row may be missing or misread."
            )
            row.warnings.append(message)
            warnings.append(message)
    return warnings
