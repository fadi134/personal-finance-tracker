"""Canara OCR retries must re-read pixels and retain all safety checks."""
from pathlib import Path
from decimal import Decimal

import pytest

from app.parsers import statement_reader
from app.parsers.ocr_reader import OcrError, PreparedPDF
from test_ocr_reader import engine_or_skip, rasterize


BAD = ('17-09-2026 UPI/DR/123456789012/DEMO 50.00 8417.12\n'
       '17-09-2026 UPI/DR/123456789013/DEMO 90.00 8367.12\n')
GOOD = BAD.replace('90.00 8367.12', '50.00 8367.12')


def stub_ocr(monkeypatch, *, recover):
    attempts = []

    def prepare(data, password, *, dpi=300, psm=6):
        attempts.append((dpi, psm))
        return PreparedPDF((GOOD if recover and psm == 3 else BAD).encode(), None, (1,))

    monkeypatch.setattr(statement_reader, 'prepare_pdf', prepare)
    monkeypatch.setattr(statement_reader, 'extract_text_from_pdf', lambda data, password: data.decode())
    return attempts


def test_canara_changes_segmentation_after_two_failed_reads(monkeypatch):
    attempts = stub_ocr(monkeypatch, recover=True)
    read = statement_reader.read_statement('canara', b'scan')
    assert attempts == [(300, 6), (400, 6), (300, 3)]
    assert [r.amount for r in read.result.rows] == [Decimal('50.00'), Decimal('50.00')]
    assert read.ocr_pages == (1,)


def test_canara_rejects_after_all_attempts_fail(monkeypatch):
    attempts = stub_ocr(monkeypatch, recover=False)
    with pytest.raises(OcrError, match='balance'):
        statement_reader.read_statement('canara', b'scan')
    assert attempts == [(300, 6), (400, 6), (300, 3), (400, 3)]


def test_canara_alternative_segmentation_real_fixture(monkeypatch):
    engine_or_skip()
    data = (Path(__file__).parent / 'fixtures' / 'canara_sample.pdf').read_bytes()
    native = statement_reader.read_statement('canara', data).result.rows
    scan = rasterize(data)
    original = statement_reader.prepare_pdf
    calls = []

    def prepare(data, password, *, dpi=300, psm=6):
        calls.append((dpi, psm))
        if psm == 6:
            # Model the two failed reads reported on Windows, without depending
            # on a particular Tesseract build making the same mistake locally.
            return PreparedPDF(b'bad-read', None, (1,))
        return original(data, password, dpi=dpi, psm=psm)

    original_extract = statement_reader.extract_text_from_pdf
    monkeypatch.setattr(statement_reader, 'prepare_pdf', prepare)
    monkeypatch.setattr(statement_reader, 'extract_text_from_pdf',
                        lambda data, password: BAD if data == b'bad-read' else original_extract(data, password))
    read = statement_reader.read_statement('canara', scan)
    assert calls[:3] == [(300, 6), (400, 6), (300, 3)]
    assert [(r.date, r.amount, r.transaction_type, r.balance) for r in read.result.rows] == [
        (r.date, r.amount, r.transaction_type, r.balance) for r in native]
