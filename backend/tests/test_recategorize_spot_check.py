import csv
from datetime import date
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.services.categorization_service import Categorizer, MerchantMatcher
from app.services.memory_logic import propagate_category, set_system_answer
from app.services.recategorize_logic import recategorize
from app.services.review_logic import measure_accuracy
from app.services.spot_check_logic import check_confirm, pick_spot_check


@pytest.fixture(scope="module")
def dictionary_rows():
    path = Path(__file__).resolve().parents[1] / "app" / "data" / "merchant_dictionary.csv"
    with open(path, newline="", encoding="utf-8-sig") as f:
        return [SimpleNamespace(merchant_name=r["merchant_name"], normalized_name=r["normalized_name"],
                                category=r["category"], aliases=r["aliases"]) for r in csv.DictReader(f)]


def row(i, description, payee, direction="Expense", category="Others", source="default", confidence="0.2",
        day=1, amount="100"):
    return SimpleNamespace(
        id=i, description=description, payee=payee, transaction_type=direction, category=category,
        category_source=source, confidence=Decimal(confidence), category_reason="old", date=date(2026, 9, day),
        amount=Decimal(amount), predicted_category=category, predicted_source=source,
        predicted_confidence=Decimal(confidence),
    )


# ---------- recategorize ----------

def test_preview_changes_nothing(dictionary_rows):
    c = Categorizer(MerchantMatcher(dictionary_rows), {("gravityf", "Expense"): "Healthcare"})
    rows = [row(1, "UPI/DR/GRAVIT Y F", "GRAVIT Y F")]
    summary = recategorize(rows, c, apply=False)
    assert summary["applied"] is False and summary["changed_category"] == 1
    assert rows[0].category == "Others" and rows[0].category_source == "default"


def test_apply_gives_old_rows_the_new_memory_and_records_it_as_the_prediction(dictionary_rows):
    c = Categorizer(MerchantMatcher(dictionary_rows), {("gravityf", "Expense"): "Healthcare"})
    rows = [row(1, "UPI/DR/GRAVIT Y F", "GRAVIT Y F")]
    summary = recategorize(rows, c, apply=True)
    t = rows[0]
    assert (t.category, t.category_source, float(t.confidence)) == ("Healthcare", "memory", 1.0)
    assert (t.predicted_category, t.predicted_source) == ("Healthcare", "memory")
    assert t.category_reason.startswith("memory:")
    assert summary["became_confident"] == 1 and summary["became_unsure"] == 0
    assert summary["examples"][0] == {"id": 1, "description": "UPI/DR/GRAVIT Y F", "from": "Others",
                                      "to": "Healthcare", "reason": t.category_reason}


def test_your_own_answers_are_never_touched(dictionary_rows):
    c = Categorizer(MerchantMatcher(dictionary_rows), {("gravityf", "Expense"): "Healthcare"})
    mine = row(1, "UPI/DR/GRAVIT Y F", "GRAVIT Y F", category="Shopping", source="user", confidence="1.000")
    summary = recategorize([mine], c, apply=True)
    assert summary["checked"] == 0
    assert (mine.category, mine.category_source) == ("Shopping", "user")


def test_a_new_rule_reaches_rows_imported_before_it_existed(dictionary_rows):
    c = Categorizer(MerchantMatcher(dictionary_rows), {})
    text = "UPI/REV/127297290285/FADI AMAN/CNRB/x@y/UPI"
    old = row(1, text, "FADI AMAN", direction="Income", category="Income", source="default", confidence="0.6")
    recategorize([old], c, apply=True)
    assert (old.category, old.source if hasattr(old, "source") else old.category_source) == ("Refunds", "rule")


def test_a_row_that_gets_less_sure_is_counted(dictionary_rows):
    c = Categorizer(MerchantMatcher(dictionary_rows), {})                    # memory forgotten
    stale = row(1, "UPI/DR/GRAVIT Y F", "GRAVIT Y F", category="Healthcare", source="memory", confidence="1.000")
    summary = recategorize([stale], c, apply=False)
    assert summary["became_unsure"] == 1 and summary["became_confident"] == 0


def test_examples_are_capped(dictionary_rows):
    c = Categorizer(MerchantMatcher(dictionary_rows), {("gravityf", "Expense"): "Healthcare"})
    rows = [row(i, "UPI/DR/GRAVIT Y F", "GRAVIT Y F") for i in range(1, 60)]
    summary = recategorize(rows, c)
    assert summary["changed_category"] == 59 and len(summary["examples"]) == 25


# ---------- propagation now records the prediction ----------

def test_propagated_rows_record_memory_as_their_prediction():
    rows = [row(1, "x", "Gravity F", category="Others", source="default", confidence="0.2")]
    assert propagate_category(rows, "gravityf", "Healthcare") == 1
    assert (rows[0].predicted_category, rows[0].predicted_source) == ("Healthcare", "memory")


def test_confirming_a_wrong_memory_row_is_counted_against_memory_not_default():
    t = row(1, "x", "Gravity F", category="Others", source="default", confidence="0.2")
    set_system_answer(t, "Healthcare", "memory", Decimal("1.000"), "memory: ...")
    t.category, t.category_source = "Groceries", "user"                        # you correct it
    report = measure_accuracy([t])
    assert "memory" in report["by_predicted_source"] and "default" not in report["by_predicted_source"]
    assert report["correct"] == 0


# ---------- spot check ----------

def test_only_confident_system_answers_are_sampled():
    rows = [
        row(1, "a", "Anna", category="Food & Dining", source="memory", confidence="1.000"),
        row(2, "b", "Bob", category="Utilities", source="dictionary", confidence="0.9"),
        row(3, "c", "Cat", category="Others", source="default", confidence="0.2"),
        row(4, "d", "Dan", category="Shopping", source="dictionary", confidence="0.6"),
        row(5, "e", "Eve", category="Income", source="user", confidence="1.000"),
        row(6, None, None, category="Income", source="rule", confidence="0.9", direction="Income"),
    ]
    picked = pick_spot_check(rows, 30, seed=1)
    assert sorted(p["id"] for p in picked) == [1, 2, 6]


def test_one_row_per_payee_newest_with_the_row_count():
    rows = [row(i, "x", "Anna", category="Food & Dining", source="memory", confidence="1.000", day=i)
            for i in range(1, 6)]
    rows.append(row(9, "y", "Anna", direction="Income", category="Transfers", source="memory", confidence="1.000"))
    picked = {(p["transaction_type"]): p for p in pick_spot_check(rows, 30, seed=1)}
    assert picked["Expense"]["id"] == 5 and picked["Expense"]["rows_with_this_payee"] == 5
    assert picked["Income"]["id"] == 9


def test_sample_size_is_capped_and_seed_repeats():
    rows = [row(i, "x", f"Payee {i}", category="Groceries", source="memory", confidence="1.000") for i in range(1, 150)]
    assert len(pick_spot_check(rows, 30, seed=7)) == 30
    assert len(pick_spot_check(rows, 1000, seed=7)) == 100
    assert pick_spot_check(rows, 10, seed=7) == pick_spot_check(rows, 10, seed=7)
    assert pick_spot_check(rows, 10, seed=7) != pick_spot_check(rows, 10, seed=8)


def test_confirm_skips_rows_you_already_set_and_rejects_unknown_ids():
    mine = row(1, "a", "Anna", category="Food & Dining", source="user", confidence="1.000")
    auto = row(2, "b", "Bob", category="Utilities", source="memory", confidence="1.000")
    to_confirm, skipped = check_confirm([mine, auto], [1, 2])
    assert [t.id for t in to_confirm] == [2] and skipped == 1
    with pytest.raises(LookupError):
        check_confirm([mine], [1, 99])


def test_a_spot_check_can_be_limited_to_one_layer():
    rows = [
        row(1, "a", "Anna", category="Food & Dining", source="memory", confidence="1.000"),
        row(2, "b", "Bob", category="Utilities", source="dictionary", confidence="0.8"),
        row(3, "c", "Cat", category="Cash Withdrawal", source="rule", confidence="0.85"),
    ]
    assert [p["id"] for p in pick_spot_check(rows, 30, seed=1, source="dictionary")] == [2]
    assert [p["id"] for p in pick_spot_check(rows, 30, seed=1, source="memory")] == [1]
    assert sorted(p["id"] for p in pick_spot_check(rows, 30, seed=1)) == [1, 2, 3]
