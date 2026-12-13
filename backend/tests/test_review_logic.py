from datetime import date
from decimal import Decimal
from types import SimpleNamespace

from app.services.review_logic import group_for_review, summarize_categorization


def tx(id, payee, amount, direction="Expense", category="Others", source="default",
       confidence=0.2, day=1, import_source="PDF"):
    return SimpleNamespace(
        id=id, payee=payee, amount=Decimal(str(amount)), transaction_type=direction,
        category=category, category_source=source, confidence=Decimal(str(confidence)),
        date=date(2026, 10, day), source=import_source,
    )


def test_groups_by_payee_and_direction_biggest_first():
    rows = [
        tx(1, "Gravity", 100, day=1),
        tx(2, "GRAVITY", 150, day=5),
        tx(3, "Gravity", 50, day=9),
        tx(4, "Yazin", 500),
        tx(5, "Yazin", 20, direction="Income"),      # same name, other direction: its own group
        tx(6, None, 30),                              # no payee: only counted
    ]
    result = group_for_review(rows)

    assert result["ungrouped"] == 1
    assert result["total_needing_review"] == 6
    first = result["groups"][0]
    assert first["payee"] == "Gravity"                # most common spelling
    assert first["count"] == 3
    assert first["total_amount"] == 300.0
    assert first["example_transaction_id"] == 3       # newest
    assert first["transaction_ids"] == [1, 2, 3]
    assert first["first_date"] == date(2026, 10, 1)
    assert first["last_date"] == date(2026, 10, 9)
    assert len(result["groups"]) == 3                 # Gravity, Yazin out, Yazin in


def test_line_wrap_spelling_lands_in_the_same_group():
    result = group_for_review([tx(1, "SREERAG K", 10), tx(2, "SREERAGK", 10), tx(3, "Sreerag  K", 10)])
    assert len(result["groups"]) == 1
    assert result["groups"][0]["count"] == 3


def test_ties_are_ordered_by_total_amount():
    result = group_for_review([tx(1, "A", 10), tx(2, "B", 900)])
    assert [g["payee"] for g in result["groups"]] == ["B", "A"]


def test_suggested_category_is_the_most_common_one():
    rows = [tx(1, "Shop", 10, category="Shopping", confidence=0.5),
            tx(2, "Shop", 10, category="Shopping", confidence=0.5),
            tx(3, "Shop", 10, category="Others")]
    assert group_for_review(rows)["groups"][0]["suggested_category"] == "Shopping"


def test_empty_input():
    result = group_for_review([])
    assert result == {"groups": [], "ungrouped": 0, "total_needing_review": 0}


def test_report_counts():
    rows = [
        tx(1, "Gravity", 100, category="Food & Dining", source="memory", confidence=1.0),
        tx(2, "Swiggy", 200, category="Food & Dining", source="dictionary", confidence=0.9),
        tx(3, "Yazin", 50),                                              # default, needs review
        tx(4, "Yazin", 60),
        tx(5, "Ann", 70, category="Personal & Gifts", source="user", confidence=1.0),
        tx(6, "Maybe", 80, category="Shopping", source="dictionary", confidence=0.5),   # guess
    ]
    report = summarize_categorization(rows)

    assert report["total"] == 6
    assert report["by_category_source"]["default"]["count"] == 2
    assert report["by_category_source"]["user"]["count"] == 1
    assert report["confirmed_by_user"] == 1
    assert report["automatic_confident"]["count"] == 2        # memory + confident dictionary
    assert report["automatic_any"]["count"] == 3              # includes the 0.5 guess
    assert report["needs_review"]["count"] == 3               # two defaults + the guess
    assert report["needs_review"]["share"] == 0.5
    assert report["top_unreviewed_payees"][0]["payee"] == "Yazin"
    assert report["top_unreviewed_payees"][0]["count"] == 2
    assert "coverage" in report["note"]


def test_report_with_no_transactions():
    report = summarize_categorization([])
    assert report["total"] == 0
    assert report["needs_review"] == {"count": 0, "share": 0.0}
    assert report["top_unreviewed_payees"] == []


# --- accuracy of the first guess ---------------------------------------------------------

from app.services.review_logic import measure_accuracy


def checked(id, predicted, final, source="dictionary", confidence=0.9):
    t = tx(id, f"P{id}", 10, category=final, source="user", confidence=1.0)
    t.predicted_category = predicted
    t.predicted_source = source
    t.predicted_confidence = Decimal(str(confidence))
    return t


def test_accuracy_counts_only_user_checked_rows_with_a_prediction():
    rows = [
        checked(1, "Food & Dining", "Food & Dining"),                 # right
        checked(2, "Shopping", "Groceries"),                          # wrong
        tx(3, "Nobody", 10),                                          # never checked
        tx(4, "Old", 10, source="user", confidence=1.0),             # checked but no stored guess
    ]
    result = measure_accuracy(rows)
    assert result["checked"] == 2
    assert result["correct"] == 1
    assert result["accuracy"] == 0.5
    assert result["enough_data"] is False


def test_accuracy_is_split_by_layer_and_confidence():
    rows = [
        checked(1, "A", "A", source="memory", confidence=1.0),
        checked(2, "A", "B", source="default", confidence=0.2),
        checked(3, "A", "B", source="default", confidence=0.2),
        checked(4, "A", "A", source="dictionary", confidence=0.8),
    ]
    result = measure_accuracy(rows)
    assert result["by_predicted_source"]["memory"]["accuracy"] == 1.0
    assert result["by_predicted_source"]["default"]["accuracy"] == 0.0
    assert result["by_predicted_confidence"]["below_0.7"]["checked"] == 2
    assert result["by_predicted_confidence"]["0.7_to_0.9"]["accuracy"] == 1.0
    assert result["by_predicted_confidence"]["0.9_and_up"]["accuracy"] == 1.0


def test_accuracy_with_nothing_checked():
    result = measure_accuracy([tx(1, "A", 10)])
    assert result["checked"] == 0
    assert result["accuracy"] is None


def test_enough_data_flag_flips_at_thirty():
    rows = [checked(i, "A", "A") for i in range(30)]
    assert measure_accuracy(rows)["enough_data"] is True


def test_report_includes_accuracy():
    report = summarize_categorization([checked(1, "A", "A")])
    assert report["accuracy"]["checked"] == 1
