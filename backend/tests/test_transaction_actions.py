"""Regression tests for manual-entry suggestions, edit previews and bulk actions."""
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database.base import Base
from app.models.category_correction import CategoryCorrection
from app.models.merchant import Merchant
from app.models.merchant_memory import MerchantMemory
from app.models.transaction import Transaction
from app.models.user import User
from app.schemas.transaction import BulkEditRequest, BulkSelection, TransactionCreate, TransactionUpdate
from app.services import transaction_service as service


@pytest.fixture
def store():
    engine = create_engine("sqlite://", poolclass=StaticPool,
                           connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False)
    db = factory()
    db.add_all([User(id=1, username="one", email="one@example.com", hashed_password="test"),
                User(id=2, username="two", email="two@example.com", hashed_password="test"),
                Merchant(merchant_name="SWIGGY", normalized_name="SWIGGY", category="Food & Dining")])
    db.commit()
    yield db, factory
    db.close()
    engine.dispose()


def row(db, i, *, user=1, payee="Sample Shop", direction="Expense", category="Others",
        source="default", confidence="0.200"):
    db.add(Transaction(id=i, user_id=user, date=date(2026, 1, 1), description="Test transaction",
                       payee=payee, amount=Decimal("100.00"), transaction_type=direction,
                       category=category, category_source=source,
                       confidence=None if confidence is None else Decimal(confidence),
                       source="PDF", predicted_category=category, predicted_source=source))
    db.commit()


def test_suggestion_matches_manual_save_without_writes(store):
    db, _ = store
    prediction = service.suggest_category(db, 1, "Swiggy dinner", "Expense")
    assert prediction.category == "Food & Dining"
    assert prediction.reason and prediction.source == "dictionary"
    assert db.query(Transaction).count() == db.query(CategoryCorrection).count() == 0
    assert db.query(MerchantMemory).count() == 0
    saved = service.create_transaction(db, TransactionCreate(date=date(2026, 1, 1),
        description="Swiggy dinner", amount=100, transaction_type="Expense"), 1)
    assert (saved.category, saved.category_reason) == (prediction.category, prediction.reason)


def test_preview_matches_actual_propagation_and_is_read_only(store):
    db, _ = store
    row(db, 1)
    row(db, 2, payee="sample shop")
    row(db, 3, category="Groceries", source="dictionary", confidence="0.600")
    row(db, 4, category="Groceries", source="memory", confidence="1.000")
    row(db, 5, category="Shopping", source="user", confidence="1.000")
    row(db, 6, user=2)
    row(db, 7, direction="Income", category="Income")
    row(db, 8, payee="Unrelated")
    row(db, 9, source=None, confidence=None)
    edit = TransactionUpdate(category="Groceries")
    preview = service.preview_update(db, 1, edit, 1)
    assert preview == {"also_updated": 3, "transaction_ids": [2, 3, 9]}
    assert db.get(Transaction, 2).category == "Others"
    assert db.get(Transaction, 3).category_source == "dictionary"
    assert not db.new and not db.dirty and not db.deleted
    assert db.query(CategoryCorrection).count() == db.query(MerchantMemory).count() == 0
    _, count = service.update_transaction(db, 1, edit, 1)
    assert count == preview["also_updated"]
    assert all(db.get(Transaction, i).category_source == "memory" for i in [2, 3, 9])
    assert db.get(Transaction, 5).category == "Shopping"
    assert db.get(Transaction, 6).category == "Others"


def test_preview_respects_switch_and_final_direction(store):
    db, _ = store
    row(db, 1)
    row(db, 2)
    row(db, 3, direction="Income", category="Income")
    edit = TransactionUpdate(category="Transfers", transaction_type="Income")
    assert service.preview_update(db, 1, edit, 1) == {"also_updated": 1, "transaction_ids": [3]}
    assert service.preview_update(db, 1, edit, 1, False)["also_updated"] == 0
    assert service.preview_update(db, 1, TransactionUpdate(notes="test"), 1)["also_updated"] == 0
    assert service.preview_update(db, 1, edit, 2) is None
    with pytest.raises(ValueError):
        service.preview_update(db, 1, TransactionUpdate(category="Income"), 1)


def test_bulk_edit_updates_confirmed_and_unconfirmed_selected_rows_only(store):
    db, _ = store
    row(db, 1, source="user", category="Shopping", confidence="1.000")
    row(db, 2)
    row(db, 3)
    row(db, 4, user=2)
    row(db, 5, source="user", category="Groceries", confidence="1.000")
    result = service.bulk_edit_category(db, 1, [1, 2, 2, 5], "Groceries")
    assert result == {"updated": 2, "skipped": 1, "remembered": 0, "transaction_ids": [1, 2]}
    assert all(db.get(Transaction, i).category == "Groceries" for i in [1, 2, 5])
    assert db.get(Transaction, 3).category == db.get(Transaction, 4).category == "Others"
    assert db.query(MerchantMemory).count() == 0
    logs = db.query(CategoryCorrection).order_by(CategoryCorrection.transaction_id).all()
    assert [(r.transaction_id, r.via) for r in logs] == [(1, "bulk_edit"), (2, "bulk_edit")]


def test_bulk_optional_memory_is_direction_aware_and_does_not_propagate(store):
    db, _ = store
    row(db, 1)
    row(db, 2)
    row(db, 3, direction="Income", category="Income")
    row(db, 4)
    result = service.bulk_edit_category(db, 1, [1, 2, 3], "Transfers", remember=True)
    assert result["remembered"] == 2
    assert {m.direction for m in db.query(MerchantMemory).all()} == {"Income", "Expense"}
    assert db.get(Transaction, 4).category == "Others"


def test_bulk_edit_rejects_entire_invalid_or_foreign_selection(store):
    db, _ = store
    row(db, 1)
    row(db, 2, direction="Income", category="Income")
    row(db, 3, user=2)
    with pytest.raises(ValueError):
        service.bulk_edit_category(db, 1, [1, 2], "Groceries")
    for ids in ([1, 3], [1, 99]):
        with pytest.raises(LookupError):
            service.bulk_edit_category(db, 1, ids, "Groceries")
    assert db.get(Transaction, 1).category == "Others"
    assert db.query(CategoryCorrection).count() == 0


def test_bulk_delete_is_atomic_and_preserves_existing_correction_history(store):
    db, _ = store
    row(db, 1)
    row(db, 2)
    row(db, 3, user=2)
    service.bulk_edit_category(db, 1, [1], "Groceries")
    for ids in ([1, 3], [1, 99]):
        with pytest.raises(LookupError):
            service.bulk_delete_transactions(db, 1, ids)
    assert db.query(Transaction).count() == 3
    assert service.bulk_delete_transactions(db, 1, [1, 1, 2]) == {
        "deleted": 2, "transaction_ids": [1, 2]}
    assert db.query(Transaction).one().id == 3
    assert db.query(CategoryCorrection).count() == 1


def test_bulk_selection_validation():
    assert BulkEditRequest(transaction_ids=[1, 2, 1], category="groceries").category == "Groceries"
    assert BulkSelection(transaction_ids=[1, 1]).transaction_ids == [1]
    for ids in ([], [0], [-1], list(range(1, 502))):
        with pytest.raises(ValueError):
            BulkSelection(transaction_ids=ids)
    with pytest.raises(ValueError):
        BulkEditRequest(transaction_ids=[1], category="invalid")


def test_authenticated_http_actions(store, monkeypatch):
    pytest.importorskip("jose")
    pytest.importorskip("httpx")
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    monkeypatch.setenv("SECRET_KEY", "test-only-secret-not-for-production")
    from app.api.routes.transactions import router
    from app.database.connection import get_db
    from app.utils.jwt import create_access_token
    db, factory = store
    row(db, 1)
    row(db, 2)
    row(db, 3, user=2)
    app = FastAPI()
    app.include_router(router)

    def test_db():
        with factory() as session:
            yield session

    app.dependency_overrides[get_db] = test_db
    auth = {"Authorization": "Bearer " + create_access_token({"sub": "1"})}
    with TestClient(app) as client:
        suggestion = {"description": "Swiggy", "transaction_type": "Expense"}
        assert client.post("/transactions/suggest-category", json=suggestion).status_code == 401
        r = client.post("/transactions/suggest-category", json=suggestion, headers=auth)
        assert r.status_code == 200 and r.json()["category"] == "Food & Dining"
        edit = {"category": "Groceries"}
        r = client.post("/transactions/1/preview", json=edit, headers=auth)
        assert r.status_code == 200 and r.json()["also_updated"] == 1
        r = client.put("/transactions/1", json=edit, headers=auth)
        assert r.status_code == 200 and r.headers["X-Updated-Similar"] == "1"
        r = client.post("/transactions/bulk-edit", json={"transaction_ids": [1, 2], "category": "Shopping"}, headers=auth)
        assert r.status_code == 200 and r.json()["updated"] == 2
        r = client.post("/transactions/bulk-delete", json={"transaction_ids": [1, 3]}, headers=auth)
        assert r.status_code == 404
        r = client.post("/transactions/bulk-delete", json={"transaction_ids": [1, 2]}, headers=auth)
        assert r.status_code == 200 and r.json()["deleted"] == 2
        assert client.get("/transactions/1", headers=auth).status_code == 404
