from datetime import date, timedelta
from decimal import Decimal
from typing import Optional

from sqlalchemy.orm import Session

from app.constants.categories import check_category_direction
from app.models.transaction import Transaction
from app.schemas.transaction import (
    TransactionCreate,
    TransactionUpdate,
)
from app.services.categorization_service import Categorizer
from app.services.review_service import needs_review_filter
from app.services.correction_logic import YOU_SET_THIS
from app.services.correction_service import log_correction
from app.services.manual_match_logic import WINDOW_DAYS, find_possible_duplicate
from app.services.merchant_memory_service import apply_to_similar, remember_category, preview_similar
from app.parsers.base import make_payee_key
from app.utils.logger import logger


def transaction_exists(
    db,
    transaction,
    user_id: int
):

    return (
        db.query(Transaction)
        .filter(
            Transaction.user_id == user_id,
            Transaction.date == transaction.date,
            Transaction.description == transaction.description,
            Transaction.amount == transaction.amount,
        )
    .first()
)

def create_transaction(
    db: Session,
    transaction: TransactionCreate,
    user_id: int
):
    # the same categorizer as imports; with no payee there is no memory, only rules/dictionary
    prediction = suggest_category(db, user_id, transaction.description, transaction.transaction_type)

    if transaction.category:                      # the user chose it
        category, category_source, confidence = transaction.category, "user", Decimal("1.000")
        reason = YOU_SET_THIS
    else:
        category, category_source = prediction.category, prediction.source
        confidence = Decimal(str(round(prediction.confidence, 3)))
        reason = prediction.reason

    db_transaction = Transaction(
        user_id=user_id,
        date=transaction.date,
        description=transaction.description,
        amount=transaction.amount,
        transaction_type=transaction.transaction_type,
        category=category,
        category_source=category_source,
        category_reason=reason,
        confidence=confidence,
        predicted_category=prediction.category,
        predicted_source=prediction.source,
        predicted_confidence=Decimal(str(round(prediction.confidence, 3))),
        source=transaction.source,
        notes=transaction.notes,
    )

    db.add(db_transaction)
    db.commit()
    db.refresh(db_transaction)
    logger.info(f"Transaction created successfully. ID={db_transaction.id}")

    # an imported transaction with the same amount, direction and date may already cover this one
    margin = timedelta(days=WINDOW_DAYS)
    nearby = (
        db.query(Transaction)
        .filter(
            Transaction.user_id == user_id,
            Transaction.id != db_transaction.id,
            Transaction.transaction_type == db_transaction.transaction_type,
            Transaction.amount == db_transaction.amount,
            Transaction.date >= db_transaction.date - margin,
            Transaction.date <= db_transaction.date + margin,
        )
        .all()
    )
    twin = find_possible_duplicate(
        nearby, db_transaction.date, db_transaction.amount, db_transaction.transaction_type
    )
    db_transaction.possible_duplicate_of = twin.id if twin else None

    return db_transaction

def get_transactions(
    db: Session,
    user_id: int,
    limit: int = 200,
    offset: int = 0,
    needs_review: bool = False,
    category: Optional[str] = None,
    transaction_type: Optional[str] = None,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    category_source: Optional[str] = None,
):
    query = db.query(Transaction).filter(Transaction.user_id == user_id)

    if needs_review:
        # guesses and defaults the user has not confirmed yet
        query = query.filter(
            *needs_review_filter(),
        )
    if category:
        query = query.filter(Transaction.category == category)
    if category_source:
        query = query.filter(Transaction.category_source == category_source)
    if transaction_type:
        query = query.filter(Transaction.transaction_type == transaction_type)
    if date_from:
        query = query.filter(Transaction.date >= date_from)
    if date_to:
        query = query.filter(Transaction.date <= date_to)

    return (
        query.order_by(Transaction.date.desc(), Transaction.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )


def get_transaction(
    db: Session,
    transaction_id: int,
    user_id: int
):
    return (
    db.query(Transaction)
    .filter(
        Transaction.id == transaction_id,
        Transaction.user_id == user_id
    )
    .first()
)


def suggest_category(db: Session, user_id: int, description: str, transaction_type: str):
    """Same prediction as manual creation, with no writes or duplicate checks."""
    return Categorizer.for_user(db, user_id).categorize(description, None, transaction_type)


def _validated_update_data(transaction, db_transaction):
    update_data = transaction.model_dump(exclude_unset=True)
    if "category" in update_data or "transaction_type" in update_data:
        final_type = update_data.get("transaction_type") or db_transaction.transaction_type
        final_category = update_data.get("category", db_transaction.category)
        check_category_direction(final_category, final_type)
    return update_data


def preview_update(db: Session, transaction_id: int, transaction: TransactionUpdate,
                   user_id: int, apply_similar: bool = True):
    """Predict the side effects of the existing PUT operation, without saving."""
    current = get_transaction(db, transaction_id, user_id)
    if current is None:
        return None
    data = _validated_update_data(transaction, current)
    ids = []
    if apply_similar and data.get("category"):
        ids = preview_similar(db, user_id, current.id, current.payee,
                              data.get("transaction_type") or current.transaction_type,
                              data["category"])
    return {"also_updated": len(ids), "transaction_ids": ids}


def update_transaction(
    db: Session,
    transaction_id: int,
    transaction: TransactionUpdate,
    user_id: int,
    apply_similar: bool = True,
):
    """Returns (transaction, number_of_other_transactions_changed), or (None, 0) if not found.
    Raises ValueError if the category does not fit the transaction's direction."""
    db_transaction = (
        db.query(Transaction)
        .filter(
            Transaction.id == transaction_id,
            Transaction.user_id == user_id
        )
        .first()
    )

    if not db_transaction:
        return None, 0

    NOT_NULLABLE = {"date", "description", "amount", "transaction_type", "source"}

    update_data = _validated_update_data(transaction, db_transaction)

    if update_data.get("category"):
        # record what the system had and what you chose, BEFORE the row changes
        log_correction(db, user_id, db_transaction, update_data["category"], "edit")

    for key, value in update_data.items():
        if value is None and key in NOT_NULLABLE:
            continue
        setattr(db_transaction, key, value)

    changed_similar = 0

    if update_data.get("category"):
        # the user has decided: remember it for this payee and use it from now on
        db_transaction.category_source = "user"
        db_transaction.confidence = Decimal("1.000")
        db_transaction.category_reason = YOU_SET_THIS
        remember_category(db, user_id, db_transaction)
        if apply_similar:
            changed_similar = apply_to_similar(db, user_id, db_transaction)

    db.commit()
    db.refresh(db_transaction)
    logger.info(
        f"Transaction updated successfully. ID={db_transaction.id}, similar updated={changed_similar}"
    )

    return db_transaction, changed_similar


def delete_transaction(
    db: Session,
    transaction_id: int,
    user_id: int,
):
    db_transaction = (
        db.query(Transaction)
        .filter(
            Transaction.id == transaction_id,
            Transaction.user_id == user_id
        )
        .first()
    )

    if not db_transaction:
        return None

    db.delete(db_transaction)
    db.commit()
    logger.info(f"Transaction deleted successfully. ID={transaction_id}")

    return db_transaction


def _selected_transactions(db: Session, user_id: int, transaction_ids):
    ids = list(dict.fromkeys(transaction_ids))
    found = db.query(Transaction).filter(
        Transaction.user_id == user_id, Transaction.id.in_(ids)
    ).all()
    by_id = {t.id: t for t in found}
    if any(i not in by_id for i in ids):
        # Do not expose whether the missing ID belongs to another user.
        raise LookupError("One or more selected transactions were not found")
    return [by_id[i] for i in ids]


def bulk_edit_category(db: Session, user_id: int, transaction_ids, category: str,
                       remember: bool = False):
    """Explicit selection may override user-confirmed rows; never propagates outside it."""
    rows = _selected_transactions(db, user_id, transaction_ids)
    # Validate the entire selection before touching any rows.
    for t in rows:
        check_category_direction(category, t.transaction_type)
    updated = []
    remembered = set()
    try:
        for t in rows:
            if t.category != category or t.category_source != "user" or t.confidence != Decimal("1.000"):
                log_correction(db, user_id, t, category, "bulk_edit")
                t.category = category
                t.category_source = "user"
                t.confidence = Decimal("1.000")
                t.category_reason = YOU_SET_THIS
                updated.append(t.id)
            if remember:
                key = make_payee_key(t.payee)
                pair = (key, t.transaction_type)
                if key and pair not in remembered:
                    remember_category(db, user_id, t)
                    remembered.add(pair)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return {"updated": len(updated), "skipped": len(rows) - len(updated),
            "remembered": len(remembered), "transaction_ids": updated}


def bulk_delete_transactions(db: Session, user_id: int, transaction_ids):
    """All-or-nothing deletion, scoped to the authenticated user."""
    rows = _selected_transactions(db, user_id, transaction_ids)
    ids = [t.id for t in rows]
    try:
        for t in rows:
            db.delete(t)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return {"deleted": len(ids), "transaction_ids": ids}
