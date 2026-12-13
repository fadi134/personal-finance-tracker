"""Rows from the user's own correction log that the categorizer got wrong for a fixable reason."""
import csv
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.parsers.base import make_payee_key
from app.services.categorization_service import Categorizer, MerchantMatcher


@pytest.fixture(scope="module")
def categorizer():
    path = Path(__file__).resolve().parents[1] / "app" / "data" / "merchant_dictionary.csv"
    with open(path, newline="", encoding="utf-8-sig") as f:
        rows = [SimpleNamespace(merchant_name=r["merchant_name"], normalized_name=r["normalized_name"],
                                category=r["category"], aliases=r["aliases"]) for r in csv.DictReader(f)]
    return Categorizer(MerchantMatcher(rows), {})


def test_canara_upi_reversal_is_a_refund(categorizer):
    text = "UPI/REV/127297290285/FADI AMAN/CNRB/**ADI05@OKHDF CBANK/UPI//HDFA77CEBBC825 A4CF792083E826A13DB34/03/0 -"
    result = categorizer.categorize(text, make_payee_key("FADI AMAN"), "Income")
    assert (result.category, result.source) == ("Refunds", "rule")
    assert not result.needs_review


def test_an_ordinary_upi_credit_is_not_a_reversal(categorizer):
    result = categorizer.categorize("UPI/CR/123456789012/SHAFEE NA/CNRB/x@y/UPI", "shafeena", "Income")
    assert result.category == "Income" and result.source == "default"


def test_a_name_split_by_the_pdf_wrap_still_matches_the_dictionary(categorizer):
    result = categorizer.categorize("UPI/DR/JIOHOTS TAR", make_payee_key("JIOHOTS TAR"), "Expense")
    assert (result.category, result.source) == ("Entertainment", "dictionary")
    assert result.confidence >= 0.7 and not result.needs_review


def test_two_merchants_with_one_name_and_different_categories_are_not_trusted():
    a = SimpleNamespace(merchant_name="Foo Mart", normalized_name="foo mart", category="Groceries", aliases="")
    b = SimpleNamespace(merchant_name="Foomart", normalized_name="foomart", category="Shopping", aliases="")
    assert MerchantMatcher([a, b])._match_truncated("foomart") is None


def test_a_short_name_is_still_not_matched_as_a_whole_name():
    a = SimpleNamespace(merchant_name="Abc Dee", normalized_name="abc dee", category="Groceries", aliases="")
    assert MerchantMatcher([a])._match_truncated("abcdee") is None      # 6 letters: under the minimum


def test_weak_guesses_from_first_names_are_still_only_suggestions(categorizer):
    for text, key in (("UPI/DR/GOKUL KR", "gokulkr"), ("UPI/DR/LOTUS MED", "lotusmed")):
        assert categorizer.categorize(text, key, "Expense").needs_review
