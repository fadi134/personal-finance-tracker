import csv
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.services.categorization_service import Categorizer, MerchantMatcher


@pytest.fixture(scope="module")
def rows():
    path = Path(__file__).resolve().parents[1] / "app" / "data" / "merchant_dictionary.csv"
    with open(path, newline="", encoding="utf-8-sig") as f:
        return [SimpleNamespace(merchant_name=r["merchant_name"], normalized_name=r["normalized_name"],
                                category=r["category"], aliases=r["aliases"]) for r in csv.DictReader(f)]


def test_transfers_one_way_is_suggested_the_other_way(rows):
    c = Categorizer(MerchantMatcher(rows), {("albertde", "Expense"): "Transfers"})
    result = c.categorize("UPI/CR/ALBERT DE", "albertde", "Income")
    assert (result.category, result.source, result.confidence) == ("Transfers", "hint", 0.6)
    assert result.needs_review and "Transfers" in result.reason


def test_it_works_from_income_to_expense_too(rows):
    c = Categorizer(MerchantMatcher(rows), {("albertde", "Income"): "Transfers"})
    assert c.categorize("UPI/DR/ALBERT DE", "albertde", "Expense").category == "Transfers"


def test_shared_expenses_still_mirrors(rows):
    c = Categorizer(MerchantMatcher(rows), {("ravi", "Expense"): "Shared expenses"})
    assert c.categorize("UPI/CR/RAVI", "ravi", "Income").category == "Shared expenses"


def test_other_categories_do_not_mirror(rows):
    c = Categorizer(MerchantMatcher(rows), {("annsrest", "Expense"): "Food & Dining"})
    assert c.categorize("UPI/CR/ANNS REST", "annsrest", "Income").source != "hint"


def test_own_direction_memory_beats_the_mirror(rows):
    c = Categorizer(MerchantMatcher(rows), {("albertde", "Expense"): "Transfers", ("albertde", "Income"): "Personal & Gifts"})
    assert c.categorize("UPI/CR/ALBERT DE", "albertde", "Income").category == "Personal & Gifts"
