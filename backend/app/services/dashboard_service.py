from sqlalchemy.orm import Session
from sqlalchemy import func

from app.models.transaction import Transaction


PIPELINE_CATEGORIES = [
    "Income",
    "Food & Dining",
    "Groceries",
    "Transportation",
    "Housing & Rent",
    "Utilities",
    "Healthcare",
    "Education",
    "Shopping",
    "Entertainment",
    "EMI & Loans",
    "Investments & Savings",
    "Personal & Gifts",
    "Others"
]


def get_category_summary(
    db: Session,
    user_id: int
):

    results = (
        db.query(
            Transaction.category,
            func.sum(Transaction.amount).label("total")
        )
        .filter(Transaction.user_id == user_id, Transaction.transaction_type == "Expense")
        .group_by(Transaction.category)
        .order_by(func.sum(Transaction.amount).desc())
        .all()
    )

    return [
        {
            "category": category,
            "amount": round(total, 2)
        }
        for category, total in results
    ]
def get_dashboard_summary(
    db: Session,
    user_id: int
):

    income = (
        db.query(func.sum(Transaction.amount))
        .filter(
            Transaction.user_id == user_id,
            Transaction.transaction_type == "Income"
        )
        .scalar()
    )

    expense = (
        db.query(func.sum(Transaction.amount))
        .filter(Transaction.user_id == user_id,
                Transaction.transaction_type == "Expense")
        .scalar()
    )

    count = db.query(Transaction).count()

    income = income or 0
    expense = expense or 0

    return {
        "total_income": income,
        "total_expense": expense,
        "balance": income - expense,
        "total_transactions": count
    }


def get_monthly_expenses(db: Session, user_id: int):

    monthly = (
        db.query(
            func.strftime("%Y-%m", Transaction.date).label("month"),
            func.sum(Transaction.amount).label("expense")
        )
        .filter(Transaction.user_id == user_id, Transaction.transaction_type == "Expense")
        .group_by(func.strftime("%Y-%m", Transaction.date))
        .order_by(func.strftime("%Y-%m", Transaction.date))
        .all()
    )

    return [
        {
            "month": row.month,
            "expense": row.expense
        }
        for row in monthly
    ]

def get_recent_transactions(db : Session, user_id: int, limit=10):

    transactions = (
        db.query(Transaction)
        .filter(Transaction.user_id == user_id)
        .order_by(Transaction.date.desc(), Transaction.id.desc())
        .limit(limit)
        .all()
    )

    return transactions