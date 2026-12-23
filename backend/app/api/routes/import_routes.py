from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.dependencies.auth import get_current_user
from app.models.user import User
from app.parsers.csv_parser import parse_csv
from app.services.statement_import_service import ImportBusyError, save_parsed_rows

MAX_CSV_BYTES = 5 * 1024 * 1024

router = APIRouter(
    prefix="/import",
    tags=["Import"],
)


# plain "def": the work below blocks, so FastAPI runs it in a thread
@router.post("/csv")
def upload_csv(
    skip_invalid: bool = False,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not (file.filename or "").lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="Please upload a .csv file.")

    data = file.file.read(MAX_CSV_BYTES + 1)
    if len(data) > MAX_CSV_BYTES:
        raise HTTPException(status_code=413, detail="CSV is larger than 5 MB.")

    result = parse_csv(data)

    if result.errors and not skip_invalid:
        raise HTTPException(
            status_code=422,
            detail={
                "message": "Nothing was imported. Fix these rows, or send skip_invalid=true to import the rest.",
                "errors": result.errors[:50],
                "total_errors": len(result.errors),
            },
        )

    if not result.rows:
        raise HTTPException(
            status_code=422,
            detail={"message": "No transactions found in the file.", "errors": result.errors[:50]},
        )

    try:
        summary = save_parsed_rows(db, result.rows, current_user.id, source="CSV")
    except ImportBusyError as exc:
        raise HTTPException(status_code=503, detail=str(exc), headers={"Retry-After": "1"}) from exc

    skipped_invalid = len(result.errors)

    return {
        "status": "success",
        "filename": file.filename,
        "summary": {
            "total_rows": len(result.rows) + skipped_invalid,
            "imported": summary["imported"],
            "duplicates": summary["duplicates"],
            "merged_with_manual": summary["merged_with_manual"],
            "failed": skipped_invalid,
        },
        "needs_review": summary["needs_review"],
        "warnings": result.warnings[:20],
        "errors": result.errors[:50],
    }
