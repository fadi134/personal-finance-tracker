from datetime import date
from decimal import Decimal
from types import SimpleNamespace

from app.services.manual_match_logic import (
    find_manual_match, find_possible_duplicate, is_manual, merge_into_manual,
)


def manual(i, day, amount, direction="Expense", description="Lunch", category="Food & Dining",
           category_source="user", notes=None, source="Manual"):
    return SimpleNamespace(id=i, date=date(2026, 9, day), amount=Decimal(str(amount)), transaction_type=direction,
                           description=description, category=category, category_source=category_source,
                           notes=notes, source=source, external_ref=None, raw_description=None,
                           payee=None, balance=None)


def bank(day, amount, direction="Expense", description="UPI/DR/ANNS REST", ref="123456789012"):
    return SimpleNamespace(date=date(2026, 9, day), amount=Decimal(str(amount)), transaction_type=direction,
                           description=description, raw_description="raw text", payee="ANNS REST",
                           balance=Decimal("5000.00"), external_ref=ref, category=None)


# ---------- matching ----------

def test_same_day_amount_and_direction_match():
    mine = manual(1, 10, 250)
    assert find_manual_match(bank(10, 250), [mine]) is mine


def test_a_bank_that_posts_a_day_later_still_matches_but_two_days_does_not():
    mine = manual(1, 10, 250)
    assert find_manual_match(bank(11, 250), [mine]) is mine
    assert find_manual_match(bank(9, 250), [mine]) is mine
    assert find_manual_match(bank(12, 250), [mine]) is None


def test_a_different_amount_or_direction_never_matches():
    mine = manual(1, 10, 250)
    assert find_manual_match(bank(10, 251), [mine]) is None
    assert find_manual_match(bank(10, 250, direction="Income"), [mine]) is None


def test_decimal_and_float_amounts_compare_equal():
    mine = manual(1, 10, "250.00")
    assert find_manual_match(bank(10, 250.0), [mine]) is mine


def test_the_closest_date_wins_then_the_lowest_id():
    early, exact, late = manual(1, 9, 250), manual(2, 10, 250), manual(3, 11, 250)
    assert find_manual_match(bank(10, 250), [early, late, exact]) is exact
    assert find_manual_match(bank(10, 250), [manual(5, 10, 250), manual(4, 10, 250)]).id == 4


def test_each_hand_typed_row_absorbs_only_one_statement_row():
    mine = manual(1, 10, 50)
    used = set()
    first = find_manual_match(bank(10, 50, ref="a"), [mine], used)
    used.add(first.id)
    assert first is mine
    assert find_manual_match(bank(10, 50, ref="b"), [mine], used) is None     # the second tea stays its own row


def test_imported_rows_are_not_offered_as_hand_typed():
    assert is_manual(manual(1, 10, 5))
    assert is_manual(manual(1, 10, 5, source="manual"))
    assert not is_manual(manual(1, 10, 5, source="PDF"))
    imported = manual(1, 10, 5)
    imported.external_ref = "x"
    assert not is_manual(imported)


# ---------- merging ----------

def test_merge_gives_the_row_the_bank_details_and_keeps_what_you_typed_in_notes():
    mine = manual(1, 10, 250, description="Lunch with Ravi", notes="birthday")
    asked_again = merge_into_manual(mine, bank(11, 250), "PDF")
    assert mine.description == "UPI/DR/ANNS REST" and mine.payee == "ANNS REST"
    assert mine.external_ref == "123456789012" and mine.balance == Decimal("5000.00")
    assert mine.date == date(2026, 9, 11) and mine.source == "PDF" and mine.raw_description == "raw text"
    assert mine.notes == "birthday\nEntered as: Lunch with Ravi"
    assert asked_again is False                          # you set the category: kept


def test_an_automatic_category_is_asked_for_again_now_that_the_payee_is_known():
    mine = manual(1, 10, 250, category="Others", category_source="default")
    assert merge_into_manual(mine, bank(10, 250), "PDF") is True


def test_notes_start_with_the_entered_text_when_there_were_none():
    mine = manual(1, 10, 250, description="Lunch", notes=None)
    merge_into_manual(mine, bank(10, 250), "PDF")
    assert mine.notes == "Entered as: Lunch"


def test_nothing_is_added_to_notes_when_you_typed_the_same_text():
    mine = manual(1, 10, 250, description="UPI/DR/ANNS REST", notes=None)
    merge_into_manual(mine, bank(10, 250), "PDF")
    assert mine.notes is None


def test_a_merged_row_is_no_longer_hand_typed_so_a_second_upload_cannot_merge_into_it_again():
    mine = manual(1, 10, 250)
    merge_into_manual(mine, bank(10, 250), "PDF")
    assert not is_manual(mine)
    assert find_manual_match(bank(10, 250), [m for m in [mine] if is_manual(m)]) is None


# ---------- typing a transaction an import already has ----------

def imported(i, day, amount, direction="Expense"):
    t = manual(i, day, amount, direction=direction, source="PDF")
    t.external_ref = f"ref{i}"
    return t


def test_an_imported_twin_is_flagged_when_you_type_it_in():
    twin = imported(7, 10, 250)
    assert find_possible_duplicate([twin], date(2026, 9, 10), Decimal("250"), "Expense") is twin
    assert find_possible_duplicate([twin], date(2026, 9, 11), 250, "Expense") is twin
    assert find_possible_duplicate([twin], date(2026, 9, 13), 250, "Expense") is None


def test_other_hand_typed_rows_are_not_flagged_as_twins():
    assert find_possible_duplicate([manual(7, 10, 250)], date(2026, 9, 10), 250, "Expense") is None


def test_a_different_amount_or_direction_is_not_a_twin():
    twin = imported(7, 10, 250)
    assert find_possible_duplicate([twin], date(2026, 9, 10), 249, "Expense") is None
    assert find_possible_duplicate([twin], date(2026, 9, 10), 250, "Income") is None
