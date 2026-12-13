import io

import pdfplumber
from pdfminer.pdfdocument import PDFPasswordIncorrect
from pdfplumber.utils.exceptions import PdfminerException


class PdfPasswordError(Exception):
    """The PDF is encrypted and the password is missing or wrong."""


def extract_text_from_pdf(pdf_bytes, password=None):
    text = ""

    try:
        with pdfplumber.open(io.BytesIO(pdf_bytes), password=password) as pdf:
            for page in pdf.pages:
                page_text = page.extract_text()

                if page_text:
                    text += page_text + "\n"

    except (PDFPasswordIncorrect, PdfminerException) as exc:
        # pdfplumber wraps pdfminer's password error inside PdfminerException
        wrapped = [exc] + list(exc.args)
        if any(isinstance(item, PDFPasswordIncorrect) for item in wrapped):
            raise PdfPasswordError(
                "PDF is password protected, or the password is wrong."
            ) from exc
        raise

    return text


def extract_tables_from_pdf(pdf_bytes):
    tables = []

    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        for page in pdf.pages:
            extracted_tables = page.extract_tables()

            if extracted_tables:
                tables.extend(extracted_tables)

    return tables
