from datetime import date
from decimal import Decimal
from types import SimpleNamespace

from app.schemas.transaction import TransactionUpdate
from app.services.edit_logic import EDITABLE_FIELDS, editable_fields


def test_editable_fields_show_the_current_values():
    t = SimpleNamespace(id=425, date=date(2026, 9, 4), description="UPI/DR/EMIRAT ES", amount=Decimal("1140.00"),
                        transaction_type="Expense", category="Transportation", source="PDF", notes=None,
                        payee="EMIRAT ES", confidence=Decimal("0.8"))
    shown = editable_fields(t)
    assert list(shown) == list(EDITABLE_FIELDS)
    assert shown["date"] == date(2026, 9, 4) and shown["amount"] == Decimal("1140.00")
    assert shown["category"] == "Transportation" and shown["notes"] is None
    assert "payee" not in shown and "confidence" not in shown          # only what PUT can change


def test_what_it_shows_is_accepted_by_the_update_schema():
    t = SimpleNamespace(date=date(2026, 9, 4), description="x", amount=Decimal("10.00"), transaction_type="Expense",
                        category="Groceries", source="Manual", notes="n")
    update = TransactionUpdate(**editable_fields(t))
    assert update.category == "Groceries" and update.amount == Decimal("10.00")


def test_the_docs_example_changes_one_field_not_all_of_them():
    examples = TransactionUpdate.model_json_schema()["examples"]
    assert examples == [{"category": "Groceries"}]
    assert TransactionUpdate(**examples[0]).model_dump(exclude_unset=True) == {"category": "Groceries"}
