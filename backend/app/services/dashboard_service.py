from sqlalchemy import extract, func, or_
from sqlalchemy.orm import Session

from app.constants.categories import SHARED_EXPENSES
from app.models.transaction import Transaction
from app.services.dashboard_logic import (
    combine_category_totals,
    combine_income_categories,
    combine_monthly,
    month_key,
    summary_numbers,
)

TRANSFERS = "Transfers"


def _not_transfer():
    # moving money between your own accounts is neither income nor spending.
    # "!=" alone would also drop rows with no category (NULL), so say it explicitly.
    return or_(Transaction.category.is_(None), Transaction.category != TRANSFERS)


def _total(db: Session, user_id: int, direction: str, *conditions):
    return (
        db.query(func.sum(Transaction.amount))
        .filter(
            Transaction.user_id == user_id,
            Transaction.transaction_type == direction,
            *conditions,
        )
        .scalar()
    )


def _shared_back(db: Session, user_id: int):
    """Money others paid back for shared expenses."""
    return _total(db, user_id, "Income", Transaction.category == SHARED_EXPENSES)


def get_category_summary(db: Session, user_id: int):
    rows = (
        db.query(Transaction.category, func.sum(Transaction.amount))
        .filter(
            Transaction.user_id == user_id,
            Transaction.transaction_type == "Expense",
            _not_transfer(),
        )
        .group_by(Transaction.category)
        .all()
    )
    by_category = {category: total for category, total in rows}
    return combine_category_totals(by_category, _shared_back(db, user_id))


def get_income_category_summary(db: Session, user_id: int):
    # transfers are not earnings, and shared-expense repayments are netted into spending
    # (see get_category_summary), so both stay out. NULL categories must be kept explicitly.
    rows = (
        db.query(Transaction.category, func.sum(Transaction.amount))
        .filter(
            Transaction.user_id == user_id,
            Transaction.transaction_type == "Income",
            or_(
                Transaction.category.is_(None),
                Transaction.category.notin_([TRANSFERS, SHARED_EXPENSES]),
            ),
        )
        .group_by(Transaction.category)
        .all()
    )
    return combine_income_categories({category: total for category, total in rows})


def get_dashboard_summary(db: Session, user_id: int):
    count = db.query(Transaction).filter(Transaction.user_id == user_id).count()

    return summary_numbers(
        income=_total(db, user_id, "Income", _not_transfer()),
        expense=_total(db, user_id, "Expense", _not_transfer()),
        shared_back=_shared_back(db, user_id),
        transfers_in=_total(db, user_id, "Income", Transaction.category == TRANSFERS),
        transfers_out=_total(db, user_id, "Expense", Transaction.category == TRANSFERS),
        count=count,
    )


def _monthly_totals(db: Session, user_id: int, direction: str, *conditions) -> dict:
    # extract() is translated for whichever database is used; strftime only exists in SQLite
    year = extract("year", Transaction.date)
    month = extract("month", Transaction.date)
    rows = (
        db.query(year, month, func.sum(Transaction.amount))
        .filter(
            Transaction.user_id == user_id,
            Transaction.transaction_type == direction,
            *conditions,
        )
        .group_by(year, month)
        .all()
    )
    return {month_key(y, m): total for y, m, total in rows}


def get_monthly_expenses(db: Session, user_id: int):
    return combine_monthly(
        _monthly_totals(db, user_id, "Expense", _not_transfer()),
        _monthly_totals(db, user_id, "Income", Transaction.category == SHARED_EXPENSES),
    )


def get_recent_transactions(db: Session, user_id: int, limit=10):
    return (
        db.query(Transaction)
        .filter(Transaction.user_id == user_id)
        .order_by(Transaction.date.desc(), Transaction.id.desc())
        .limit(limit)
        .all()
    )
