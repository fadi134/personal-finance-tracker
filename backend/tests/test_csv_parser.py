from datetime import date
from decimal import Decimal

from app.parsers.csv_parser import parse_csv, parse_amount, parse_date


def csv_bytes(text: str, encoding="utf-8") -> bytes:
    return text.strip("\n").encode(encoding)


def test_template_csv():
    data = csv_bytes("""
date,description,amount,transaction_type,category
2026-10-01,Swiggy order,250.50,Expense,Food & Dining
2026-10-02,Salary,50000,Income,
""")
    result = parse_csv(data)
    assert not result.errors
    assert len(result.rows) == 2
    first, second = result.rows
    assert first.date == date(2026, 10, 1)
    assert first.amount == Decimal("250.50")
    assert first.transaction_type == "Expense"
    assert first.category is not None            # canonicalized
    assert second.transaction_type == "Income"
    assert second.category is None               # left to the categorizer
    assert first.bank == "CSV"


def test_bank_style_with_preamble_debit_credit_and_bom():
    text = """Account Statement,,,,
Name: Test User,,,,
,,,,
Txn Date,Narration,Debit,Credit,Balance
01/10/2026,TEA SHOP,50.00,,950.00
02/10/2026,SALARY,,1000.00,1950.00
"""
    result = parse_csv(("﻿" + text).encode("utf-8"))
    assert not result.errors, result.errors
    assert [r.transaction_type for r in result.rows] == ["Expense", "Income"]
    assert result.rows[0].date == date(2026, 10, 1)
    assert result.rows[1].balance == Decimal("1950.00")
    assert not result.warnings


def test_rupee_sign_and_commas_in_amount():
    data = csv_bytes('date,description,amount,type\n2026-10-01,Book,"\u20b9 1,200.00",Expense\n')
    result = parse_csv(data)
    assert not result.errors, result.errors
    assert result.rows[0].amount == Decimal("1200.00")


def test_cp1252_file_is_decoded():
    data = csv_bytes("date,description,amount,type\n2026-10-01,Caf\u00e9 Coffee,80,Expense\n",
                     encoding="cp1252")
    result = parse_csv(data)
    assert not result.errors, result.errors
    assert result.rows[0].description == "Caf\u00e9 Coffee"


def test_dr_cr_suffix_in_amount():
    data = csv_bytes("""
date,description,amount
01-10-2026,Shop,100.00 Dr
02-10-2026,Refund,40.00 Cr
""")
    result = parse_csv(data)
    assert not result.errors
    assert [r.transaction_type for r in result.rows] == ["Expense", "Income"]


def test_negative_means_expense_with_warning():
    data = csv_bytes("""
date,description,amount
2026-10-01,Shop,-100
2026-10-02,Salary,500
""")
    result = parse_csv(data)
    assert not result.errors
    assert [r.transaction_type for r in result.rows] == ["Expense", "Income"]
    assert any("sign" in w for w in result.warnings)


def test_all_positive_without_type_is_an_error():
    data = csv_bytes("""
date,description,amount
2026-10-01,Shop,100
2026-10-02,Cafe,50
""")
    result = parse_csv(data)
    assert result.rows == []
    assert result.errors and "transaction_type" in result.errors[0]


def test_invalid_rows_report_line_numbers():
    data = csv_bytes("""
date,description,amount,transaction_type
2026-10-01,Good,10,Expense
not-a-date,Bad date,10,Expense
2026-10-03,,10,Expense
2026-10-04,Bad amount,abc,Expense
2026-10-05,Bad type,10,Maybe
""")
    result = parse_csv(data)
    assert len(result.rows) == 1
    assert len(result.errors) == 4
    assert result.errors[0].startswith("Row 3")
    assert result.errors[1].startswith("Row 4")
    assert result.errors[2].startswith("Row 5")
    assert result.errors[3].startswith("Row 6")


def test_missing_header_is_an_error():
    result = parse_csv(csv_bytes("foo,bar\n1,2\n"))
    assert result.rows == []
    assert "header" in result.errors[0].lower()


def test_unknown_category_warns_and_falls_back():
    data = csv_bytes("""
date,description,amount,transaction_type,category
2026-10-01,Shop,10,Expense,Spaceships
""")
    result = parse_csv(data)
    assert not result.errors
    assert result.rows[0].category is None
    assert any("Spaceships" in w for w in result.warnings)


def test_footer_stops_parsing():
    data = csv_bytes("""
Date,Narration,Debit,Credit
01/10/2026,Shop,10.00,
Disclaimer: this is a computer generated statement,,,
02/10/2026,Should not be read,10.00,
""")
    result = parse_csv(data)
    assert len(result.rows) == 1


def test_identical_rows_are_kept_both():
    data = csv_bytes("""
date,description,amount,transaction_type
2026-10-01,Tea,50,Expense
2026-10-01,Tea,50,Expense
""")
    assert len(parse_csv(data).rows) == 2


def test_upi_narration_gets_payee_and_ref():
    data = csv_bytes("""
Date,Narration,Debit,Credit
01/10/2026,UPI/DR/123456789012/GRAVITY/YESB/gravity@ybl/Payment,120.00,
""")
    row = parse_csv(data).rows[0]
    assert row.external_ref == "123456789012"
    assert row.payee and "gravity" in row.payee.lower()
    assert row.payee_key


def test_non_upi_description_kept_as_written():
    data = csv_bytes("""
date,description,amount,transaction_type
2026-10-01,Electricity bill - October,900,Expense
""")
    row = parse_csv(data).rows[0]
    assert row.description == "Electricity bill - October"
    assert row.external_ref is None


def test_both_debit_and_credit_is_an_error():
    data = csv_bytes("""
Date,Narration,Debit,Credit
01/10/2026,Odd,10.00,20.00
""")
    result = parse_csv(data)
    assert result.rows == [] and len(result.errors) == 1


def test_helpers():
    assert parse_date("31/10/2026") == date(2026, 10, 31)
    assert parse_date("2026-10-31 14:30:00") == date(2026, 10, 31)
    assert parse_date("31-Oct-2026") == date(2026, 10, 31)
    assert parse_date("nonsense") is None
    assert parse_amount("(1,500.00)")[0] == Decimal("-1500.00")
    assert parse_amount("")[0] is None
