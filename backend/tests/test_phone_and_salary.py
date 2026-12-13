import csv
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.parsers.base import make_payee_key, stable_payee
from app.services.categorization_service import Categorizer, MerchantMatcher


def test_phone_number_is_the_payer_when_nothing_else_names_them():
    a = stable_payee("IMPS/P2A/412345678901/9876543210")
    b = stable_payee("IMPS/P2A/430011223344/9876543210")      # same person, different reference
    c = stable_payee("IMPS/P2A/430011223344/9123456780")      # another person
    assert a[1] and a == b
    assert a[1] != c[1]
    assert "9876543210" in a[0]
    assert make_payee_key(a[0]) == a[1]


def test_a_name_wins_over_a_phone_number():
    label, key = stable_payee("IMPS-427812345678-RAHUL SHARMA-9876543210")
    assert label == "IMPS RAHUL SHARMA"
    assert "9876543210" not in label


def test_a_long_reference_is_not_mistaken_for_a_phone_number():
    assert stable_payee("IMPS/P2A/912345678901/") == (None, None)     # 12 digits, contains a 10-digit run
    assert stable_payee("IMPS/P2A/98765432101/") == (None, None)      # 11 digits


def test_numbers_that_cannot_be_mobiles_are_ignored():
    assert stable_payee("ACH D 1234567890") == (None, None)           # starts with 1


# --- salary -----------------------------------------------------------------------------

@pytest.fixture(scope="module")
def matcher():
    path = Path(__file__).resolve().parents[1] / "app" / "data" / "merchant_dictionary.csv"
    with open(path, newline="", encoding="utf-8-sig") as f:
        return MerchantMatcher([
            SimpleNamespace(merchant_name=r["merchant_name"], normalized_name=r["normalized_name"],
                            category=r["category"], aliases=r["aliases"])
            for r in csv.DictReader(f)
        ])


def test_salary_credit_is_income_without_asking(matcher):
    result = Categorizer(matcher, {}).categorize(
        "NEFT CR-HDFC0000123-ACME TECHNOLOGIES PVT LTD-SALARY SEP 2026", "x" * 12, "Income")
    assert (result.category, result.source) == ("Income", "rule")
    assert not result.needs_review


def test_salary_paid_out_is_not_income(matcher):
    result = Categorizer(matcher, {}).categorize("SALARY PAID TO STAFF", None, "Expense")
    assert result.category != "Income"


def test_your_own_answer_beats_the_salary_rule(matcher):
    memory = {("acmetechnologies", "Income"): "Personal & Gifts"}
    result = Categorizer(matcher, memory).categorize("NEFT CR-ACME-SALARY", "acmetechnologies", "Income")
    assert (result.category, result.source) == ("Personal & Gifts", "memory")
