import csv
import io
from datetime import date
from decimal import Decimal

import pytest

from app.parsers.federal_parser import (
    FederalPdfError, extract_federal_text_from_pdf, parse_federal_statement,
)
from app.parsers.registry import PARSERS

HEADER = ["Date", "Value Date", "Particulars", "Tran Type", "Tran ID", "Cheque Details",
          "Withdrawals", "Deposits", "Balance", "DR/CR"]
OPENING = ["", "", "Opening Balance", "", "", "", "", "", "100.00", "Cr"]
DEBIT = ["19-OCT-2026", "19-OCT-2026", "UPIOUT/123456789012/demo.\nshop@bank/Paid via/5814",
         "TFR", "S1001", "", "20.00", "", "80.00", "Cr"]
CREDIT = ["19-OCT-2026", "20-OCT-2026", "UPI IN/123456789012/demo.shop@bank/UPI/0000",
          "TFR", "S1002", "", "", "20.00", "100.00", "Cr"]
NEFT = ["20-OCT-2026", "20-OCT-2026", "NFT/DEMO COMPANY/REF123/CANARA",
        "FT", "S1003", "", "", "1,000.00", "1,100.00", "Cr"]


def tsv(*rows):
    out = io.StringIO()
    csv.writer(out, delimiter="\t", lineterminator="\n").writerows(rows)
    return out.getvalue()


def test_federal_debit_credit_reference_and_wrapping():
    result = parse_federal_statement(tsv(HEADER, OPENING, DEBIT, CREDIT, NEFT))
    assert not result.errors and not result.warnings
    assert [(r.transaction_type, r.amount, r.balance) for r in result.rows] == [
        ("Expense", Decimal("20.00"), Decimal("80.00")),
        ("Income", Decimal("20.00"), Decimal("100.00")),
        ("Income", Decimal("1000.00"), Decimal("1100.00")),
    ]
    first, second, third = result.rows
    assert first.date == second.date == date(2026, 10, 19)
    assert first.payee == second.payee == "demo.shop"
    assert first.payee_key == second.payee_key == "demoshop"
    assert first.description == "UPI/DR/demo.shop"
    assert second.description == "UPI/CR/demo.shop"
    assert "123456789012" in first.raw_description
    assert first.external_ref != second.external_ref
    assert third.bank == "Federal"
    assert PARSERS["federal"] is parse_federal_statement


def test_federal_balance_mismatch_is_error():
    bad = DEBIT.copy(); bad[8] = "70.00"
    result = parse_federal_statement(tsv(HEADER, OPENING, bad))
    assert result.errors and result.rows[0].warnings


def test_federal_rejects_two_amounts():
    bad = DEBIT.copy(); bad[7] = "20.00"
    result = parse_federal_statement(tsv(HEADER, OPENING, bad))
    assert result.errors and not result.rows


def test_federal_dr_balance_is_negative_not_transaction_direction():
    row = DEBIT.copy(); row[6] = "120.00"; row[8] = "20.00"; row[9] = "Dr"
    result = parse_federal_statement(tsv(HEADER, OPENING, row))
    assert not result.errors
    assert result.rows[0].balance == Decimal("-20.00")


def test_federal_duplicate_id_is_error():
    result = parse_federal_statement(tsv(HEADER, OPENING, DEBIT, DEBIT))
    assert any("Repeated" in error for error in result.errors)


def make_pdf(page_label="Page 1 of 1", image_only=False):
    # Test-only dependency: reportlab. No new runtime dependency is needed.
    pytest.importorskip("reportlab")
    from reportlab.pdfgen import canvas
    from reportlab.platypus import Table, TableStyle, Paragraph
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib import colors
    out = io.BytesIO()
    c = canvas.Canvas(out, pagesize=(842, 595))
    if not image_only:
        c.drawString(20, 570, "Federal Bank - Synthetic test statement")
        styles = getSampleStyleSheet()
        rows = [HEADER, OPENING, DEBIT, CREDIT, NEFT]
        rows = [[Paragraph(v.replace("\n", "<br/>"), styles["Normal"]) if v else ""
                 for v in row] for row in rows]
        table = Table(rows, colWidths=[75,75,225,45,60,60,65,65,65,40])
        table.setStyle(TableStyle([("GRID", (0,0), (-1,-1), 0.5, colors.black)]))
        _, h = table.wrap(800, 500)
        table.drawOn(c, 20, 540-h)
        c.drawString(20, 20, page_label)
    else:
        c.rect(20, 20, 100, 100)
    c.showPage(); c.save()
    return out.getvalue()


def test_federal_pdf_extractor_preserves_columns():
    result = parse_federal_statement(extract_federal_text_from_pdf(make_pdf()))
    assert not result.errors, result.errors
    assert len(result.rows) == 3
    assert result.rows[0].payee_key == "demoshop"


def test_federal_rejects_missing_pages():
    with pytest.raises(FederalPdfError, match="incomplete"):
        extract_federal_text_from_pdf(make_pdf("Page 1 of 2"))


def test_federal_rejects_no_text():
    with pytest.raises(FederalPdfError, match="no extractable text"):
        extract_federal_text_from_pdf(make_pdf(image_only=True))
