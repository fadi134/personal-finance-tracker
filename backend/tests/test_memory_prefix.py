import csv
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.services.categorization_service import Categorizer, MerchantMatcher


@pytest.fixture(scope="module")
def matcher():
    path = Path(__file__).resolve().parents[1] / "app" / "data" / "merchant_dictionary.csv"
    with open(path, newline="", encoding="utf-8-sig") as f:
        return MerchantMatcher([
            SimpleNamespace(merchant_name=r["merchant_name"], normalized_name=r["normalized_name"],
                            category=r["category"], aliases=r["aliases"])
            for r in csv.DictReader(f)
        ])


def ask(matcher, memory, key, direction="Expense", description="UPI/DR/123456789012/X/BANK/x@y/pay"):
    return Categorizer(matcher, memory).categorize(description, key, direction)


def test_truncated_name_from_another_bank_matches_by_prefix(matcher):
    memory = {("annsrest", "Expense"): "Food & Dining"}
    result = ask(matcher, memory, "annsres")                      # SBI cut the name one letter earlier
    assert (result.category, result.source) == ("Food & Dining", "hint")
    assert result.needs_review                                    # a suggestion, not a certainty

    assert ask(matcher, {("annsres", "Expense"): "Food & Dining"}, "annsrest").category == "Food & Dining"


def test_exact_memory_still_wins_and_is_certain(matcher):
    memory = {("annsrest", "Expense"): "Food & Dining", ("annsres", "Expense"): "Groceries"}
    result = ask(matcher, memory, "annsres")
    assert (result.category, result.source, result.confidence) == ("Groceries", "memory", 1.0)


def test_short_names_are_not_matched(matcher):
    assert ask(matcher, {("annabel", "Expense"): "Shopping"}, "ann").source == "default"
    assert ask(matcher, {("ann", "Expense"): "Shopping"}, "annabel").source == "default"


def test_much_longer_name_is_a_different_payee(matcher):
    memory = {("rahulk", "Expense"): "Shopping"}
    assert ask(matcher, memory, "rahulkumarsharma").source == "default"      # 16 > 2 x 6
    assert ask(matcher, memory, "rahulkumar").category == "Shopping"          # 10 <= 12


def test_conflicting_remembered_names_give_no_guess(matcher):
    memory = {("vimaljyo", "Expense"): "Shopping", ("vimaljyoth", "Expense"): "Food & Dining"}
    assert ask(matcher, memory, "vimaljyothi").source == "default"


def test_other_direction_is_ignored(matcher):
    memory = {("annsrest", "Income"): "Refunds"}
    assert ask(matcher, memory, "annsres", direction="Expense").source == "default"


def test_confident_dictionary_match_beats_a_prefix_guess(matcher):
    memory = {("swiggyim", "Expense"): "Shopping"}                # related to 'swiggy' by prefix
    result = ask(matcher, memory, "swiggy", description="UPI/DR/123456789012/SWIGGY/YESB/swiggy@ybl/order")
    assert result.source == "dictionary"
    assert result.category == "Food & Dining"


def test_prefix_guess_beats_a_weak_dictionary_match(matcher):
    memory = {("zomatoxx", "Income"): "Personal & Gifts"}
    result = ask(matcher, memory, "zomato", direction="Income",
                 description="UPI/CR/123456789012/ZOMATO/YESB/z@ybl/x")
    assert result.category == "Personal & Gifts"                  # dictionary only says Refunds at 0.5
    assert result.source == "hint"


def test_no_payee_key_means_no_prefix_lookup(matcher):
    assert ask(matcher, {("annsrest", "Expense"): "Food & Dining"}, None).source == "default"
