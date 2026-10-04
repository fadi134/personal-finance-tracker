from fastapi import APIRouter, UploadFile, File, Form
from sqlalchemy.orm import Session
from fastapi import Depends
from app.dependencies.auth import get_current_user
from app.models.user import User
from app.services.merchant_service import lookup_merchant
from app.database.connection import get_db
from app.services.transaction_service import (
    create_transaction,
    transaction_exists,
)
from app.parsers.pdf_reader import extract_text_from_pdf
from app.parsers.canara_parser import parse_canara_statement

router = APIRouter(
    prefix="/import",
    tags=["PDF Import"]
)


@router.post("/pdf")
async def import_pdf(
    bank: str = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):

    pdf_bytes = await file.read()

    text = extract_text_from_pdf(pdf_bytes)

    transactions = parse_canara_statement(text)
    saved_transactions = 0
    skipped_transactions = 0
    for transaction in transactions:

        merchant = lookup_merchant(transaction.description, db)

        if merchant:
            transaction.category = merchant.category
        else:
            transaction.category = "Others"

        if transaction_exists(db, transaction, current_user.id):
            skipped_transactions += 1
            continue

        create_transaction(db, transaction, current_user.id)
        saved_transactions += 1
    return {
    "message": "PDF import completed.",
    "imported": saved_transactions,
    "skipped_duplicates": skipped_transactions
}