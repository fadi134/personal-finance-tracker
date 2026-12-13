from collections import Counter
from datetime import timedelta
from decimal import Decimal

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.models.transaction import Transaction
from app.services.categorization_service import Categorizer
from app.services.manual_match_logic import WINDOW_DAYS, find_manual_match, merge_into_manual
from app.services.memory_logic import set_system_answer
from app.utils.logger import logger


def _key(row):
    return (row.date, row.amount, row.transaction_type, row.description, row.balance)


def _count_in_database(db: Session, user_id: int, key) -> int:
    date_, amount, transaction_type, description, balance = key
    query = db.query(Transaction.id).filter(
        Transaction.user_id == user_id,
        Transaction.date == date_,
        Transaction.amount == amount,
        Transaction.transaction_type == transaction_type,
        Transaction.description == description,
    )
    if balance is not None:
        query = query.filter(Transaction.balance == balance)
    return query.count()


def save_parsed_rows(db: Session, rows, user_id: int, source: str) -> dict:
    """Saves parsed rows (PDF or CSV) in ONE transaction: all rows are saved, or none."""

    # Rows with a reference number (UPI): the number is unique, so it decides duplicates.
    refs = [r.external_ref for r in rows if r.external_ref]
    known_refs = set()
    if refs:
        known_refs = {
            ref
            for (ref,) in db.query(Transaction.external_ref)
            .filter(Transaction.user_id == user_id, Transaction.external_ref.in_(refs))
            .all()
        }

    # Rows without one: two identical rows in a file are two real purchases (two 50 rupee
    # teas on one day). Import only as many copies as the database does not already have.
    in_file = Counter(_key(r) for r in rows if not r.external_ref)
    still_to_import = {
        key: max(0, count - _count_in_database(db, user_id, key)) for key, count in in_file.items()
    }

    categorizer = Categorizer.for_user(db, user_id)   # built once for the whole file

    # Transactions you typed in by hand around the dates of this file: a statement row that is
    # the same payment is merged into them instead of being added a second time.
    manual_rows = []
    if rows:
        margin = timedelta(days=WINDOW_DAYS)
        manual_rows = (
            db.query(Transaction)
            .filter(
                Transaction.user_id == user_id,
                Transaction.external_ref.is_(None),
                or_(Transaction.source.is_(None), func.lower(Transaction.source) == "manual"),
                Transaction.date >= min(r.date for r in rows) - margin,
                Transaction.date <= max(r.date for r in rows) + margin,
            )
            .all()
        )
    used_manual = set()

    imported = 0
    duplicates = 0
    merged = 0
    needs_review = 0

    try:
        for row in rows:
            if row.external_ref:
                if row.external_ref in known_refs:
                    duplicates += 1
                    continue
                known_refs.add(row.external_ref)
            else:
                key = _key(row)
                if still_to_import[key] <= 0:
                    duplicates += 1
                    continue
                still_to_import[key] -= 1

            # always ask the categorizer, and keep its answer: it is what we measure accuracy on
            prediction = categorizer.categorize(row.description, row.payee_key, row.transaction_type)

            match = find_manual_match(row, manual_rows, used_manual)
            if match:
                used_manual.add(match.id)
                if merge_into_manual(match, row, source):        # its category was only a guess
                    if row.category:
                        match.category, match.category_source = row.category, "user"
                        match.confidence = Decimal("1.000")
                        match.category_reason = "the imported file gave this category"
                    else:
                        set_system_answer(match, prediction.category, prediction.source,
                                          prediction.confidence, prediction.reason)
                        if prediction.needs_review:
                            needs_review += 1
                merged += 1
                continue

            if row.category:                      # the file itself gave the category
                category, category_source, confidence = row.category, "user", 1.0
                reason = "the imported file gave this category"
            else:
                category, category_source, confidence = (
                    prediction.category, prediction.source, prediction.confidence
                )
                reason = prediction.reason
                if prediction.needs_review:
                    needs_review += 1

            db.add(
                Transaction(
                    user_id=user_id,
                    date=row.date,
                    description=row.description[:255],
                    raw_description=row.raw_description,
                    payee=row.payee,
                    amount=row.amount,
                    transaction_type=row.transaction_type,
                    balance=row.balance,
                    category=category,
                    category_source=category_source,
                    category_reason=reason,
                    confidence=Decimal(str(round(confidence, 3))),
                    predicted_category=prediction.category,
                    predicted_source=prediction.source,
                    predicted_confidence=Decimal(str(round(prediction.confidence, 3))),
                    source=source,
                    external_ref=row.external_ref,
                    notes=row.notes,
                )
            )
            imported += 1

        db.commit()

    except Exception:
        db.rollback()
        logger.exception("Import failed; nothing was saved")
        raise

    return {"imported": imported, "duplicates": duplicates, "merged_with_manual": merged,
            "needs_review": needs_review}
