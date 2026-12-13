"""Shared, local OCR fallback. No bank-specific transaction interpretation here."""
from dataclasses import dataclass
import io
import re
from threading import BoundedSemaphore

import pdfplumber
from pdfminer.pdfdocument import PDFPasswordIncorrect
from pdfplumber.utils.exceptions import PdfminerException

from app.parsers.pdf_reader import PdfPasswordError


class OcrError(ValueError):
    """OCR cannot safely extract this document."""


class OcrUnavailable(OcrError):
    """Optional OCR dependencies are missing."""


@dataclass(frozen=True)
class PreparedPDF:
    content: bytes
    password: str | None
    ocr_pages: tuple[int, ...] = ()


MAX_OCR_PAGES = 30
MAX_PIXELS = 18_000_000
DPI = 300
# Limit expensive OCR work per server process.
_OCR_SLOT = BoundedSemaphore(1)
_PAGE_LABEL = re.compile(r"\bPage\s+([0-9Il|]+)\s*of\s*([0-9Il|]+)(?![A-Za-z0-9])", re.I)


def _requires_ocr(page):
    text = page.extract_text() or ""
    if not text.strip():
        return True
    # A small selectable caption can coexist with a scanned statement image.
    area = page.width * page.height
    return len(text.strip()) < 40 and any(
        abs((im['x1'] - im['x0']) * (im['bottom'] - im['top'])) > area * 0.5
        for im in page.images
    )


def prepare_pdf(pdf_bytes: bytes, password: str | None = None, *, dpi: int = DPI, psm: int = 6) -> PreparedPDF:
    """Keep native PDF pages unchanged; add searchable layers to scanned pages.

    Bank extractors get a normal PDF, including table rulings reconstructed from
    raster pages. No OCR installation is needed for ordinary text-based PDFs.
    """
    try:
        with pdfplumber.open(io.BytesIO(pdf_bytes), password=password) as pdf:
            pages = tuple(i for i, page in enumerate(pdf.pages, 1) if _requires_ocr(page))
            count = len(pdf.pages)
    except (PDFPasswordIncorrect, PdfminerException) as exc:
        if any(isinstance(item, PDFPasswordIncorrect) for item in [exc, *exc.args]):
            raise PdfPasswordError("PDF is password protected, or the password is wrong.") from exc
        raise
    if not pages:
        return PreparedPDF(pdf_bytes, password)
    if count > MAX_OCR_PAGES:
        raise OcrError(f"OCR accepts at most {MAX_OCR_PAGES} PDF pages per upload.")
    if not _OCR_SLOT.acquire(blocking=False):
        raise OcrUnavailable("OCR is busy. Try again after the current upload finishes.")
    try:
        content = (_make_searchable(pdf_bytes, password, pages, dpi) if psm == 6
                   else _make_searchable(pdf_bytes, password, pages, dpi, psm=psm))
        return PreparedPDF(content, None, pages)
    finally:
        _OCR_SLOT.release()


def _load_engine():
    try:
        import pymupdf as fitz
        import cv2
        import numpy as np
        import pytesseract
        from PIL import Image
    except ImportError as exc:
        raise OcrUnavailable("Install the optional OCR packages from requirements-ocr.txt.") from exc
    try:
        # Windows users can configure the installed executable via environment variable.
        import os
        os.environ.setdefault('OMP_THREAD_LIMIT', '1')
        pytesseract.pytesseract.tesseract_cmd = os.environ.get('TESSERACT_CMD', 'tesseract')
        pytesseract.get_tesseract_version()
    except (pytesseract.TesseractNotFoundError, OSError) as exc:
        raise OcrUnavailable("Install Tesseract OCR and add it to PATH or set TESSERACT_CMD.") from exc
    return fitz, cv2, np, pytesseract, Image


def _table_lines(gray, cv2, np):
    """Find long thin horizontal/vertical rules. Return cleaned image + pixel lines.

    Rebuilding the rules as PDF vectors lets pdfplumber recover empty cells,
    especially the separate withdrawal and deposit columns in Federal Bank.
    """
    h, w = gray.shape
    ink = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)[1]
    mask = np.zeros_like(gray)
    lines = []
    for horizontal in (True, False):
        minimum = max(40, int((w if horizontal else h) * 0.055))
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT,
                                          (minimum, 1) if horizontal else (1, minimum))
        opened = cv2.morphologyEx(ink, cv2.MORPH_OPEN, kernel)
        contours, _ = cv2.findContours(opened, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for contour in contours:
            x, y, width, height = cv2.boundingRect(contour)
            length, thickness = (width, height) if horizontal else (height, width)
            if length < minimum or thickness > max(12, length * 0.035):
                continue
            # Do not erase thick logos / solid blocks.
            if horizontal:
                lines.append((x, y + height / 2, x + width, y + height / 2))
            else:
                lines.append((x + width / 2, y, x + width / 2, y + height))
            mask[y:y + height, x:x + width] |= opened[y:y + height, x:x + width]
    cleaned = gray.copy()
    mask = cv2.dilate(mask, np.ones((3, 3), dtype=np.uint8))
    cleaned[mask > 0] = 255
    return cleaned, lines


def _make_searchable(pdf_bytes, password, pages, dpi, *, psm=6):
    fitz, cv2, np, pytesseract, Image = _load_engine()
    with fitz.open(stream=pdf_bytes, filetype='pdf') as original, fitz.open() as output:
        if original.needs_pass and not original.authenticate(password or ''):
            raise PdfPasswordError("PDF is password protected, or the password is wrong.")
        for i, page in enumerate(original, 1):
            if i not in pages:
                output.insert_pdf(original, from_page=i - 1, to_page=i - 1)
                continue
            scale = dpi / 72
            if page.rect.width * page.rect.height * scale**2 > MAX_PIXELS:
                raise OcrError(f"Page {i} is too large for OCR.")
            pix = page.get_pixmap(dpi=dpi, colorspace=fitz.csGRAY, alpha=False)
            gray = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width)
            cleaned, lines = _table_lines(gray, cv2, np)
            try:
                # Dense tables can confuse page-level OCR of the footer. Read the
                # bottom-right page label separately as a completeness check.
                footer = Image.fromarray(gray[int(pix.height * .957):int(pix.height * .994),
                                             int(pix.width * .86):])
                footer_text = pytesseract.image_to_string(
                    footer, lang='eng', config='--psm 7', timeout=10,
                )
                _check_page_labels(footer_text, i, len(original))
                data = pytesseract.image_to_pdf_or_hocr(
                    Image.fromarray(cleaned), extension='pdf', lang='eng',
                    config=f'--dpi {dpi} --psm {psm}', timeout=45,
                )
            except (pytesseract.TesseractError, RuntimeError) as exc:
                raise OcrError(f"OCR failed or timed out on page {i}.") from exc
            with fitz.open(stream=data, filetype='pdf') as searchable:
                if len(searchable) != 1 or not searchable[0].get_text().strip():
                    raise OcrError(f"OCR could not recognize text on page {i}.")
                output.insert_pdf(searchable)
            target = output[-1]
            sx, sy = target.rect.width / pix.width, target.rect.height / pix.height
            for x0, y0, x1, y1 in lines:
                target.draw_line((x0 * sx, y0 * sy), (x1 * sx, y1 * sy), width=0.4)
            # If the statement declares a larger page count, do not allow a partial import.
            _check_page_labels(target.get_text(), i, len(original))
        return output.tobytes(garbage=4, deflate=True)


def _check_page_labels(text, page, count):
    for match in _PAGE_LABEL.finditer(text):
        # Only page-number metadata: OCR often prints the digit 1 as a bar.
        # Never apply this substitution to amounts, dates or transaction IDs.
        number, total = (int(re.sub(r'[Il|]', '1', value, flags=re.I))
                         for value in match.groups())
        if total != count or number != page:
            raise OcrError("Statement page numbers are incomplete or out of order. Upload the complete statement.")
