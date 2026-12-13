from decimal import Decimal

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models.transaction import Transaction
from app.services.correction_logic import YOU_SET_THIS
from app.services.correction_service import log_correction
from app.services.merchant_memory_service import remember_category
from app.services.spot_check_logic import check_confirm, pick_spot_check


def get_spot_check(db: Session, user_id: int, n: int, seed=None, source=None) -> list:
    rows = (
        db.query(Transaction)
        .filter(
            Transaction.user_id == user_id,
            or_(Transaction.category_source.is_(None), Transaction.category_source != "user"),
        )
        .all()
    )
    return pick_spot_check(rows, n, seed, source)


def confirm_spot_check(db: Session, user_id: int, transaction_ids) -> dict:
    """Confirms each listed row with ITS OWN current category: 'yes, that was right'.
    Wrong ones are changed with PUT /transactions/{id} instead."""
    ids = list(dict.fromkeys(transaction_ids))
    found = (
        db.query(Transaction)
        .filter(Transaction.user_id == user_id, Transaction.id.in_(ids))
        .all()
    )
    to_confirm, skipped = check_confirm(found, ids)

    for t in to_confirm:
        log_correction(db, user_id, t, t.category, "spot_check")      # before the row changes
        t.category_source = "user"
        t.confidence = Decimal("1.000")
        t.category_reason = YOU_SET_THIS
        remember_category(db, user_id, t)

    db.commit()
    return {"confirmed": len(to_confirm), "skipped": skipped}
