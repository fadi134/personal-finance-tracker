from sqlalchemy.orm import Session

from app.models.category_correction import CategoryCorrection
from app.services.correction_logic import build_correction, summarize_corrections


def log_correction(db: Session, user_id: int, transaction, new_category: str, via: str) -> bool:
    """Adds a log record for this change. Call BEFORE changing the transaction. The caller
    commits. Returns False when there was nothing new to record."""
    data = build_correction(transaction, new_category, via)
    if data is None:
        return False
    db.add(CategoryCorrection(user_id=user_id, **data))
    return True


def get_corrections(db: Session, user_id: int, limit: int = 100, offset: int = 0):
    return (
        db.query(CategoryCorrection)
        .filter(CategoryCorrection.user_id == user_id)
        .order_by(CategoryCorrection.id.desc())
        .limit(limit)
        .offset(offset)
        .all()
    )


def get_corrections_summary(db: Session, user_id: int) -> dict:
    rows = db.query(CategoryCorrection).filter(CategoryCorrection.user_id == user_id).all()
    return summarize_corrections(rows)
