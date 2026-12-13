import csv
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.services.categorization_service import Categorizer, MerchantMatcher

DICTIONARY = Path(__file__).resolve().parents[1] / "app" / "data" / "merchant_dictionary.csv"


@pytest.fixture(scope="module")
def merchants():
    with open(DICTIONARY, newline="", encoding="utf-8-sig") as f:
        return [
            SimpleNamespace(
                merchant_name=r["merchant_name"],
                normalized_name=r["normalized_name"],
                category=r["category"],
                aliases=r["aliases"],
            )
            for r in csv.DictReader(f)
        ]


@pytest.fixture(scope="module")
def matcher(merchants):
    return MerchantMatcher(merchants)


def make(matcher, memory=None):
    return Categorizer(matcher, memory or {})


def test_people_are_not_matched_by_substrings(matcher):
    # Personal names must not match incidental merchant substrings.
    c = make(matcher)
    for description in (
        "UPI/DR/SUDHI SH/sudhishara",
        "UPI/DR/ABHINAV/abhinavkri",
        "UPI/DR/VIMAL JYO/**2632A",
        "UPI/DR/DEVANGA N/devanganad",
        "UPI/DR/SHIHAB/**84361",
    ):
        result = c.categorize(description, None, "Expense")
        assert (result.category, result.source) == ("Others", "default"), description
        assert result.needs_review



def test_hp_pay_recognized_by_expanded_dictionary(matcher):
    # HP Pay is now a real dictionary entry, rather than a stray "IR" match.
    # This tests the merchant suggestion, not the actual purpose of the payment.
    description = "UPI/DR/HP PAY D/hppaydirec"
    result = make(matcher).categorize(description, None, "Expense")
    assert (result.category, result.source) == ("Transportation", "dictionary")
    assert matcher.match(description)[0].merchant_name == "HP Pay"


def test_hp_pay_without_entry_does_not_match_incidental_substrings(merchants):
    # Preserve the old negative regression in a dictionary without HP Pay.
    filtered = [m for m in merchants if m.normalized_name.lower() != "hp pay"]
    result = make(MerchantMatcher(filtered)).categorize(
        "UPI/DR/HP PAY D/hppaydirec", None, "Expense"
    )
    assert (result.category, result.source) == ("Others", "default")
    assert result.needs_review


def test_whole_word_merchant_match(matcher):
    result = make(matcher).categorize("UPI/DR/SWIGGY/swiggy", "swiggy", "Expense")
    assert result.source == "dictionary" and result.category == "Food & Dining"
    assert result.confidence >= 0.8


def test_longest_phrase_wins(matcher):
    c = make(matcher)
    assert c.matcher.match("UPI/DR/AMAZON PAY/amazonpay")[0].normalized_name.lower() in ("amazon pay", "amazon")
    # a phrase must beat a shorter word inside it
    hit = c.matcher.match("TATA PLAY FIBER")
    assert hit is not None and "FIBER" in hit[0].normalized_name.upper().replace("FIBRE", "FIBER")


def test_short_keys_do_not_match_inside_names(matcher):
    c = make(matcher)
    assert c.matcher.match("UPI/DR/ANU AI/xyz") is None            # 'AI' is a key, but only as the whole text


def test_memory_beats_dictionary(matcher):
    c = make(matcher, {("swiggy", "Expense"): "Personal & Gifts"})
    result = c.categorize("UPI/DR/SWIGGY/swiggy", "swiggy", "Expense")
    assert (result.category, result.source, result.confidence) == ("Personal & Gifts", "memory", 1.0)


def test_memory_is_per_direction(matcher):
    c = make(matcher, {("sudhish", "Expense"): "Food & Dining"})
    assert c.categorize("UPI/DR/SUDHI SH/x", "sudhish", "Expense").category == "Food & Dining"
    assert c.categorize("UPI/CR/SUDHI SH/x", "sudhish", "Income").category == "Income"


def test_credits(matcher):
    c = make(matcher)
    assert c.categorize("INTEREST CREDIT", None, "Income").category == "Income"
    assert c.categorize("INTEREST CREDIT", None, "Income").source == "rule"
    assert c.categorize("UPI/CR/SHARAJ KG/sharajkkol", "sharajkg", "Income").category == "Income"
    assert c.categorize("UPI/CR/SWIGGY/swiggy", "swiggy", "Income").category == "Refunds"
    assert c.categorize("REFUND FOR ORDER", None, "Income").category == "Refunds"


def test_cash_withdrawal_rule(matcher):
    assert make(matcher).categorize("ATM WDL SOME ROAD", None, "Expense").category == "Cash Withdrawal"
    assert make(matcher).categorize("ATM WDL SOME ROAD", None, "Expense").confidence >= 0.8


def hit(matcher, description, payee_key=None):
    return matcher.match(description, payee_key)


def test_glued_word_matches_the_start_of_a_long_token(matcher):
    found = hit(matcher, "FLIPKARTPAYMENTSGURGAO NHRIN-19/09/26 11:52:39/6449")
    assert found and found[0].merchant_name == "Flipkart" and found[1] < 0.7   # a guess: user confirms


def test_truncated_name_matches_the_start_of_a_dictionary_name(matcher):
    found = hit(matcher, "UPI/DR/Google P/playstore1", "googlep")
    assert found and found[0].merchant_name == "Google Play"


def test_truncation_rule_does_not_match_unrelated_long_names(matcher):
    # 'INDIANI' is the start of a very long dictionary name; that is not a truncation
    assert hit(matcher, "UPI/DR/Indian I/4459447.cc", "indiani") is None
    assert hit(matcher, "UPI/DR/INDIAN IN/**7.CCA", "indianin") is None


def test_entries_without_information_are_never_matched(matcher):
    # 'KGB' (Kerala Gramin Bank) and 'GPAY' are dictionary entries in category Others
    assert hit(matcher, "UPI/DR/SAINUL AB/**16KGB", "sainulab") is None
    assert hit(matcher, "UPI/DR/Google I/gpay.bp.re", "googlei") is None


def test_every_guess_is_flagged_for_review(matcher):
    result = make(matcher).categorize("UPI/DR/Google P/playstore1", "googlep", "Expense")
    assert result.category == "Entertainment" and result.needs_review
