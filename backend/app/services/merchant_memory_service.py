from decimal import Decimal

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models.merchant_memory import MerchantMemory
from app.models.transaction import Transaction
from app.parsers.base import make_payee_key
from app.services.memory_logic import propagate_category, propagation_targets


def remember_category(db: Session, user_id: int, transaction) -> None:
    """Saves 'this payee -> this category' for this user. The caller commits."""
    key = make_payee_key(transaction.payee)
    if not key or not transaction.category:
        return

    memory = (
        db.query(MerchantMemory)
        .filter(
            MerchantMemory.user_id == user_id,
            MerchantMemory.payee_key == key,
            MerchantMemory.direction == transaction.transaction_type,
        )
        .first()
    )

    if memory is None:
        db.add(
            MerchantMemory(
                user_id=user_id,
                payee_key=key,
                direction=transaction.transaction_type,
                category=transaction.category,
                times_confirmed=1,
            )
        )
    elif memory.category == transaction.category:
        memory.times_confirmed = (memory.times_confirmed or 0) + 1
    else:
        memory.category = transaction.category
        memory.times_confirmed = 1


def similar_candidates(db: Session, user_id: int, transaction_id: int, direction: str):
    return (
        db.query(Transaction)
        .filter(
            Transaction.user_id == user_id,
            Transaction.id != transaction_id,
            Transaction.transaction_type == direction,
            Transaction.payee.isnot(None),
            or_(Transaction.category_source.is_(None), Transaction.category_source != "user"),
        )
        .all()
    )


def preview_similar(db: Session, user_id: int, transaction_id: int, payee,
                    direction: str, category: str) -> list[int]:
    """Return IDs without changing any rows or memory."""
    key = make_payee_key(payee)
    if not key or not category:
        return []
    candidates = similar_candidates(db, user_id, transaction_id, direction)
    return sorted(t.id for t in propagation_targets(candidates, key, category))


def apply_to_similar(db: Session, user_id: int, transaction) -> int:
    """Apply the existing payee propagation policy. The caller commits."""
    key = make_payee_key(transaction.payee)
    if not key or not transaction.category:
        return 0
    candidates = similar_candidates(db, user_id, transaction.id, transaction.transaction_type)
    return propagate_category(candidates, key, transaction.category)
