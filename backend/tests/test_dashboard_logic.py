from decimal import Decimal

from app.services.dashboard_logic import (
    combine_category_totals, combine_monthly, month_key, summary_numbers, to_cents,
)


def test_money_is_exact():
    assert to_cents(0.1 + 0.2) == Decimal("0.30")
    assert to_cents(None) == Decimal("0.00")
    assert to_cents("10.005") == Decimal("10.01")
    assert sum(to_cents(0.1) for _ in range(10)) == Decimal("1.00")


def test_month_key():
    assert month_key(2026, 9) == "2026-09"
    assert month_key(2026.0, 10.0) == "2026-10"


def test_repayment_comes_off_shared_expenses_line():
    rows = combine_category_totals({"Shared expenses": Decimal("1000"), "Groceries": Decimal("400")}, Decimal("700"))
    assert rows == [{"category": "Groceries", "amount": 400.0}, {"category": "Shared expenses", "amount": 300.0}]


def test_repayment_with_no_matching_expense_shows_negative_line():
    rows = combine_category_totals({"Groceries": 100}, 50)
    assert {"category": "Shared expenses", "amount": -50.0} in rows


def test_fully_repaid_shared_line_disappears():
    rows = combine_category_totals({"Shared expenses": 500}, 500)
    assert rows == []


def test_uncategorized_rows_get_a_name():
    rows = combine_category_totals({None: 30, "Groceries": 20}, 0)
    assert rows[0] == {"category": "Uncategorized", "amount": 30.0}


def test_categories_sorted_biggest_first_then_by_name():
    rows = combine_category_totals({"B": 10, "A": 10, "C": 99}, 0)
    assert [r["category"] for r in rows] == ["C", "A", "B"]


def test_category_total_equals_total_expense():
    expense_by_category = {"Shared expenses": Decimal("1000.10"), "Groceries": Decimal("400.20"), None: Decimal("0.05")}
    shared_back = Decimal("700.07")
    rows = combine_category_totals(expense_by_category, shared_back)
    summary = summary_numbers(0, sum(expense_by_category.values()), shared_back, 0, 0, 3)
    assert round(sum(r["amount"] for r in rows), 2) == summary["total_expense"]


def test_monthly_netting():
    result = combine_monthly({"2026-09": 1000, "2026-10": 500}, {"2026-10": 200})
    assert result == [{"month": "2026-09", "expense": 1000.0}, {"month": "2026-10", "expense": 300.0}]


def test_month_with_only_a_repayment_is_included_and_negative():
    result = combine_monthly({"2026-09": 100}, {"2026-10": 40})
    assert result[-1] == {"month": "2026-10", "expense": -40.0}


def test_summary_excludes_shared_repayments_from_both_sides():
    s = summary_numbers(income=Decimal("51000"), expense=Decimal("12000"), shared_back=Decimal("700"),
                        transfers_in=Decimal("5000"), transfers_out=Decimal("5000"), count=9)
    assert s["total_income"] == 50300.0          # salary only, repayments are not earnings
    assert s["total_expense"] == 11300.0
    assert s["balance"] == 39000.0               # unchanged by the netting
    assert s["transfers_in"] == 5000.0 and s["transfers_out"] == 5000.0
    assert s["total_transactions"] == 9


def test_summary_with_nothing():
    s = summary_numbers(None, None, None, None, None, 0)
    assert s["total_income"] == s["total_expense"] == s["balance"] == 0.0


# --- income by category ------------------------------------------------------------------

from app.services.dashboard_logic import combine_income_categories


def test_income_categories_sorted_and_named():
    rows = combine_income_categories({"Personal & Gifts": Decimal("12163"), "Income": 3000, None: 40, "Refunds": 0})
    assert rows == [
        {"category": "Personal & Gifts", "amount": 12163.0},
        {"category": "Income", "amount": 3000.0},
        {"category": "Uncategorized", "amount": 40.0},
    ]


def test_income_categories_add_up_to_the_summary_total_income():
    # callers leave out transfers and shared repayments, exactly as the summary does
    income_all = Decimal("51000.10")           # every income except transfers
    shared_back = Decimal("700.05")
    by_category = {"Income": Decimal("30000.05"), "Personal & Gifts": Decimal("20300.00")}
    assert sum(by_category.values()) == income_all - shared_back
    summary = summary_numbers(income_all, 0, shared_back, 0, 0, 5)
    assert round(sum(r["amount"] for r in combine_income_categories(by_category)), 2) == summary["total_income"]


def test_income_categories_empty():
    assert combine_income_categories({}) == []
