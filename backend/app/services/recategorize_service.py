from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models.transaction import Transaction
from app.services.categorization_service import Categorizer
from app.services.recategorize_logic import recategorize


def recategorize_unconfirmed(db: Session, user_id: int, apply: bool = False) -> dict:
    rows = (
        db.query(Transaction)
        .filter(
            Transaction.user_id == user_id,
            or_(Transaction.category_source.is_(None), Transaction.category_source != "user"),
        )
        .all()
    )
    summary = recategorize(rows, Categorizer.for_user(db, user_id), apply=apply)
    if apply:
        db.commit()
    return summary
