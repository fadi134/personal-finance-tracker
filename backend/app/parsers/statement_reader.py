"""Choose extraction mode and call the existing bank parser, without database writes."""
import csv
import io
import re
from dataclasses import dataclass

from app.parsers.base import ParseResult, check_balances
from app.parsers.federal_parser import FederalPdfError, extract_federal_text_from_pdf
from app.parsers.ocr_reader import prepare_pdf, OcrError
from app.parsers.pdf_reader import extract_text_from_pdf
from app.parsers.registry import PARSERS


@dataclass(frozen=True)
class StatementRead:
    result: ParseResult
    ocr_pages: tuple[int, ...]


# Only remove isolated line artifacts at known structural boundaries, never
# substitute characters inside dates, amounts, payee names, or references.
_SBI_DATES = re.compile(r'^(\d{2}/\d{2}/\d{4})\s+[|=]+\s+(\d{2}/\d{2}/\d{4})')
_SBI_AFTER_DATES = re.compile(r'^(\d{2}/\d{2}/\d{4}\s+\d{2}/\d{2}/\d{4})\s+[|=~]+\s+')
_CANDIDATE = {
    'sbi': re.compile(r'^\s*[|]?\s*\d{2}/\d{2}/\d{4}'),
    'canara': re.compile(r'^\s*[|]?\s*\d{2}-\d{2}-\d{4}'),
}


def _ocr_layout_cleanup(bank, text):
    if bank == 'federal':
        out = io.StringIO()
        writer = csv.writer(out, delimiter='\t', lineterminator='\n')
        for cells in csv.reader(io.StringIO(text), delimiter='\t'):
            if len(cells) == 10 and [c.strip(' |').lower() for c in cells[:3]] == ['date', 'value date', 'particulars']:
                cells[:3] = ['Date', 'Value Date', 'Particulars']
            elif len(cells) == 10:
                # Raster table edges can survive as an isolated glyph at the
                # margin of a cell. Strip only if the date itself is complete.
                for index in (0, 1):
                    cells[index] = re.sub(r'^\s*[|—]+\s*(\d{2}-[A-Za-z]{3}-\d{4})\s*$', r'\1', cells[index])
                    cells[index] = re.sub(r'^(\d{2}-[A-Za-z]{3}-\d{4})\s+[|—]+\s*$', r'\1', cells[index])
                cells[2] = re.sub(r'^\s*\|\s+(?=UPI)', '', cells[2], flags=re.I)
            writer.writerow(cells)
        return out.getvalue()
    if bank == 'sbi':
        return '\n'.join(_SBI_AFTER_DATES.sub(r'\1 ', _SBI_DATES.sub(r'\1 \2', line.strip()))
                         for line in text.splitlines())
    if bank == 'canara':
        return re.sub(r'(?im)^\s*\|\s*(date\s+particulars)', r'\1', text)
    return text


def read_statement(bank, pdf_bytes, password=None):
    prepared = prepare_pdf(pdf_bytes, password)
    try:
        return _parse_prepared(bank, prepared)
    except (OcrError, FederalPdfError) as exc:
        if not prepared.ocr_pages:
            raise
        last_error = exc

    # A different resolution can still reproduce the same recognition error.
    # Canara's multi-line particulars and separated numeric columns also benefit
    # from automatic page segmentation (PSM 3) instead of a single text block.
    # Only re-recognize pixels: never infer a replacement amount from balances.
    attempts = [(400, 6)]
    if bank == 'canara':
        attempts.extend([(300, 3), (400, 3)])
    for dpi, psm in attempts:
        # Keep preparation outside the catch: password, missing pages, resource
        # limits and OCR engine failures must not be treated as parse retries.
        options = {'dpi': dpi}
        if psm != 6:
            options['psm'] = psm
        prepared = prepare_pdf(pdf_bytes, password, **options)
        try:
            return _parse_prepared(bank, prepared)
        except (OcrError, FederalPdfError) as exc:
            last_error = exc
    raise last_error


def _parse_prepared(bank, prepared):
    extractor = extract_federal_text_from_pdf if bank == 'federal' else extract_text_from_pdf
    text = extractor(prepared.content, prepared.password)
    if prepared.ocr_pages:
        text = _ocr_layout_cleanup(bank, text)
    result = PARSERS[bank](text)
    if prepared.ocr_pages:
        _validate_ocr(bank, text, result)
    return StatementRead(result, prepared.ocr_pages)


def _validate_ocr(bank, text, result):
    """Reject known unsafe OCR output; preview remains necessary even if it passes."""
    if not result.rows:
        raise OcrError('OCR found no valid transactions. Upload a clearer, complete statement.')
    if result.errors:
        raise OcrError(f'OCR parsing failed for {len(result.errors)} row(s). Nothing was imported. Upload a clearer, complete statement.')
    pattern = _CANDIDATE.get(bank)
    if pattern is not None:
        candidates = sum(bool(pattern.match(line)) for line in text.splitlines())
        if candidates != len(result.rows):
            raise OcrError('OCR transaction row count did not match parsed rows. Nothing was imported.')
    if any(r.amount <= 0 or r.balance is None or r.transaction_type not in ('Income', 'Expense') for r in result.rows):
        raise OcrError('OCR returned an invalid amount, direction or balance. Nothing was imported.')
    if check_balances(result.rows):
        raise OcrError('OCR running balance reconciliation failed. Nothing was imported.')
    if any('could not tell' in warning.lower() or 'assumed expense' in warning.lower()
           or 'disagrees' in warning.lower() or 'text says' in warning.lower()
           or 'could not read' in warning.lower() or 'invalid date' in warning.lower()
           or 'balance does not follow' in warning.lower() for warning in result.warnings):
        raise OcrError('OCR contains ambiguous or unreadable transaction data. Nothing was imported.')
