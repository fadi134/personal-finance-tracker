from datetime import date
from decimal import Decimal
import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from app.database.base import Base
from app.models.user import User
from app.models.transaction import Transaction
from app.models.budget import Budget
from app.schemas.budget import BudgetCreate, BudgetUpdate, parse_month
from app.services import budget_service as svc
from app.services.analytics_service import get_advanced_analytics


@pytest.fixture
def db():
    engine = create_engine('sqlite://', poolclass=StaticPool, connect_args={'check_same_thread': False})
    Base.metadata.create_all(engine)
    with sessionmaker(bind=engine)() as session:
        session.add_all([User(id=i, username=f'u{i}', email=f'u{i}@example.com', hashed_password='test') for i in (1, 2)])
        session.commit()
        yield session
    engine.dispose()


def add(db, amount, category='Groceries', direction='Expense', day='2026-12-01', user=1):
    row = Transaction(user_id=user, description='test', date=date.fromisoformat(day),
                      amount=Decimal(str(amount)), category=category, transaction_type=direction)
    db.add(row)
    db.commit()
    return row


def create(db, category='Overall', amount=100, month='2026-12', user=1, threshold=80):
    return svc.create_budget(db, user, BudgetCreate(category=category, amount=amount, month=month, alert_threshold=threshold))


def test_create_duplicate_and_isolation(db):
    first = create(db)
    with pytest.raises(svc.BudgetConflict):
        create(db, 'overall')
    assert create(db, user=2)['id'] != first['id']
    assert create(db, month='2027-01')['id'] != first['id']
    with pytest.raises(svc.BudgetNotFound):
        svc.detail(db, 2, first['id'])
    with pytest.raises(svc.BudgetNotFound):
        svc.update_budget(db, 2, first['id'], BudgetUpdate(amount=10))
    with pytest.raises(svc.BudgetNotFound):
        svc.delete_budget(db, 2, first['id'])
    assert svc.detail(db, 1, first['id']) == first


def test_accounting_consistency(db):
    add(db, '20.10')
    add(db, '0.20', None)
    add(db, '30.20', 'Shared expenses')
    add(db, '10.10', 'Shared expenses', 'Income')
    add(db, 900, 'Transfers')
    add(db, 1000, 'Income', 'Income')
    add(db, 900, day='2026-11-30')
    add(db, 900, day='2027-01-01')
    add(db, 900, user=2)
    assert create(db)['spent'] == 40.4
    assert create(db, 'Groceries')['spent'] == 20.1
    assert create(db, 'Shared expenses')['spent'] == 20.1
    assert create(db, 'Uncategorized')['spent'] == .2
    report = svc.month_report(db, 1, parse_month('2026-12'))
    analytics = get_advanced_analytics(db, 1, date(2026,12,1), date(2026,12,31))
    assert report['total_net_spending'] == analytics['summary']['total_expense']
    assert len(report['budgets']) == 4
    assert report['alerts'] == []


@pytest.mark.parametrize('amount,status,remaining', [(79.99,'within_budget',20.01),(80,'near_limit',20),(100,'limit_reached',0),(101,'over_budget',-1)])
def test_status(db, amount, status, remaining):
    add(db, amount)
    row = create(db)
    assert row['status'] == status
    assert row['remaining'] == remaining
    assert row['overspent'] == max(0, -remaining)
    assert bool(svc.month_report(db, 1, parse_month('2026-12'))['alerts']) == (status != 'within_budget')


def test_reimbursement_floor(db):
    add(db, 200, 'Shared expenses', 'Income')
    row = create(db, 'Shared expenses')
    assert row['net_spent'] == -200
    assert row['spent'] == 0 and row['remaining'] == 100 and row['used_percent'] == 0


def test_live_edit_delete_and_history(db):
    txn = add(db, 40, day='2026-12-31')
    row = create(db, 'Groceries')
    ident = row['id']
    txn.amount = Decimal('90')
    db.commit()
    assert svc.detail(db, 1, ident)['status'] == 'near_limit'
    assert svc.update_budget(db, 1, ident, BudgetUpdate(amount=200, alert_threshold=90))['remaining'] == 110
    txn.category = 'Shopping'
    db.commit()
    assert svc.detail(db, 1, ident)['spent'] == 0
    create(db, month='2027-02')
    data = svc.history(db, 1, parse_month('2026-12'), parse_month('2027-02'))
    assert [r['month'] for r in data['months']] == ['2026-12','2027-01','2027-02']
    assert data['months'][1]['budgets'] == []
    assert data['months'][2]['budgets'][0]['spent'] == 0
    svc.delete_budget(db, 1, ident)
    assert db.query(Transaction).count() == 1
    assert db.query(Budget).count() == 1


@pytest.mark.parametrize('values', [{'month':'2026-13'}, {'month':'0000-01'}, {'category':'Income'}, {'category':'Transfers'}, {'amount':0}, {'amount':'1.001'}, {'amount':-1}, {'alert_threshold':101}, {'alert_threshold':0}, {'user_id':2}])
def test_bad_create(values):
    with pytest.raises(ValidationError):
        BudgetCreate(**({'month':'2026-12','amount':100}|values))


@pytest.mark.parametrize('values', [{}, {'amount':None}, {'amount':0}, {'category':'Shopping'}])
def test_bad_patch(values):
    with pytest.raises(ValidationError):
        BudgetUpdate(**values)


def test_invalid_history(db):
    with pytest.raises(ValueError):
        svc.history(db, 1, parse_month('2026-12'), parse_month('2026-11'))
    with pytest.raises(ValueError):
        svc.history(db, 1, parse_month('2020-01'), parse_month('2026-11'))


def test_authenticated_routes(db, monkeypatch):
    pytest.importorskip('jose')
    pytest.importorskip('httpx')
    monkeypatch.setenv('SECRET_KEY','budget-test-only')
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.api.routes.budgets import router
    from app.database.connection import get_db
    from app.utils.jwt import create_access_token
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_db] = lambda: db
    client = TestClient(app)
    headers = lambda i: {'Authorization': 'Bearer '+create_access_token({'sub':str(i)})}
    payload = {'month':'2026-12','amount':100,'category':'Groceries'}
    assert client.get('/budgets').status_code == 401
    resp = client.post('/budgets', json=payload, headers=headers(1))
    assert resp.status_code == 201
    path = '/budgets/'+str(resp.json()['id'])
    assert client.get(path, headers=headers(2)).status_code == 404
    assert client.patch(path, json={'amount':10}, headers=headers(2)).status_code == 404
    assert client.delete(path, headers=headers(2)).status_code == 404
    assert client.post('/budgets', json=payload, headers=headers(1)).status_code == 409
    assert client.get('/budgets?month=2026-12', headers=headers(2)).json()['budgets'] == []
    assert client.get('/budgets/categories', headers=headers(1)).status_code == 200
    assert client.get('/budgets/history?start_month=2026-12&end_month=2027-01', headers=headers(1)).status_code == 200
    assert client.patch(path,json={'amount':200},headers=headers(1)).json()['amount'] == 200
    assert client.delete(path,headers=headers(1)).status_code == 204
    assert client.get(path,headers=headers(1)).status_code == 404
