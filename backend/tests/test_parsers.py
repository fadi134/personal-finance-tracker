from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from app.parsers.canara_parser import parse_canara_statement
from app.parsers.pdf_reader import extract_text_from_pdf
from app.parsers.sbi_parser import parse_sbi_statement

FIXTURES = Path(__file__).parent / "fixtures"


def load_text(name):
    path = FIXTURES / name
    if not path.exists():
        pytest.skip(f"{name} not found in tests/fixtures")
    return extract_text_from_pdf(path.read_bytes())


def summarize(result):
    return [(r.date, r.transaction_type, r.amount, r.balance) for r in result.rows]


def D(value):
    return Decimal(value)


SBI_EXPECTED = [
    (date(2026, 9, 24), "Income", D("130.00"), D("608.34")),
    (date(2026, 9, 24), "Expense", D("400.00"), D("208.34")),
    (date(2026, 9, 25), "Expense", D("15.00"), D("193.34")),
    (date(2026, 9, 25), "Income", D("9.00"), D("202.34")),
    (date(2026, 9, 26), "Income", D("2000.00"), D("2202.34")),
    (date(2026, 9, 26), "Income", D("100.00"), D("2302.34")),
    (date(2026, 9, 26), "Expense", D("55.00"), D("2247.34")),
    (date(2026, 9, 26), "Expense", D("45.00"), D("2202.34")),
    (date(2026, 9, 27), "Expense", D("3.00"), D("2199.34")),
    (date(2026, 9, 27), "Expense", D("2000.00"), D("199.34")),
    (date(2026, 9, 30), "Expense", D("2.00"), D("197.34")),   # was wrongly Income before
    (date(2026, 9, 30), "Income", D("2.00"), D("199.34")),
    (date(2026, 10, 2), "Income", D("500.00"), D("699.34")),
]

CANARA_EXPECTED = [
    (date(2026, 9, 17), "Expense", D("50.00"), D("8467.12")),
    (date(2026, 9, 17), "Expense", D("50.00"), D("8417.12")),
    (date(2026, 9, 17), "Expense", D("50.00"), D("8367.12")),
    (date(2026, 9, 18), "Income", D("200.00"), D("8567.12")),
    (date(2026, 9, 18), "Expense", D("172.00"), D("8395.12")),
    (date(2026, 9, 18), "Expense", D("20.00"), D("8375.12")),
    (date(2026, 9, 18), "Expense", D("40.00"), D("8335.12")),
]

JUNK = ["Page no", "AT 70", "Date Particulars", "WDL TFR", "DEP TFR", "Chq:", "21:3", "10:4", "/2026"]


def test_sbi_rows_types_and_balances():
    result = parse_sbi_statement(load_text("sbi_sample.pdf"))
    assert summarize(result) == SBI_EXPECTED
    assert result.warnings == []


def test_sbi_descriptions_are_clean():
    result = parse_sbi_statement(load_text("sbi_sample.pdf"))
    for row in result.rows:
        for junk in JUNK:
            assert junk not in row.description, (junk, row.description)
            assert junk not in row.raw_description, (junk, row.raw_description)


def test_sbi_references_and_payees():
    result = parse_sbi_statement(load_text("sbi_sample.pdf"))
    upi_rows = [r for r in result.rows if r.description.startswith("UPI/")]
    assert len(upi_rows) == 12
    assert all(r.external_ref and len(r.external_ref) == 12 for r in upi_rows)
    assert len({r.external_ref for r in upi_rows}) == 12
    interest = result.rows[3]
    assert interest.description == "INTEREST CREDIT" and interest.external_ref is None
    # same person appears as a credit and a debit
    keys = [r.payee_key for r in result.rows]
    assert keys.count("sudhish") == 2


def test_canara_rows_types_and_balances():
    result = parse_canara_statement(load_text("canara_sample.pdf"))
    assert summarize(result) == CANARA_EXPECTED
    assert result.warnings == []


def test_canara_descriptions_are_clean():
    result = parse_canara_statement(load_text("canara_sample.pdf"))
    for row in result.rows:
        assert row.description.startswith("UPI/")
        assert "//" not in row.description
        for junk in JUNK:
            assert junk not in row.description, (junk, row.description)
        assert row.external_ref and len(row.external_ref) == 12


def test_canara_direction_comes_from_balance_not_keywords():
    # second row has no UPI/DR or UPI/CR marker, so only the balance can say it is a deposit
    text = (
        "UPI/DR/111111111111/SHOP/KLGB/shop@bank/PAY\n"
        "01-10-2026 100.00 900.00\n"
        "10:00:00\n"
        "Chq: 111111111111\n"
        "NEFT SALARY OCTOBER\n"
        "02-10-2026 25,000.00 25,900.00\n"
    )
    result = parse_canara_statement(text)
    assert [r.transaction_type for r in result.rows] == ["Expense", "Income"]
    assert result.warnings == []


def test_balance_mismatch_is_reported():
    text = (
        "UPI/DR/111111111111/SHOP/KLGB/shop@bank/PAY\n"
        "01-10-2026 100.00 900.00\n"
        "Chq: 111111111111\n"
        "UPI/DR/222222222222/SHOP/KLGB/shop@bank/PAY\n"
        "02-10-2026 100.00 500.00\n"
    )
    result = parse_canara_statement(text)
    assert any("does not follow" in w for w in result.warnings)


def test_canara_masked_vpa_is_left_out_of_description():
    result = parse_canara_statement(load_text("canara_sample.pdf"))
    assert result.rows[3].description == "UPI/CR/ANUPAM A"


# ---- text outside the transaction table must never reach a transaction ----

CANARA_WITH_DETAILS = """Account Holder: JOHN DOE
Address: 12 SOME STREET KOCHI
Customer ID 1234567
Date Particulars Deposits Withdrawals Balance
UPI/DR/111111111111/SHOP/KLGB/shop@bank/PAY
01-10-2026 100.00 900.00
10:00:00
Chq: 111111111111
page 1
Unless the constituent notifies the Bank immediately of any discrepancy
This is a computer generated statement
Date Particulars Deposits Withdrawals Balance
UPI/DR/222222222222/SHOP2/KLGB/shop2@bank/PAY
02-10-2026 100.00 800.00
Chq: 222222222222
Disclaimer: this statement is for information only
"""


def test_canara_ignores_details_before_and_disclaimer_after_table():
    result = parse_canara_statement(CANARA_WITH_DETAILS)
    assert len(result.rows) == 2
    assert result.warnings == []
    for row in result.rows:
        text = row.description + row.raw_description
        for leaked in ("JOHN", "STREET", "Customer", "Unless", "computer", "Disclaimer"):
            assert leaked not in text
        assert row.description.startswith("UPI/DR/SHOP")
        assert row.external_ref


def test_sbi_ignores_details_and_disclaimer():
    text = (
        "Customer Name JOHN DOE\n"
        "Address 12 SOME STREET\n"
        "25/09/2026 25/09/2026 INTEREST CREDIT - - 9.00 202.34\n"
        "Unless the constituent notifies the Bank immediately of any discrepancy\n"
        "Customer care 1800 000 000\n"
    )
    result = parse_sbi_statement(text)
    assert len(result.rows) == 1
    assert result.rows[0].raw_description == "INTEREST CREDIT"


def test_sbi_limits_continuation_lines():
    text = "25/09/2026 25/09/2026 SOME ENTRY - 5.00 - 100.00\n" + "\n".join(f"junk line {i}" for i in range(10))
    result = parse_sbi_statement(text)
    assert result.rows[0].raw_description.count("junk line") == 4


# ---- layouts seen in longer statements ----

LONG_LAYOUT = """Date Particulars Deposits Withdrawals Balance
Opening Balance 1,000.00
NEFT CR-SBI3262640001663- SBIN0004069-EC NEFT PARKING BGL A/C -- RDA/ATTN/NREAC/GLS//FOREI
21-09-2026 17,500.00 18,500.00
GN INWARDREMITTANCE//
Chq: 0
UPI/CR/130300767228/MUHAM
MED/IOBA/**702- 3@OKHDFCBANK/UPI//HDFE97
AA1E144FF4D15AF4B96377069
27-09-2026 50.00 18,550.00
9/2026 09:41:48
Chq: 130300767228
FLIPKARTPAYMENTSGURGAO
NHRIN-19/09/26 11:52:39/6449
28-09-2026 409.00 18,141.00
26 13:59:23
Chq: 129871459141
UPI/DR/129873722700/FRIENDI B/FDRL/**KES77@FBL/UPI//HD
FD856EE4481AE4509AE667EE
29-09-2026 397.00 17,744.00
Chq: 129873722700
"""


def test_opening_balance_is_used_and_not_part_of_a_description():
    result = parse_canara_statement(LONG_LAYOUT)
    assert len(result.rows) == 4
    assert result.warnings == []
    assert [r.transaction_type for r in result.rows] == ["Income", "Income", "Expense", "Expense"]
    for row in result.rows:
        assert "Opening" not in row.raw_description


def test_description_printed_below_the_row_line_stays_with_its_row():
    neft, upi = parse_canara_statement(LONG_LAYOUT).rows[:2]
    assert "GN INWARDREMITTANCE" in neft.raw_description
    assert upi.description == "UPI/CR/MUHAM MED"
    assert upi.external_ref == "130300767228"


def test_hash_date_time_fragments_do_not_leak_into_next_row():
    rows = parse_canara_statement(LONG_LAYOUT).rows
    for row in rows:
        assert "Chq" not in row.raw_description
        assert "13:59:23" not in row.raw_description
        assert "09:41:48" not in row.raw_description
    assert rows[3].external_ref == "129873722700"
