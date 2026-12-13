from datetime import date
from decimal import Decimal
from types import SimpleNamespace

import pytest

from app.schemas.transaction import ReviewGroupsResponse
from app.services.review_logic import build_review_view, find_batches, group_for_review


def tx(id, payee, amount=50, direction="Expense", day=17, category="Others"):
    return SimpleNamespace(id=id, payee=payee, amount=Decimal(str(amount)), transaction_type=direction,
                           category=category, category_source="default", date=date(2026, 9, day))


# --- sort -------------------------------------------------------------------------------

def rows_for_sort():
    return [tx(1, "BIGONE", 17500)] + [tx(i, "SMALLPAYEE", 50) for i in range(2, 7)]


def test_sort_by_count_is_the_default():
    groups = group_for_review(rows_for_sort())["groups"]
    assert [g["payee"] for g in groups] == ["SMALLPAYEE", "BIGONE"]


def test_sort_by_amount_puts_the_money_first():
    groups = group_for_review(rows_for_sort(), sort="amount")["groups"]
    assert [g["payee"] for g in groups] == ["BIGONE", "SMALLPAYEE"]


def test_unknown_sort_is_refused():
    with pytest.raises(ValueError, match="sort must be"):
        group_for_review([], sort="newest")


# --- batches ----------------------------------------------------------------------------

def six_people():
    return [tx(i, name) for i, name in enumerate(["LEKHA T", "JALEEL FO", "LITHIN N K", "MUSTHA FA", "RAMACH AND", "SHIHAB"], 1)]


def test_same_day_same_amount_to_several_people_is_a_batch():
    batches = find_batches(six_people())
    assert len(batches) == 1
    b = batches[0]
    assert b["count"] == 6 and b["amount"] == 50.0 and b["total_amount"] == 300.0
    assert b["transaction_ids"] == [1, 2, 3, 4, 5, 6]
    assert b["date"] == date(2026, 9, 17) and b["direction"] == "Expense"
    assert set(b["payees"]) == {"LEKHA T", "JALEEL FO", "LITHIN N K", "MUSTHA FA", "RAMACH AND", "SHIHAB"}


def test_two_payees_is_not_a_batch():
    assert find_batches([tx(1, "A PERSON"), tx(2, "B PERSON")]) == []


def test_one_payee_paid_three_times_is_not_a_batch():
    assert find_batches([tx(1, "GRAVITY F"), tx(2, "GRAVITY F"), tx(3, "GRAVITY F")]) == []


def test_two_spellings_of_one_payee_do_not_count_twice():
    rows = [tx(1, "ANNS REST"), tx(2, "ANNS RES"), tx(3, "OTHER PERSON")]
    assert find_batches(rows) == []                        # that is 2 payees, not 3


def test_different_amount_day_or_direction_stay_apart():
    rows = six_people()
    rows[0].amount = Decimal("60")
    rows[1].date = date(2026, 9, 18)
    rows[2].transaction_type = "Income"
    batches = find_batches(rows)
    assert len(batches) == 1                               # the three left that still match form a batch
    assert batches[0]["transaction_ids"] == [4, 5, 6]      # the changed ones are not pulled in


def test_rows_without_a_payee_are_ignored():
    rows = six_people()
    for r in rows[:4]:
        r.payee = None
    assert find_batches(rows) == []


def test_biggest_batch_first():
    big = six_people()
    small = [tx(20 + i, n, amount=10) for i, n in enumerate(["AAAAAA", "BBBBBB", "CCCCCC"])]
    assert [b["count"] for b in find_batches(small + big)] == [6, 3]


def test_view_has_groups_and_batches_and_matches_the_schema():
    view = build_review_view(six_people(), sort="amount")
    assert len(view["groups"]) == 6 and len(view["batches"]) == 1
    ReviewGroupsResponse(**view)


def test_empty_view():
    assert build_review_view([]) == {"groups": [], "ungrouped": 0, "total_needing_review": 0, "batches": []}
