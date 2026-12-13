from decimal import Decimal

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models.transaction import Transaction
from app.parsers.base import make_payee_key
from app.services.categorization_service import REVIEW_BELOW
from app.services.correction_logic import YOU_SET_THIS
from app.services.correction_service import log_correction
from app.services.merchant_memory_service import apply_to_similar, remember_category
from app.services.review_logic import build_review_view, check_group, summarize_categorization


def needs_review_filter():
    """A missing confidence is not a confident answer; NULL sources are not confirmations."""
    return (
        or_(Transaction.category_source.is_(None), Transaction.category_source != "user"),
        or_(Transaction.confidence.is_(None), Transaction.confidence < Decimal(str(REVIEW_BELOW))),
    )


def _needs_review_rows(db: Session, user_id: int):
    # same rule as get_transactions(needs_review=True)
    return (
        db.query(Transaction)
        .filter(
            Transaction.user_id == user_id,
            *needs_review_filter(),
        )
        .all()
    )


def get_review_groups(db: Session, user_id: int, sort: str = "count") -> dict:
    return build_review_view(_needs_review_rows(db, user_id), sort)


def get_categorization_report(db: Session, user_id: int) -> dict:
    rows = db.query(Transaction).filter(Transaction.user_id == user_id).all()
    return summarize_categorization(rows)


def apply_group(db: Session, user_id: int, transaction_ids, category: str) -> dict:
    """Gives every listed transaction this category as YOUR answer, and remembers it for each
    payee spelling in the group. Other unconfirmed transactions with exactly the same payee are
    confirmed too, as with a single update, so sending even one id of a group clears that payee.
    Raises LookupError / ValueError (see check_group)."""
    ids = list(dict.fromkeys(transaction_ids))
    found = (
        db.query(Transaction)
        .filter(Transaction.user_id == user_id, Transaction.id.in_(ids))
        .all()
    )
    to_update, skipped = check_group(found, ids, category)

    remembered = {}                                  # payee key -> one of its transactions
    for t in to_update:
        log_correction(db, user_id, t, category, "group")      # before the row changes
        t.category = category
        t.category_source = "user"
        t.confidence = Decimal("1.000")
        t.category_reason = YOU_SET_THIS
        key = make_payee_key(t.payee)
        if key and key not in remembered:
            remember_category(db, user_id, t)
            remembered[key] = t

    # after ALL listed rows are marked as yours, so they are not counted a second time
    also_updated = sum(apply_to_similar(db, user_id, t) for t in remembered.values())

    db.commit()
    return {
        "updated": len(to_update),
        "skipped": skipped,
        "remembered": len(remembered),
        "also_updated": also_updated,
    }
