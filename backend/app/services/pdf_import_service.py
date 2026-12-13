from decimal import Decimal

from sqlalchemy.orm import Session

from app.models.transaction import Transaction
from app.services.categorization_service import Categorizer
from app.utils.logger import logger


def _exists_without_ref(db: Session, row, user_id: int):
    query = db.query(Transaction.id).filter(
        Transaction.user_id == user_id,
        Transaction.date == row.date,
        Transaction.amount == row.amount,
        Transaction.transaction_type == row.transaction_type,
        Transaction.description == row.description,
    )
    if row.balance is not None:
        query = query.filter(Transaction.balance == row.balance)

    return query.first() is not None


def save_parsed_rows(db: Session, rows, user_id: int) -> dict:
    """Saves parsed statement rows in ONE transaction: all rows are saved, or none."""

    refs = [r.external_ref for r in rows if r.external_ref]
    known_refs = set()
    if refs:
        known_refs = {
            ref
            for (ref,) in db.query(Transaction.external_ref)
            .filter(Transaction.user_id == user_id, Transaction.external_ref.in_(refs))
            .all()
        }

    categorizer = Categorizer.for_user(db, user_id)   # built once for the whole file

    seen_keys = set()
    imported = 0
    duplicates = 0
    needs_review = 0

    try:
        for row in rows:
            if row.external_ref:
                if row.external_ref in known_refs:
                    duplicates += 1
                    continue
                known_refs.add(row.external_ref)
            else:
                key = (row.date, row.amount, row.transaction_type, row.description, row.balance)
                if key in seen_keys or _exists_without_ref(db, row, user_id):
                    duplicates += 1
                    continue
                seen_keys.add(key)

            result = categorizer.categorize(row.description, row.payee_key, row.transaction_type)
            if result.needs_review:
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
                    category=result.category,
                    category_source=result.source,
                    confidence=Decimal(str(round(result.confidence, 3))),
                    source="PDF",
                    external_ref=row.external_ref,
                )
            )
            imported += 1

        db.commit()

    except Exception:
        db.rollback()
        logger.exception("PDF import failed; nothing was saved")
        raise

    return {"imported": imported, "duplicates": duplicates, "needs_review": needs_review}
