import csv
from pathlib import Path
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from app.constants.categories import CATEGORIES, category_allowed
from app.schemas.transaction import TransactionCreate
from app.services.categorization_service import Categorizer, MerchantMatcher


@pytest.fixture(scope="module")
def categorizer():
    path = Path(__file__).resolve().parents[1] / "app" / "data" / "merchant_dictionary.csv"
    with open(path, newline="", encoding="utf-8-sig") as f:
        matcher = MerchantMatcher([
            SimpleNamespace(merchant_name=r["merchant_name"], normalized_name=r["normalized_name"],
                            category=r["category"], aliases=r["aliases"])
            for r in csv.DictReader(f)
        ])
    return Categorizer(matcher, {})


def test_category_exists_and_is_expense_only():
    assert "Donations & Charity" in CATEGORIES
    assert category_allowed("Donations & Charity", "Expense")
    assert not category_allowed("Donations & Charity", "Income")


def test_schema_accepts_it_on_expenses_and_refuses_it_on_income():
    kw = dict(date="2026-09-17", description="x", amount="50")
    assert TransactionCreate(transaction_type="Expense", category="donations & charity", **kw).category == "Donations & Charity"
    with pytest.raises(ValidationError):
        TransactionCreate(transaction_type="Income", category="Donations & Charity", **kw)


def test_full_charity_names_are_recognised(categorizer):
    for name in ("JALEEL FOUNDATION CHARITABLE TRUST", "UPI/DR/123456789012/TEMPLE DONATION/BANK/x@y/pay", "CHARITY SHOP"):
        result = categorizer.categorize(name, None, "Expense")
        assert (result.category, result.source) == ("Donations & Charity", "rule"), name
        assert not result.needs_review


def test_the_cut_off_names_on_a_statement_are_not_guessed(categorizer):
    # the bank prints 'JALEEL FO'; nothing in it says charity, so it still goes to review
    assert categorizer.categorize("UPI/DR/JALEEL FO", "jaleelfo", "Expense").category != "Donations & Charity"


def test_words_that_may_be_a_clinic_or_a_shop_are_not_a_rule(categorizer):
    for name in ("SAHAYA MEDICALS", "CHIKITSA CLINIC", "TRUST MART"):
        assert categorizer.categorize(name, None, "Expense").category != "Donations & Charity", name


def test_incoming_money_is_never_a_donation(categorizer):
    assert categorizer.categorize("CHARITABLE TRUST REFUND", None, "Income").category != "Donations & Charity"
