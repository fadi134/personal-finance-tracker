from dataclasses import asdict
import hashlib
import json

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.dependencies.auth import get_current_user
from app.models.user import User
from app.parsers.federal_parser import FederalPdfError
from app.parsers.ocr_reader import OcrError, OcrUnavailable
from app.parsers.statement_reader import read_statement
from app.parsers.pdf_reader import PdfPasswordError
from app.parsers.registry import PARSERS
from app.services.statement_import_service import save_parsed_rows
from app.utils.logger import logger

MAX_PDF_BYTES = 10 * 1024 * 1024

router = APIRouter(
    prefix="/import",
    tags=["PDF Import"],
)


# plain "def" (not "async def"): the work below blocks, so FastAPI runs it in a thread
@router.post("/pdf")
def import_pdf(
    bank: str = Form(...),
    password: str | None = Form(None),
    file: UploadFile = File(...),
    ocr_preview_token: str | None = Form(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    bank_key = bank.strip().lower()
    parser = PARSERS.get(bank_key)
    if parser is None:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported bank. Supported: {', '.join(sorted(PARSERS))}.",
        )

    if not (file.filename or "").lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Please upload a PDF file.")

    pdf_bytes = file.file.read(MAX_PDF_BYTES + 1)
    if len(pdf_bytes) > MAX_PDF_BYTES:
        raise HTTPException(status_code=413, detail="PDF is larger than 10 MB.")

    try:
        read = read_statement(bank_key, pdf_bytes, password or None)
    except PdfPasswordError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except OcrUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except (FederalPdfError, OcrError) as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except Exception:
        logger.exception("Could not read uploaded PDF")
        raise HTTPException(status_code=400, detail="Could not read this PDF.")

    result = read.result

    if bank_key == "federal" and result.errors:
        raise HTTPException(
            status_code=422,
            detail={
                "message": "Federal Bank statement failed validation. Nothing was imported.",
                "errors": result.errors[:20],
                "total_errors": len(result.errors),
            },
        )

    if not result.rows:
        raise HTTPException(
            status_code=422,
            detail={
                "message": "No transactions found. Check that the selected bank matches the statement.",
                "warnings": result.warnings[:20],
            },
        )

    extraction_method = "ocr" if read.ocr_pages else "text"
    if read.ocr_pages:
        # Preview is read-only. Bind confirmation to this user, bank, file, and
        # exact parsed values. A second request re-extracts rather than storing
        # a decrypted financial document or the PDF password on the server.
        preview_rows = [asdict(row) for row in result.rows]
        payload = json.dumps([current_user.id, bank_key, hashlib.sha256(pdf_bytes).hexdigest(),
                              preview_rows], default=str, sort_keys=True)
        token = hashlib.sha256(payload.encode()).hexdigest()
        if ocr_preview_token != token:
            return {
                "message": "Verify every OCR transaction against the original statement, then confirm.",
                "bank": bank_key,
                "extraction_method": extraction_method,
                "ocr_pages": list(read.ocr_pages),
                "confirmation_required": True,
                "ocr_preview_token": token,
                "parsed": len(result.rows),
                "imported": 0,
                "transactions": json.loads(json.dumps(preview_rows, default=str)),
                "warnings": result.warnings[:20],
            }
    elif ocr_preview_token:
        raise HTTPException(status_code=409, detail="OCR preview no longer matches this file.")

    summary = save_parsed_rows(db, result.rows, current_user.id, source="PDF")

    return {
        "message": "PDF import completed.",
        "bank": bank.strip().lower(),
        "extraction_method": extraction_method,
        "ocr_pages": list(read.ocr_pages),
        "confirmation_required": False,
        "parsed": len(result.rows),
        "imported": summary["imported"],
        "skipped_duplicates": summary["duplicates"],
        "merged_with_manual": summary["merged_with_manual"],
        "needs_review": summary["needs_review"],
        "warnings": result.warnings[:20],
    }
