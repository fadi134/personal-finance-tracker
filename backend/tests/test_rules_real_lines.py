import csv
from pathlib import Path
from types import SimpleNamespace

import pytest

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


def test_canara_savings_interest_line(categorizer):
    result = categorizer.categorize("SBINT FOR THE PERIOD FROM28-JUN-26 TO 27-SEP-26", None, "Income")
    assert (result.category, result.source) == ("Income", "rule")
    assert not result.needs_review


def test_bank_reversal_of_a_charge_is_a_refund(categorizer):
    result = categorizer.categorize("REV:EXCESS SMS SC ENTRY DATED - 20-SEP-26", None, "Income")
    assert (result.category, result.source) == ("Refunds", "rule")
    assert not result.needs_review


def test_rev_only_counts_at_the_start(categorizer):
    # a person called REV... in the middle of a UPI line is not a reversal
    result = categorizer.categorize("UPI/CR/123456789012/ANU REV/BANK/x@y/pay", "anurev", "Income")
    assert result.category != "Refunds"


def test_reversal_rule_only_applies_to_income(categorizer):
    result = categorizer.categorize("REV:SOMETHING", None, "Expense")
    assert result.category != "Refunds"
