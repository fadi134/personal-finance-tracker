import csv
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.constants.categories import CATEGORIES, category_allowed
from app.parsers.base import build_details, make_payee_key, stable_payee
from app.parsers.csv_parser import parse_csv
from app.services.categorization_service import Categorizer, MerchantMatcher


# --- stable label and key for rows that are not UPI -------------------------------------

def test_reference_numbers_do_not_change_the_key():
    a = "NEFT CR-SBI3262640001663- SBIN0004069-EC NEFT PARKING BGL A/C -- RDA/ATTN/NREAC/GLS//FOREI GN INWARDREMITTANCE//"
    b = "NEFT CR-SBI9999999999999- SBIN0004069-EC NEFT PARKING BGL A/C -- RDA/ATTN/NREAC/GLS//FOREIGN INWARDREMITTANCE//"
    label_a, key_a = stable_payee(a)
    label_b, key_b = stable_payee(b)
    assert key_a == key_b                      # a different UTR and a different line wrap
    assert "SBI3262640001663" not in label_a
    assert make_payee_key(label_a) == key_a    # the key can always be rebuilt from the stored label


def test_dates_and_months_do_not_change_the_key():
    q1 = stable_payee("SBINT FOR THE PERIOD FROM28-JUN-26 TO 27-SEP-26")
    q2 = stable_payee("SBINT FOR THE PERIOD FROM28-SEP-26 TO 27-DEC-26")
    assert q1 == q2 and q1[1]


def test_card_style_row_keeps_the_merchant_and_drops_time_and_ids():
    label, key = stable_payee("FLIPKARTPAYMENTSGURGAO NHRIN-19/09/26 11:52:39/6449")
    assert label == "FLIPKARTPAYMENTSGURGAO NHRIN"


def test_only_generic_words_give_no_payee():
    for text in ("NEFT CR-SBI123456789- SBIN0004069-", "TRANSFER FROM 12345", "CHQ DEP 123456", "BY CASH 5000", ""):
        assert stable_payee(text) == (None, None), text


def test_short_keys_are_refused():
    assert stable_payee("ABC 123") == (None, None)


def test_different_payers_get_different_keys():
    assert stable_payee("ACH D- BAJAJ FINANCE LTD-1234567")[1] != stable_payee("ACH D- HDFC LIFE INSURANCE-7654321")[1]


# --- build_details ----------------------------------------------------------------------

def test_upi_rows_are_unchanged():
    description, payee, key, ref = build_details("UPI/DR/129783728680/LEKHA T/FDRL/**HAT01@FBL/UPI//HDF52C")
    assert payee == "LEKHA T" and key == "lekhat" and ref == "129783728680"


def test_non_upi_rows_get_a_payee_but_no_reference():
    description, payee, key, ref = build_details("SMS CHARGES ON ACTUAL BASIS")
    assert description == "SMS CHARGES ON ACTUAL BASIS"      # the description itself is untouched
    assert payee == "SMS CHARGES ON ACTUAL BASIS"
    assert key == "smschargesonactualbasis"
    assert ref is None


# --- csv --------------------------------------------------------------------------------

def test_csv_non_upi_description_is_kept_but_gets_a_payee():
    data = b"""date,description,amount,transaction_type
2026-10-01,SMS CHARGES ON ACTUAL BASIS,84,Expense
2026-10-02,Lunch with team 123,250,Expense
"""
    rows = parse_csv(data).rows
    assert rows[0].description == "SMS CHARGES ON ACTUAL BASIS"
    assert rows[0].payee_key == "smschargesonactualbasis"
    assert rows[0].external_ref is None
    assert rows[1].description == "Lunch with team 123"        # untouched, even though a label is derived


# --- bank charges -----------------------------------------------------------------------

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


def test_bank_charge_rule(categorizer):
    result = categorizer.categorize("SMS CHARGES ON ACTUAL BASIS", "smschargesonactualbasis", "Expense")
    assert (result.category, result.source) == ("Bank Charges & Fees", "rule")
    assert not result.needs_review


def test_atm_fee_is_a_fee_not_cash(categorizer):
    assert categorizer.categorize("ATM FEE FOR OTHER BANK", None, "Expense").category == "Bank Charges & Fees"
    assert categorizer.categorize("ATM WDL 1234 KOCHI", None, "Expense").category == "Cash Withdrawal"


def test_bank_charges_exist_only_as_an_expense_category():
    assert "Bank Charges & Fees" in CATEGORIES
    assert category_allowed("Bank Charges & Fees", "Expense")
    assert not category_allowed("Bank Charges & Fees", "Income")


def test_income_is_never_a_bank_charge(categorizer):
    assert categorizer.categorize("SMS CHARGES REVERSAL", None, "Income").category != "Bank Charges & Fees"


# --- a long label is not a cut-off name ---------------------------------------------------

def test_long_key_is_not_matched_as_a_cut_off_name():
    merchant = SimpleNamespace(merchant_name="Abcdefghijklmnopqrstuvwxyzabcd", normalized_name="abcdefghijklmnopqrstuvwxyzabcd",
                               category="Shopping", aliases="")
    matcher = MerchantMatcher([merchant])
    assert matcher.match("zzz", "abcdefghijklmnopqr") is not None       # 18 chars: a cut name of a 30-char one
    assert matcher.match("zzz", "abcdefghijklmnopqrstu") is None        # 21 chars: too long to be one
