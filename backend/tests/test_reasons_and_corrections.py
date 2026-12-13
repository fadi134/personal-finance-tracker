import csv
from datetime import date
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.services.categorization_service import Categorizer, CategoryResult, MerchantMatcher
from app.services.correction_logic import YOU_SET_THIS, build_correction, summarize_corrections
from app.services.memory_logic import propagate_category
from app.services.review_logic import group_for_review


@pytest.fixture(scope="module")
def dictionary_rows():
    path = Path(__file__).resolve().parents[1] / "app" / "data" / "merchant_dictionary.csv"
    with open(path, newline="", encoding="utf-8-sig") as f:
        return [
            SimpleNamespace(merchant_name=r["merchant_name"], normalized_name=r["normalized_name"],
                            category=r["category"], aliases=r["aliases"])
            for r in csv.DictReader(f)
        ]


def make(dictionary_rows, memory=None):
    return Categorizer(MerchantMatcher(dictionary_rows), memory or {})


# ---------- reasons ----------

def test_every_layer_gives_a_reason(dictionary_rows):
    c = make(dictionary_rows, {("shahnash", "Income"): "Personal & Gifts", ("ravi", "Expense"): "Shared expenses"})

    memory = c.categorize("UPI/CR/1/SHAHNA S H/x", "shahnash", "Income")
    assert memory.source == "memory" and "Personal & Gifts" in memory.reason and memory.reason.startswith("memory:")

    rule = c.categorize("SBINT INTEREST CREDIT", None, "Income")
    assert rule.source == "rule" and rule.reason == "rule: the text contains 'SBINT'"   # first match in the text

    hint = c.categorize("UPI/CR/1/RAVI/x", "ravi", "Income")
    assert hint.source == "hint" and "Shared expenses" in hint.reason

    dictionary = c.categorize("UPI/DR/1/SWIGGY/x", "swiggy", "Expense")
    assert dictionary.source == "dictionary" and "Swiggy" in dictionary.reason

    default = c.categorize("UPI/DR/1/RANDOM PERSON/x", "randomperson", "Expense")
    assert default.source == "default" and default.reason.startswith("default:")


def test_a_weak_dictionary_match_says_so(dictionary_rows):
    c = make(dictionary_rows)
    result = c.categorize("FLIPKARTPAYMENTSGURGAO", "flipkartpaymentsgurgao", "Expense")
    if result.source == "dictionary" and result.confidence < 0.7:
        assert "weak match" in result.reason


def test_prefix_memory_hint_has_a_reason(dictionary_rows):
    c = make(dictionary_rows, {("annsrestaurant", "Expense"): "Food & Dining"})
    result = c.categorize("UPI/DR/1/ANNS REST/x", "annsrest", "Expense")
    assert result.source == "hint" and "similar" in result.reason


def test_result_without_a_reason_still_works():
    assert CategoryResult("Others", "default", 0.2).reason == ""


def test_propagated_rows_say_why():
    rows = [SimpleNamespace(payee="Gravity F", category="Others", category_source="default",
                            confidence=Decimal("0.2"), category_reason="default: nothing")]
    assert propagate_category(rows, "gravityf", "Healthcare") == 1
    assert rows[0].category_reason == "memory: you categorized this payee as Healthcare"


def test_review_group_carries_the_newest_rows_reason():
    def row(i, reason):
        return SimpleNamespace(id=i, payee="Gravity F", transaction_type="Expense", date=date(2026, 9, i),
                               amount=Decimal("100"), category="Others", category_reason=reason)
    view = group_for_review([row(1, "old"), row(2, "newest")])
    assert view["groups"][0]["reason"] == "newest"


# ---------- correction log ----------

def txn(**kw):
    base = dict(id=7, payee="Gravity F", description="UPI/DR/1/GRAVITY F/x", amount=Decimal("1500.00"),
                transaction_type="Expense", category="Others", category_source="default",
                predicted_category="Others", predicted_source="default", predicted_confidence=Decimal("0.200"))
    base.update(kw)
    return SimpleNamespace(**base)


def test_changing_a_wrong_guess_is_logged():
    record = build_correction(txn(), "Healthcare", "edit")
    assert record["changed"] is True
    assert (record["old_category"], record["new_category"]) == ("Others", "Healthcare")
    assert record["predicted_source"] == "default" and record["payee_key"] == "gravityf"
    assert record["amount"] == Decimal("1500.00") and record["via"] == "edit"


def test_confirming_a_right_guess_is_logged_as_not_changed():
    record = build_correction(txn(category="Healthcare", category_source="dictionary",
                                  predicted_category="Healthcare"), "Healthcare", "group")
    assert record["changed"] is False and record["via"] == "group"


def test_repeating_your_own_answer_adds_nothing():
    assert build_correction(txn(category="Healthcare", category_source="user"), "Healthcare", "edit") is None


def test_changing_your_own_answer_is_logged():
    record = build_correction(txn(category="Healthcare", category_source="user"), "Personal & Gifts", "edit")
    assert record["changed"] is True and record["old_source"] == "user"


def test_the_log_is_built_before_the_row_changes():
    t = txn()
    record = build_correction(t, "Healthcare", "edit")
    t.category = "Healthcare"
    assert record["old_category"] == "Others"          # a snapshot, not a live view


def test_rows_without_a_prediction_still_log():
    t = SimpleNamespace(id=1, payee=None, description="x", amount=5, transaction_type="Expense",
                        category=None, category_source=None)
    record = build_correction(t, "Others", "edit")
    assert record["payee_key"] in (None, "") and record["predicted_category"] is None


def test_summary_counts_and_top_changes():
    rows = [SimpleNamespace(changed=c, old_category=o, new_category=n) for c, o, n in [
        (True, "Others", "Healthcare"), (True, "Others", "Healthcare"), (True, "Shopping", "Groceries"),
        (False, "Food & Dining", "Food & Dining"),
    ]]
    summary = summarize_corrections(rows)
    assert (summary["total"], summary["confirmed_guess"], summary["changed_guess"]) == (4, 1, 3)
    assert summary["most_common_changes"][0] == {"from": "Others", "to": "Healthcare", "count": 2}


def test_empty_summary():
    assert summarize_corrections([]) == {
        "total": 0, "confirmed_guess": 0, "changed_guess": 0, "most_common_changes": []}


def test_marker_text():
    assert YOU_SET_THIS == "you set this category"
