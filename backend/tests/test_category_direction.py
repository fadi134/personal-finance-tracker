import csv
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from app.constants.categories import (
    CATEGORIES, INCOME_CATEGORIES, categories_for, category_allowed, check_category_direction,
)
from app.parsers.csv_parser import parse_csv
from app.schemas.transaction import TransactionCreate
from app.services.categorization_service import Categorizer, MerchantMatcher, build_memory


def test_shared_expenses_exists_and_fits_both_directions():
    assert "Shared expenses" in CATEGORIES
    assert category_allowed("Shared expenses", "Income")
    assert category_allowed("Shared expenses", "Expense")


def test_income_rows_only_get_income_style_categories():
    allowed = categories_for("Income")
    assert allowed == INCOME_CATEGORIES
    assert "Personal & Gifts" in allowed          # a gift you receive
    for bad in ("Food & Dining", "Groceries", "Shopping", "Cash Withdrawal", "Others"):
        assert bad not in allowed
        with pytest.raises(ValueError):
            check_category_direction(bad, "Income")


def test_expense_rows_cannot_be_income_or_refunds():
    allowed = categories_for("Expense")
    assert "Income" not in allowed and "Refunds" not in allowed
    assert "Personal & Gifts" in allowed
    with pytest.raises(ValueError):
        check_category_direction("Income", "Expense")


def test_every_category_is_allowed_somewhere():
    for c in CATEGORIES:
        assert category_allowed(c, "Income") or category_allowed(c, "Expense")


def test_empty_category_is_always_fine():
    check_category_direction(None, "Income")
    check_category_direction("", "Expense")


def make(**kw):
    base = dict(date=date(2026, 10, 1), description="x", amount="10", transaction_type="Income")
    base.update(kw)
    return TransactionCreate(**base)


def test_schema_rejects_mismatch_and_accepts_fit():
    with pytest.raises(ValidationError):
        make(category="Food & Dining")
    with pytest.raises(ValidationError):
        make(transaction_type="Expense", category="Income")
    assert make(category="shared expenses").category == "Shared expenses"
    assert make(transaction_type="Expense", category="personal & gifts").category == "Personal & Gifts"
    assert make(transaction_type="Income", category="personal & gifts").category == "Personal & Gifts"
    assert make().category is None


# --- categorizer -------------------------------------------------------------------------

@pytest.fixture(scope="module")
def matcher():
    path = Path(__file__).resolve().parents[1] / "app" / "data" / "merchant_dictionary.csv"
    with open(path, newline="", encoding="utf-8-sig") as f:
        return MerchantMatcher([
            SimpleNamespace(merchant_name=r["merchant_name"], normalized_name=r["normalized_name"],
                            category=r["category"], aliases=r["aliases"])
            for r in csv.DictReader(f)
        ])


def test_shared_in_one_direction_hints_the_other(matcher):
    c = Categorizer(matcher, {("annsrest", "Expense"): "Shared expenses"})
    result = c.categorize("UPI/CR/123456789012/ANNS REST/BANK/a@b/x", "annsrest", "Income")
    assert result.category == "Shared expenses"
    assert result.source == "hint"
    assert result.needs_review                      # only a suggestion

    reverse = Categorizer(matcher, {("annsrest", "Income"): "Shared expenses"})
    assert reverse.categorize("x", "annsrest", "Expense").category == "Shared expenses"


def test_hint_does_not_override_memory_for_the_same_direction(matcher):
    c = Categorizer(matcher, {("ann", "Expense"): "Shared expenses", ("ann", "Income"): "Income"})
    result = c.categorize("x", "ann", "Income")
    assert (result.category, result.source) == ("Income", "memory")


def test_hint_only_for_shared(matcher):
    c = Categorizer(matcher, {("ann", "Expense"): "Food & Dining"})
    assert c.categorize("x", "ann", "Income").category == "Income"


def test_stale_memory_that_does_not_fit_is_dropped():
    rows = [
        SimpleNamespace(payee_key="a", direction="Income", category="Food & Dining"),   # no longer allowed
        SimpleNamespace(payee_key="b", direction="Income", category="Shared expenses"),
        SimpleNamespace(payee_key="c", direction="Expense", category="Groceries"),
    ]
    assert build_memory(rows) == {("b", "Income"): "Shared expenses", ("c", "Expense"): "Groceries"}


# --- csv ---------------------------------------------------------------------------------

def test_csv_category_that_does_not_fit_the_direction_is_a_row_error():
    data = b"""date,description,amount,transaction_type,category
2026-10-01,Dinner,100,Expense,Food & Dining
2026-10-02,Salary,500,Income,Food & Dining
2026-10-03,Repaid by Ann,300,Income,Shared expenses
"""
    result = parse_csv(data)
    assert len(result.rows) == 2
    assert len(result.errors) == 1
    assert result.errors[0].startswith("Row 3")
    assert "cannot be used on an income" in result.errors[0]
