import pytest
from pydantic import ValidationError

from app.schemas.transaction import TransactionCreate, TransactionUpdate


def make(**extra):
    return TransactionCreate(date="2026-10-01", description="x", amount="10.50", transaction_type="Expense", **extra)


def test_category_is_canonicalised():
    assert make(category="shopping").category == "Shopping"
    assert make(category="  FOOD & dining ").category == "Food & Dining"


def test_unknown_category_is_rejected():
    with pytest.raises(ValidationError):
        make(category="Banana")


def test_empty_category_means_none():
    assert make(category="").category is None
    assert make().category is None


def test_update_validates_category_too():
    assert TransactionUpdate(category="groceries").category == "Groceries"
    with pytest.raises(ValidationError):
        TransactionUpdate(category="nope")
    assert TransactionUpdate(category=None).category is None
