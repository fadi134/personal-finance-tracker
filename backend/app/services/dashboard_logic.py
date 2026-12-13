from decimal import Decimal, ROUND_HALF_UP
from typing import Dict, List, Optional

from app.constants.categories import SHARED_EXPENSES

ZERO = Decimal("0.00")
UNCATEGORIZED = "Uncategorized"


def to_cents(value) -> Decimal:
    """Money as an exact two-decimal number (never a float)."""
    return Decimal(str(value or 0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def month_key(year, month) -> str:
    return f"{int(year):04d}-{int(month):02d}"


def combine_category_totals(
    expense_by_category: Dict[Optional[str], object], shared_back
) -> List[dict]:
    """Spending per category. Money other people paid back for shared expenses is taken off
    the 'Shared expenses' line, so paying 1000 and being repaid 700 shows 300."""
    totals: Dict[str, Decimal] = {}
    for category, amount in expense_by_category.items():
        key = category or UNCATEGORIZED
        totals[key] = totals.get(key, ZERO) + to_cents(amount)

    if to_cents(shared_back) != 0:
        totals[SHARED_EXPENSES] = totals.get(SHARED_EXPENSES, ZERO) - to_cents(shared_back)

    rows = [(name, amount) for name, amount in totals.items() if amount != 0]
    rows.sort(key=lambda r: (-r[1], r[0]))
    return [{"category": name, "amount": float(amount)} for name, amount in rows]


def combine_income_categories(income_by_category: Dict[Optional[str], object]) -> List[dict]:
    """Income per category, biggest first. Callers leave out transfers and shared-expense
    repayments (those are netted into spending), so the total equals the summary's total_income."""
    totals: Dict[str, Decimal] = {}
    for category, amount in income_by_category.items():
        key = category or UNCATEGORIZED
        totals[key] = totals.get(key, ZERO) + to_cents(amount)

    rows = [(name, amount) for name, amount in totals.items() if amount != 0]
    rows.sort(key=lambda r: (-r[1], r[0]))
    return [{"category": name, "amount": float(amount)} for name, amount in rows]


def combine_monthly(expense_by_month: Dict[str, object], shared_back_by_month: Dict[str, object]) -> List[dict]:
    """Spending per month ('YYYY-MM'), with shared-expense repayments taken off the month
    they arrived in. A month is only below zero if you were repaid more than you spent."""
    result = []
    for month in sorted(set(expense_by_month) | set(shared_back_by_month)):
        value = to_cents(expense_by_month.get(month)) - to_cents(shared_back_by_month.get(month))
        result.append({"month": month, "expense": float(value)})
    return result


def summary_numbers(income, expense, shared_back, transfers_in, transfers_out, count: int) -> dict:
    """income / expense exclude transfers between your own accounts. Shared-expense
    repayments are not earnings: they come off both sides, so the balance is unchanged."""
    income, expense, shared_back = to_cents(income), to_cents(expense), to_cents(shared_back)
    return {
        "total_income": float(income - shared_back),
        "total_expense": float(expense - shared_back),
        "balance": float(income - expense),
        "total_transactions": count,
        "transfers_in": float(to_cents(transfers_in)),
        "transfers_out": float(to_cents(transfers_out)),
    }
