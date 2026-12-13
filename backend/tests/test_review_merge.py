from datetime import date
from decimal import Decimal
from types import SimpleNamespace

import pytest

from app.parsers.base import same_payee
from app.schemas.transaction import ApplyGroupRequest, ReviewGroupsResponse
from app.services.review_logic import check_group, group_for_review


def tx(id, payee, direction="Expense", day=1, source="default", category="Others", amount=10):
    return SimpleNamespace(
        id=id, payee=payee, amount=Decimal(str(amount)), transaction_type=direction,
        category=category, category_source=source, date=date(2026, 10, day),
    )


# --- same_payee --------------------------------------------------------------------------

def test_same_payee_rules():
    assert same_payee("annsrest", "annsrest")
    assert same_payee("annsres", "annsrest")
    assert same_payee("annsrest", "annsres")
    assert not same_payee("ann", "annabel")                 # too short
    assert not same_payee("rahulk", "rahulkumarsharma")     # far longer
    assert not same_payee("", "annsrest") and not same_payee(None, "annsrest")


# --- merged groups -----------------------------------------------------------------------

def test_two_bank_spellings_are_one_group():
    rows = [tx(1, "ANNS RES", day=1), tx(2, "ANNS RES", day=2),
            tx(3, "ANNS REST", day=3), tx(4, "ANNS REST", day=4), tx(5, "ANNS REST", day=5)]
    result = group_for_review(rows)
    assert len(result["groups"]) == 1
    group = result["groups"][0]
    assert group["count"] == 5
    assert group["payee"] == "ANNS REST"                    # the bigger spelling leads
    assert group["payees"] == ["ANNS REST", "ANNS RES"]
    assert group["transaction_ids"] == [1, 2, 3, 4, 5]
    assert group["example_transaction_id"] == 5


def test_directions_stay_apart():
    rows = [tx(1, "ANNS REST"), tx(2, "ANNS RES", direction="Income")]
    assert len(group_for_review(rows)["groups"]) == 2


def test_different_people_are_not_merged():
    rows = [tx(1, "Ann"), tx(2, "Annabel"), tx(3, "Rahul K"), tx(4, "Rahul Kumar Sharma")]
    assert len(group_for_review(rows)["groups"]) == 4


def test_names_cannot_chain_through_a_middle_one():
    # a~b and b~c, but a and c are not the same payee: c must not be pulled in through b
    rows = ([tx(i, "ABCDEF") for i in range(1, 5)]                 # lead (4 rows)
            + [tx(10, "ABCDEFGHIJKL")]                             # matches the lead
            + [tx(20, "ABCDEFGHIJKLMNOPQRSTUVWX")])                # matches only the middle one
    result = group_for_review(rows)
    assert sorted(g["count"] for g in result["groups"]) == [1, 5]


def test_response_schema_accepts_merged_groups():
    rows = [tx(1, "ANNS RES"), tx(2, "ANNS REST")]
    ReviewGroupsResponse(**group_for_review(rows))


# --- answering a whole group -------------------------------------------------------------

def test_check_group_happy_path_skips_confirmed_rows():
    found = [tx(1, "A", source="default"), tx(2, "A", source="user"), tx(3, "A", source="dictionary")]
    to_update, skipped = check_group(found, [1, 2, 3], "Food & Dining")
    assert [t.id for t in to_update] == [1, 3]
    assert skipped == 1


def test_check_group_reports_missing_ids():
    with pytest.raises(LookupError, match="9"):
        check_group([tx(1, "A")], [1, 9], "Food & Dining")


def test_check_group_needs_one_direction():
    with pytest.raises(ValueError, match="income or all expense"):
        check_group([tx(1, "A"), tx(2, "A", direction="Income")], [1, 2], "Shared expenses")


def test_check_group_category_must_fit_the_direction():
    with pytest.raises(ValueError, match="cannot be used on an income"):
        check_group([tx(1, "A", direction="Income")], [1], "Food & Dining")
    check_group([tx(1, "A", direction="Income")], [1], "Shared expenses")


def test_apply_request_validation():
    assert ApplyGroupRequest(transaction_ids=[1, 2], category="food & dining").category == "Food & Dining"
    with pytest.raises(ValueError):
        ApplyGroupRequest(transaction_ids=[], category="Groceries")
    with pytest.raises(ValueError):
        ApplyGroupRequest(transaction_ids=[1], category="Spaceships")
    with pytest.raises(ValueError):
        ApplyGroupRequest(transaction_ids=[1], category="  ")


def test_apply_response_reports_the_extra_rows():
    from app.schemas.transaction import ApplyGroupResponse
    assert ApplyGroupResponse(updated=1, skipped=0, remembered=1, also_updated=3).also_updated == 3
    assert ApplyGroupResponse(updated=1, skipped=0, remembered=1).also_updated == 0
