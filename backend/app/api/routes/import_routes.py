from fastapi import APIRouter, UploadFile, File
from app.services import import_service
from fastapi import Depends
from sqlalchemy.orm import Session
from app.dependencies.auth import get_current_user
from app.models.user import User
from app.database.connection import get_db

router = APIRouter(
    prefix="/import",
    tags=["Import"],
)


@router.post("/csv")
async def upload_csv(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    data = import_service.read_csv(file)

    errors = import_service.validate_csv(data)

    if errors:
        return {
        "status": "failed",
        "errors": errors
    }

    summary = import_service.import_transactions(
    db,
    data,
    current_user.id,
    )

    return {
    "status": "success",
    "filename": file.filename,
    "summary": summary,
    }