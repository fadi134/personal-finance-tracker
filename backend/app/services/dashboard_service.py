from sqlalchemy import and_, case, extract, func, or_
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
    # One scan and one statement snapshot, rather than five independent sums
    # and an ORM count. Keep the original NULL/category and direction rules.
    incoming = Transaction.transaction_type == "Income"
    outgoing = Transaction.transaction_type == "Expense"
    transfer = Transaction.category == TRANSFERS
    def subtotal(*conditions):
        return func.sum(case((and_(*conditions), Transaction.amount), else_=None))
    income, expense, shared_back, transfers_in, transfers_out, count = (
        db.query(subtotal(incoming, _not_transfer()),
                 subtotal(outgoing, _not_transfer()),
                 subtotal(incoming, Transaction.category == SHARED_EXPENSES),
                 subtotal(incoming, transfer), subtotal(outgoing, transfer),
                 func.count(Transaction.id))
        .filter(Transaction.user_id == user_id).one()
    )
    return summary_numbers(income, expense, shared_back, transfers_in, transfers_out, count)


def get_monthly_expenses(db: Session, user_id: int):
    year = extract("year", Transaction.date)
    month = extract("month", Transaction.date)
    spending = and_(Transaction.transaction_type == "Expense", _not_transfer())
    reimbursement = and_(Transaction.transaction_type == "Income",
                         Transaction.category == SHARED_EXPENSES)
    rows = (db.query(year, month,
                     func.sum(case((spending, Transaction.amount), else_=None)),
                     func.sum(case((reimbursement, Transaction.amount), else_=None)))
            .filter(Transaction.user_id == user_id, or_(spending, reimbursement))
            .group_by(year, month).all())
    return combine_monthly(
        {month_key(y, m): amount for y, m, amount, back in rows if amount is not None},
        {month_key(y, m): back for y, m, amount, back in rows if back is not None},
    )


def get_recent_transactions(db: Session, user_id: int, limit=10):
    return (
        db.query(Transaction)
        .filter(Transaction.user_id == user_id)
        .order_by(Transaction.date.desc(), Transaction.id.desc())
        .limit(limit)
        .all()
    )
