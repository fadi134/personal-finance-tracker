import io
from decimal import Decimal
from types import SimpleNamespace

import pytest

from app.parsers import ocr_reader, statement_reader
from app.parsers.ocr_reader import OcrError, PreparedPDF, prepare_pdf
from app.parsers.pdf_reader import PdfPasswordError
from app.parsers.base import ParseResult
from test_federal_parser import make_pdf, DEBIT, CREDIT, tsv


def native_pdf(texts):
    fitz = pytest.importorskip('pymupdf')
    with fitz.open() as doc:
        for text in texts:
            page = doc.new_page()
            if text:
                page.insert_text((45, 100), text, fontsize=14)
        return doc.tobytes()


def rasterize(data, password=None):
    fitz = pytest.importorskip('pymupdf')
    with fitz.open(stream=data, filetype='pdf') as src, fitz.open() as dst:
        for p in src:
            dst.new_page(width=p.rect.width, height=p.rect.height).insert_image(
                p.rect, pixmap=p.get_pixmap(dpi=300))
        kwargs = {} if not password else dict(encryption=fitz.PDF_ENCRYPT_AES_256,
                                               user_pw=password, owner_pw='owner-test')
        return dst.tobytes(deflate=True, **kwargs)


def engine_or_skip():
    try:
        ocr_reader._load_engine()
    except ocr_reader.OcrUnavailable as exc:
        pytest.skip(str(exc))


def test_native_does_not_load_optional_engine(monkeypatch):
    data = native_pdf(['Ordinary selectable PDF statement text'])
    monkeypatch.setattr(ocr_reader, '_load_engine', lambda: pytest.fail('OCR not needed'))
    ready = prepare_pdf(data)
    assert ready.content == data and ready.ocr_pages == ()


def test_mixed_pdf_selects_only_image_pages(monkeypatch):
    data = native_pdf(['Native page', '', 'Native page again'])
    calls = []
    def fake(data, password, pages, dpi):
        calls.append(pages)
        return b'searchable'
    monkeypatch.setattr(ocr_reader, '_make_searchable', fake)
    ready = prepare_pdf(data)
    assert ready.ocr_pages == (2,) and ready.content == b'searchable'
    assert calls == [(2,)]


def test_wrong_password_does_not_attempt_ocr(monkeypatch):
    data = rasterize(native_pdf(['Demo']), 'test-password')
    monkeypatch.setattr(ocr_reader, '_make_searchable', lambda *args: pytest.fail('Password must be checked first'))
    with pytest.raises(PdfPasswordError):
        prepare_pdf(data, 'wrong')
    with pytest.raises(PdfPasswordError):
        prepare_pdf(data)


def test_page_count_guard():
    with pytest.raises(OcrError, match='incomplete'):
        ocr_reader._check_page_labels('Page | of 11', 1, 6)
    ocr_reader._check_page_labels('Page 1 of 1', 1, 1)


def test_ocr_routes_to_selected_bank(monkeypatch):
    calls = []
    monkeypatch.setattr(statement_reader, 'prepare_pdf', lambda *args: PreparedPDF(b'ocr', None, (1,)))
    monkeypatch.setattr(statement_reader, 'extract_federal_text_from_pdf', lambda *args: tsv(DEBIT, CREDIT))
    actual = statement_reader.PARSERS['federal']
    monkeypatch.setitem(statement_reader.PARSERS, 'federal', lambda text: (calls.append(text), actual(text))[1])
    read = statement_reader.read_statement('federal', b'image')
    assert len(calls) == 1 and len(read.result.rows) == 2 and read.ocr_pages == (1,)


def test_reject_silent_dropped_rows():
    result = ParseResult(rows=statement_reader.PARSERS['sbi']('01/01/2026 01/01/2026 DEMO - 10.00 - 90.00').rows)
    with pytest.raises(OcrError, match='row count'):
        statement_reader._validate_ocr('sbi', '01/01/2026 01/01/2026 DEMO - 10.00 - 90.00\n02/01/2026 unreadable', result)


def test_reject_bad_balances():
    rows = statement_reader.PARSERS['sbi']('01/01/2026 01/01/2026 DEMO - 10.00 - 90.00\n02/01/2026 02/01/2026 DEMO - 10.00 - 50.00')
    with pytest.raises(OcrError, match='balance'):
        statement_reader._validate_ocr('sbi', '01/01/2026 row\n02/01/2026 row', rows)


def test_text_federal_regression():
    read = statement_reader.read_statement('federal', make_pdf())
    assert len(read.result.rows) == 3 and not read.result.errors and not read.ocr_pages


def federal_grid_pdf():
    pytest.importorskip('reportlab')
    from reportlab.pdfgen import canvas
    from reportlab.platypus import Table, TableStyle
    from reportlab.lib import colors
    out = io.BytesIO()
    c = canvas.Canvas(out, pagesize=(842, 595))
    rows = [
        ['Date','Value Date','Particulars','Tran Type','Tran ID','Cheque Details','Withdrawals','Deposits','Balance','DR/CR'],
        ['', '', 'Opening Balance', '', '', '', '', '', '100.00', 'Cr'],
        ['19-OCT-2026','19-OCT-2026','UPIOUT/123456789012/demo@bank/5814','TFR','123456','','20.00','','80.00','Cr'],
        ['20-OCT-2026','20-OCT-2026','UPI IN/123456789013/demo@bank/0000','TFR','123457','','','30.00','110.00','Cr'],
    ]
    table = Table(rows, colWidths=[80,80,240,52,55,65,70,60,60,40], rowHeights=30)
    table.setStyle(TableStyle([('GRID',(0,0),(-1,-1),.6,colors.black),('FONTNAME',(0,0),(-1,-1),'Helvetica'),('FONTSIZE',(0,0),(-1,-1),10)]))
    table.wrapOn(c, 842, 595)
    table.drawOn(c, 20, 400)
    c.save()
    return out.getvalue()


def test_real_ocr_federal_grid_and_password():
    engine_or_skip()
    read = statement_reader.read_statement('federal', rasterize(federal_grid_pdf(), 'secret'), 'secret')
    assert read.ocr_pages == (1,)
    assert [(r.amount, r.transaction_type, r.balance) for r in read.result.rows] == [
        (Decimal('20.00'), 'Expense', Decimal('80.00')),
        (Decimal('30.00'), 'Income', Decimal('110.00')),
    ]


def test_real_ocr_sbi_fixture():
    engine_or_skip()
    from pathlib import Path
    data = (Path(__file__).parent / 'fixtures' / 'sbi_sample.pdf').read_bytes()
    expected = statement_reader.read_statement('sbi', data).result.rows
    read = statement_reader.read_statement('sbi', rasterize(data))
    assert [(r.date, r.amount, r.transaction_type, r.balance) for r in read.result.rows] == [
        (r.date, r.amount, r.transaction_type, r.balance) for r in expected]


def test_real_ocr_canara_simple():
    engine_or_skip()
    fitz = pytest.importorskip('pymupdf')
    with fitz.open() as doc:
        page = doc.new_page(width=842, height=595)
        for i, line in enumerate([
            'Date Particulars Deposits Withdrawals Balance',
            'Opening Balance 100.00',
            '19-10-2026 UPI/DR/123456789012/DEMO 20.00 80.00',
            '20-10-2026 UPI/CR/123456789013/DEMO 30.00 110.00',
        ]):
            page.insert_text((35, 60 + 35*i), line, fontsize=15, fontname='cour')
        data = doc.tobytes()
    read = statement_reader.read_statement('canara', rasterize(data))
    assert [(r.amount, r.transaction_type) for r in read.result.rows] == [(Decimal('20.00'), 'Expense'), (Decimal('30.00'), 'Income')]


def test_real_ocr_canara_fixture():
    engine_or_skip()
    from pathlib import Path
    data = (Path(__file__).parent / 'fixtures' / 'canara_sample.pdf').read_bytes()
    expected = statement_reader.read_statement('canara', data).result.rows
    read = statement_reader.read_statement('canara', rasterize(data))
    assert [(r.date, r.amount, r.transaction_type, r.balance) for r in read.result.rows] == [
        (r.date, r.amount, r.transaction_type, r.balance) for r in expected]


def test_ocr_upload_preview_then_confirm(monkeypatch):
    pytest.importorskip('jwt')
    pytest.importorskip('httpx')
    monkeypatch.setenv('SECRET_KEY', 'test-only-secret-not-for-production')
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.api.routes import pdf_import
    from app.dependencies.auth import get_current_user
    from app.database.connection import get_db
    app = FastAPI()
    app.include_router(pdf_import.router)
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=1)
    app.dependency_overrides[get_db] = lambda: None
    parsed = statement_reader.PARSERS['federal'](tsv(DEBIT, CREDIT))
    monkeypatch.setattr(pdf_import, 'read_statement', lambda *args: statement_reader.StatementRead(parsed, (1,)))
    writes = []
    def save(db, rows, user_id, source):
        writes.append((rows, user_id, source))
        return dict(imported=len(rows), duplicates=0, merged_with_manual=0, needs_review=0)
    monkeypatch.setattr(pdf_import, 'save_parsed_rows', save)
    with TestClient(app) as client:
        def upload(content, **data):
            return client.post('/import/pdf', data={'bank': 'federal', **data},
                               files={'file': ('sample.pdf', b'%PDF-1.7\n' + content, 'application/pdf')})
        first = upload(b'sample')
        assert first.status_code == 200
        preview = first.json()
        assert preview['confirmation_required'] and preview['imported'] == 0 and not writes
        token = preview['ocr_preview_token']
        changed = upload(b'changed', ocr_preview_token=token)
        assert changed.json()['confirmation_required'] and not writes
        confirmed = upload(b'sample', ocr_preview_token=token)
        assert confirmed.status_code == 200 and confirmed.json()['imported'] == 2
        assert len(writes) == 1
