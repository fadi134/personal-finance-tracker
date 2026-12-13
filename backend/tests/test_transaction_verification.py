"""Transaction lifecycle verification using isolated, disposable SQLite databases."""
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database.base import Base
from app.models.category_correction import CategoryCorrection
from app.models.merchant import Merchant
from app.models.merchant_memory import MerchantMemory
from app.models.transaction import Transaction
from app.models.user import User
from app.parsers.base import ParsedRow
from app.schemas.transaction import TransactionCreate, TransactionUpdate, TransactionResponse
from app.services import transaction_service as tx, dashboard_service, review_service
from app.services.statement_import_service import save_parsed_rows

DAY = date(2026, 1, 10)


@pytest.fixture
def ledger():
    engine = create_engine('sqlite://', poolclass=StaticPool,
                           connect_args={'check_same_thread': False})
    @event.listens_for(engine, 'connect')
    def enable_fk(conn, _):
        conn.execute('PRAGMA foreign_keys=ON')
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False)
    with factory() as db:
        db.add_all([User(id=1, username='alpha', email='alpha@example.com', hashed_password='test'),
                    User(id=2, username='beta', email='beta@example.com', hashed_password='test'),
                    Merchant(merchant_name='SWIGGY', normalized_name='SWIGGY', category='Food & Dining')])
        db.commit()
        yield db, factory
    engine.dispose()


def create(db, *, user=1, description='Swiggy lunch', amount='100.00', direction='Expense', **kwargs):
    return tx.create_transaction(db, TransactionCreate(date=DAY, description=description,
        amount=amount, transaction_type=direction, **kwargs), user)


def bank_row(ref='verification-ref', amount='150.00'):
    return ParsedRow(date=DAY, amount=Decimal(amount), transaction_type='Expense',
        balance=Decimal('1000.00'), description='UPI/DR/Sample shop',
        raw_description='UPI/DR/Sample shop', payee='Sample shop', payee_key='sampleshop',
        external_ref=ref, bank='SBI')


def test_create_edit_delete_dashboard_lifecycle(ledger):
    db, _ = ledger
    income = create(db, amount='1000', direction='Income', description='Salary', category='Income')
    expense = create(db, amount='125.25')
    create(db, user=2, amount='9999')
    assert expense.category == 'Food & Dining'
    assert dashboard_service.get_dashboard_summary(db, 1)['balance'] == 874.75
    changed, count = tx.update_transaction(db, expense.id, TransactionUpdate(amount='200', notes='updated'), 1)
    assert changed.category == 'Food & Dining' and changed.notes == 'updated' and count == 0
    assert dashboard_service.get_dashboard_summary(db, 1)['total_expense'] == 200
    tx.bulk_edit_category(db, 1, [expense.id], 'Transfers')
    summary = dashboard_service.get_dashboard_summary(db, 1)
    assert summary['total_expense'] == 0 and summary['transfers_out'] == 200
    assert summary['balance'] == 1000 and summary['total_transactions'] == 2
    tx.bulk_delete_transactions(db, 1, [expense.id, income.id])
    assert dashboard_service.get_dashboard_summary(db, 1)['total_transactions'] == 0
    assert dashboard_service.get_dashboard_summary(db, 2)['total_expense'] == 9999


def test_reimport_and_manual_duplicate_warning(ledger):
    db, _ = ledger
    rows = [bank_row()]
    assert save_parsed_rows(db, rows, 1, 'PDF')['imported'] == 1
    assert save_parsed_rows(db, rows, 1, 'PDF')['duplicates'] == 1
    imported = tx.get_transactions(db, 1)[0]
    manual = create(db, amount='150', description='Sample shop', category='Groceries')
    assert manual.possible_duplicate_of == imported.id
    assert tx.get_transactions(db, 2) == []
    assert save_parsed_rows(db, rows, 2, 'PDF')['imported'] == 1
    assert len(tx.get_transactions(db, 1)) == 2  # warning does not silently delete


def test_import_preserves_confirmed_manual_category_and_notes(ledger):
    db, _ = ledger
    manual = create(db, description='Market', amount='150', category='Groceries', notes='my note')
    result = save_parsed_rows(db, [bank_row()], 1, 'PDF')
    assert result['merged_with_manual'] == 1 and result['imported'] == 0
    db.refresh(manual)
    assert manual.category == 'Groceries' and manual.category_source == 'user'
    assert 'my note' in manual.notes and manual.external_ref == 'verification-ref'
    assert save_parsed_rows(db, [bank_row()], 1, 'PDF')['duplicates'] == 1


def test_null_source_can_be_serialized(ledger):
    db, _ = ledger
    row = create(db, source=None)
    assert TransactionResponse.model_validate(row).source == 'Manual'


def test_legacy_missing_confidence_is_in_all_review_views(ledger):
    db, _ = ledger
    a = create(db, description='Unknown shop')
    b = create(db, description='Unknown shop', category='Groceries')
    c = create(db, description='Unknown shop')
    a.confidence = None
    a.category_source = None
    b.confidence = None
    c.confidence = Decimal('0.200')
    c.category_source = None
    db.commit()
    assert {r.id for r in tx.get_transactions(db, 1, needs_review=True)} == {a.id, c.id}
    assert review_service.get_review_groups(db, 1)['total_needing_review'] == 2
    assert review_service.get_categorization_report(db, 1)['needs_review']['count'] == 2


def test_filters_pagination_and_ownership(ledger):
    db, _ = ledger
    a = create(db, category='Groceries')
    b = create(db, category='Shopping')
    other = create(db, user=2, category='Groceries')
    assert [r.id for r in tx.get_transactions(db, 1, limit=1)] == [b.id]
    assert [r.id for r in tx.get_transactions(db, 1, limit=1, offset=1)] == [a.id]
    assert [r.id for r in tx.get_transactions(db, 1, category='Groceries', date_from=DAY, date_to=DAY)] == [a.id]
    assert tx.get_transaction(db, other.id, 1) is None
    assert tx.update_transaction(db, other.id, TransactionUpdate(category='Shopping'), 1) == (None, 0)
    assert tx.delete_transaction(db, other.id, 1) is None
    assert db.get(Transaction, other.id).category == 'Groceries'


def test_http_lifecycle_with_real_jwt(ledger, monkeypatch):
    pytest.importorskip('jose')
    pytest.importorskip('httpx')
    monkeypatch.setenv('SECRET_KEY', 'verification-only-not-a-production-secret')
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.api.routes.transactions import router
    from app.api.routes.dashboard import router as dashboard_router
    from app.database.connection import get_db
    from app.utils.jwt import create_access_token
    _, factory = ledger
    app = FastAPI()
    app.include_router(router)
    app.include_router(dashboard_router)
    def isolated_db():
        with factory() as db:
            yield db
    app.dependency_overrides[get_db] = isolated_db
    auth = {i: {'Authorization': 'Bearer ' + create_access_token({'sub': str(i)})} for i in (1, 2)}
    body = {'date': str(DAY), 'description': 'Swiggy lunch', 'amount': '100.00', 'transaction_type': 'Expense'}
    with TestClient(app) as client:
        assert client.get('/transactions/').status_code == 401
        suggestion = client.post('/transactions/suggest-category', json={'description': body['description'], 'transaction_type': 'Expense'}, headers=auth[1])
        assert suggestion.status_code == 200 and suggestion.json()['reason']
        assert client.get('/transactions/', headers=auth[1]).json() == []
        assert client.post('/transactions/', json={**body, 'amount': -1}, headers=auth[1]).status_code == 422
        r = client.post('/transactions/', json=body, headers=auth[1])
        assert r.status_code == 201 and r.json()['category'] == suggestion.json()['category']
        i = r.json()['id']
        other = client.post('/transactions/', json=body, headers=auth[2]).json()['id']
        assert client.get(f'/transactions/{i}', headers=auth[2]).status_code == 404
        assert client.put(f'/transactions/{i}', json={'amount': 500}, headers=auth[2]).status_code == 404
        assert client.delete(f'/transactions/{i}', headers=auth[2]).status_code == 404
        assert client.post(f'/transactions/{i}/preview', json={'category': 'Groceries'}, headers=auth[2]).status_code == 404
        assert client.post('/transactions/bulk-edit', json={'transaction_ids': [i, other], 'category': 'Groceries'}, headers=auth[1]).status_code == 404
        assert client.post('/transactions/bulk-delete', json={'transaction_ids': [i, other]}, headers=auth[1]).status_code == 404
        assert client.get(f'/transactions/{i}', headers=auth[1]).json()['category'] == 'Food & Dining'
        assert client.put(f'/transactions/{i}', json={'category': 'Income'}, headers=auth[1]).status_code == 422
        assert client.put(f'/transactions/{i}', json={'amount': 250}, headers=auth[1]).status_code == 200
        assert client.get('/dashboard/summary', headers=auth[1]).json()['total_expense'] == 250
        assert client.delete(f'/transactions/{i}', headers=auth[1]).status_code == 200
        assert client.get('/dashboard/summary', headers=auth[1]).json()['total_transactions'] == 0
        assert client.get(f'/transactions/{other}', headers=auth[2]).status_code == 200
