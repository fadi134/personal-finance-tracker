from decimal import Decimal
from types import SimpleNamespace

from app.services.memory_logic import propagate_category


def row(payee, category="Income", source="default", confidence="0.600"):
    return SimpleNamespace(payee=payee, category=category, category_source=source,
                           confidence=None if confidence is None else Decimal(confidence))


def test_confirming_the_same_category_clears_the_other_rows_from_review():
    # the reported bug: income defaults to 'Income' at 0.6; you confirm 'Income' on one row
    others = [row("SHAHNA S H"), row("SHAHNA S H")]
    changed = propagate_category(others, "shahnash", "Income")
    assert changed == 2
    for r in others:
        assert (r.category, r.category_source, r.confidence) == ("Income", "memory", Decimal("1.000"))


def test_a_different_category_is_applied():
    other = row("ANNS REST", category="Others", source="default", confidence="0.200")
    assert propagate_category([other], "annsrest", "Food & Dining") == 1
    assert other.category == "Food & Dining" and other.confidence == Decimal("1.000")


def test_a_dictionary_guess_you_confirm_is_also_cleared():
    other = row("GOKUL KR", category="Groceries", source="dictionary", confidence="0.600")
    assert propagate_category([other], "gokulkr", "Groceries") == 1
    assert other.category_source == "memory"


def test_rows_you_set_by_hand_are_never_touched():
    other = row("ANNS REST", category="Groceries", source="user", confidence="1.000")
    assert propagate_category([other], "annsrest", "Food & Dining") == 0
    assert other.category == "Groceries"


def test_other_payees_are_not_touched():
    other = row("SOMEONE ELSE")
    assert propagate_category([other], "shahnash", "Income") == 0
    assert other.category_source == "default"


def test_already_confirmed_by_memory_is_not_counted_again():
    other = row("SHAHNA S H", source="memory", confidence="1.000")
    assert propagate_category([other], "shahnash", "Income") == 0


def test_a_row_with_no_confidence_is_updated():
    other = row("SHAHNA S H", category="Income", source=None, confidence=None)    # an old manual row
    assert propagate_category([other], "shahnash", "Income") == 1
    assert other.confidence == Decimal("1.000")


def test_spellings_differing_only_in_spaces_and_case_match():
    others = [row("SHAHNA S H"), row("Shahna SH"), row("shahna s h")]
    assert propagate_category(others, "shahnash", "Income") == 3
