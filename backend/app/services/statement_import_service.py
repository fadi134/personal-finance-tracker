from collections import Counter, defaultdict
from datetime import timedelta
from decimal import Decimal

from sqlalchemy import func, or_
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.models.transaction import Transaction
from app.utils.money_validation import InvalidStatementMoney, validate_statement_money
from app.services.categorization_service import Categorizer
from app.services.manual_match_logic import WINDOW_DAYS, ManualMatchIndex, merge_into_manual
from app.services.memory_logic import set_system_answer
from app.utils.logger import logger


def _key(row):
    # The display description is capped at 255 characters. Keep the full raw
    # text in the identity when that cap could hide a distinct transaction.
    description = row.description[:255]
    raw = row.raw_description or row.description
    long_text = raw if len(description) == 255 and len(raw) > 255 else None
    return (row.date, row.amount, row.transaction_type, description, long_text)


def _duplicate_indexes(db: Session, user_id: int, rows, refs):
    """Allocate each existing row to at most one incoming unreferenced row.

    Preserve exact-balance matching and the existing no-balance wildcard, but
    match specific balances before wildcard rows so the same existing payment
    cannot suppress two distinct purchases in one statement.
    """
    incoming = [(i, row) for i, row in enumerate(rows) if not row.external_ref]
    if not incoming:
        return set()
    keys = {_key(row) for _, row in incoming}
    existing = db.query(Transaction.date, Transaction.amount,
        Transaction.transaction_type, Transaction.description,
        Transaction.raw_description, Transaction.balance, Transaction.external_ref).filter(
        Transaction.user_id == user_id,
        Transaction.date >= min(row.date for _, row in incoming),
        Transaction.date <= max(row.date for _, row in incoming),
    ).all()
    available = defaultdict(Counter)
    for row in existing:
        key = _key(row)
        # References already matched separately cannot cover a second row.
        if key in keys and row.external_ref not in refs:
            available[key][row.balance] += 1
    matched = set()
    for index, row in sorted(incoming, key=lambda item: item[1].balance is None):
        counts = available[_key(row)]
        if row.balance is None:
            # Prefer an existing balance-less row when possible.
            balance = next((b for b, n in counts.items() if n > 0), None)
            if counts[None] > 0:
                balance = None
        else:
            balance = row.balance
        if counts[balance] > 0:
            counts[balance] -= 1
            matched.add(index)
    return matched


def validate_parsed_money(rows):
    """Validate before deduplication or any writes; never silently round input."""
    for index, row in enumerate(rows, 1):
        try:
            validate_statement_money(row.amount, max_digits=12, positive=True)
            if row.balance is not None:
                validate_statement_money(row.balance, max_digits=14)
        except InvalidStatementMoney as exc:
            raise InvalidStatementMoney(f"Parsed transaction {index}: {exc}") from exc


class ImportBusyError(RuntimeError):
    """The database is busy; no part of this import was committed."""


def _reserve_sqlite_writer(db: Session):
    connection = db.connection()
    if connection.dialect.name != 'sqlite':
        return
    # Reserve the single writer before dedup reads, even in SQLite legacy mode.
    # An already active transaction acquires a write lock via a zero-row update;
    # a stale snapshot fails rather than risking stale duplicate decisions.
    if connection.connection.driver_connection.in_transaction:
        connection.exec_driver_sql('UPDATE transactions SET id = id WHERE 1 = 0')
    else:
        connection.exec_driver_sql('BEGIN IMMEDIATE')


def save_parsed_rows(db: Session, rows, user_id: int, source: str) -> dict:
    """Atomic import. SQLite writers are serialized across threads/processes."""
    rows = list(rows)
    validate_parsed_money(rows)
    try:
        _reserve_sqlite_writer(db)
        result = _save_locked(db, rows, user_id, source)
        db.commit()
        return result
    except Exception as exc:
        db.rollback()
        logger.error("Import failed; nothing was saved (%s)", type(exc).__name__)
        if isinstance(exc, OperationalError) and db.get_bind().dialect.name == 'sqlite':
            code = getattr(exc.orig, 'sqlite_errorcode', None)
            if isinstance(code, int) and (code & 255) in (5, 6):
                raise ImportBusyError('Database is busy. Retry the import.') from exc
        raise


def _save_locked(db: Session, rows, user_id: int, source: str) -> dict:
    refs = {r.external_ref for r in rows if r.external_ref}
    known_refs = set()
    if refs:
        # Chunk reference lookups for compatibility with SQLite parameter limits.
        ordered_refs = sorted(refs)
        for start in range(0, len(ordered_refs), 500):
            known_refs.update(ref for (ref,) in db.query(Transaction.external_ref)
                .filter(Transaction.user_id == user_id,
                        Transaction.external_ref.in_(ordered_refs[start:start + 500])).all())

    duplicate_indexes = _duplicate_indexes(db, user_id, rows, known_refs)

    # Resolve duplicates before building the merchant index or loading manual rows.
    pending = []
    duplicates = 0
    for index, row in enumerate(rows):
        if row.external_ref:
            if row.external_ref in known_refs:
                duplicates += 1
                continue
            known_refs.add(row.external_ref)
        elif index in duplicate_indexes:
            duplicates += 1
            continue
        pending.append(row)
    if not pending:
        return {"imported": 0, "duplicates": duplicates, "merged_with_manual": 0, "needs_review": 0}

    categorizer = Categorizer.for_user(db, user_id)
    margin = timedelta(days=WINDOW_DAYS)
    manual_index = ManualMatchIndex(db.query(Transaction).filter(
        Transaction.user_id == user_id,
        Transaction.external_ref.is_(None),
        or_(Transaction.source.is_(None), func.lower(Transaction.source) == "manual"),
        Transaction.date >= min(r.date for r in pending) - margin,
        Transaction.date <= max(r.date for r in pending) + margin,
    ).all())
    imported = merged = needs_review = 0
    for row in pending:
        # always ask the categorizer, and keep its answer: it is what we measure accuracy on
        prediction = categorizer.categorize(row.description, row.payee_key, row.transaction_type)

        match = manual_index.take(row)
        if match:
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

    return {"imported": imported, "duplicates": duplicates, "merged_with_manual": merged,
            "needs_review": needs_review}
