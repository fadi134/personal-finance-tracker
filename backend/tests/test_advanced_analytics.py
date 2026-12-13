from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database.base import Base
from app.models.transaction import Transaction
from app.models.user import User
from app.services.analytics_service import get_advanced_analytics, resolve_period
from app.services.dashboard_service import get_dashboard_summary


@pytest.fixture
def ledger():
    engine = create_engine('sqlite://', poolclass=StaticPool, connect_args={'check_same_thread': False})
    Base.metadata.create_all(engine)
    with sessionmaker(bind=engine)() as db:
        db.add_all([User(id=i, username=f'user{i}', email=f'user{i}@example.com', hashed_password='test') for i in (1, 2)])
        db.commit()
        yield db
    engine.dispose()


def add(db, day, amount, direction='Expense', category='Groceries', payee='Market', user=1):
    row = Transaction(user_id=user, date=date.fromisoformat(day), amount=Decimal(str(amount)),
                      description=payee or 'manual note', payee=payee, transaction_type=direction, category=category)
    db.add(row)
    db.commit()
    return row.id


def analytics(db, start='2026-04-01', end='2026-04-30', **kwargs):
    return get_advanced_analytics(db, 1, date.fromisoformat(start), date.fromisoformat(end), **kwargs)


def test_summary_categories_and_existing_accounting(ledger):
    add(ledger, '2026-04-01', '1000.25', 'Income', 'Income')
    add(ledger, '2026-04-02', '120.10')
    add(ledger, '2026-04-03', '80.20', category='Shared expenses')
    add(ledger, '2026-04-04', '30.05', 'Income', 'Shared expenses')
    add(ledger, '2026-04-05', 500, 'Income', 'Transfers')
    add(ledger, '2026-04-06', 500, 'Expense', 'Transfers')
    add(ledger, '2026-04-07', '0.05', category=None)
    add(ledger, '2026-04-07', 9999, user=2)
    data = analytics(ledger)
    s = data['summary']
    original = get_dashboard_summary(ledger, 1)
    assert s['total_income'] == original['total_income'] == 1000.25
    # Reimbursement is removed from gross inflow and offsets gross spending.
    assert s['total_expense'] == original['total_expense'] == 170.30
    assert s['net_cash_flow'] == original['balance'] == 829.95
    assert s['gross_inflow'] == 1030.30 and s['gross_outflow'] == 200.35
    assert s['transfers_in'] == s['transfers_out'] == 500
    assert s['total_transactions'] == 7
    assert round(sum(c['amount'] for c in data['categories']['expenses']), 2) == s['total_expense']
    assert round(sum(c['amount'] for c in data['categories']['income']), 2) == s['total_income']
    assert s['savings_rate'] == 82.97


def test_equal_length_prior_and_zero_denominator(ledger):
    add(ledger, '2026-03-02', 100)
    add(ledger, '2026-03-01', 900)  # outside the 30-day preceding range
    add(ledger, '2026-04-30', 150)
    add(ledger, '2026-05-01', 900)
    data = analytics(ledger)
    assert data['previous_period'] == {'start_date': '2026-03-02', 'end_date': '2026-03-31', 'days': 30}
    assert data['comparison']['total_expense'] == {'change': 50.0, 'change_pct': 50.0}
    assert data['comparison']['total_income']['change_pct'] is None
    assert data['summary']['savings_rate'] is None


@pytest.mark.parametrize('grain,keys', [
    ('day', ['2026-12-30', '2026-12-31', '2027-01-01', '2027-01-02', '2027-01-03', '2027-01-04']),
    ('week', ['2026-12-28', '2027-01-04']),
    ('month', ['2026-12-01', '2027-01-01']),
    ('year', ['2026-01-01', '2027-01-01']),
])
def test_timeline_and_heatmap(ledger, grain, keys):
    add(ledger, '2026-12-29', 500)  # before window, even if inside first week/month
    add(ledger, '2026-12-30', '0.10')
    add(ledger, '2027-01-04', '0.20')
    data = analytics(ledger, '2026-12-30', '2027-01-04', granularity=grain)
    assert [row['period_start'] for row in data['timeline']] == keys
    assert round(sum(row['total_expense'] for row in data['timeline']), 2) == .30
    assert len(data['heatmap']) == 6
    assert data['heatmap'][1]['expense'] == 0


def test_negative_net_spending(ledger):
    add(ledger, '2026-04-10', 700, 'Income', 'Shared expenses')
    data = analytics(ledger)
    assert data['summary']['total_expense'] == -700
    assert data['summary']['total_income'] == 0
    assert data['summary']['net_cash_flow'] == 700
    assert data['categories']['expenses'] == [{'category': 'Shared expenses', 'amount': -700.0}]
    assert data['top_expenses'] == []


def test_merchants_and_top_expenses(ledger):
    add(ledger, '2026-04-01', 50, payee='Market')
    add(ledger, '2026-04-02', 80, payee=' market ')
    add(ledger, '2026-04-03', 90, payee=None)
    add(ledger, '2026-04-04', 1000, category='Transfers')
    add(ledger, '2026-04-04', 60, payee='Shop')
    data = analytics(ledger, limit=1)
    assert data['merchants']['items'] == [{'merchant': 'Market', 'amount': 130.0, 'count': 2}]
    assert data['merchants']['distinct_merchants'] == 2
    assert data['merchants']['unidentified_amount'] == 90
    assert len(data['top_expenses']) == 1 and data['top_expenses'][0]['amount'] == 90


def test_recurring_monthly_and_subscription_candidates(ledger):
    for month in ('02', '03', '04'):
        for payee, category, amount in [('Netflix', 'Entertainment', 199), ('Electricity', 'Utilities', 500), ('Cash', 'Cash Withdrawal', 100)]:
            add(ledger, f'2026-{month}-10', amount, category=category, payee=payee)
    for day in ('01', '02', '03'):
        add(ledger, f'2026-04-{day}', 10, payee='Frequent shop')
    data = analytics(ledger)
    assert {r['merchant'] for r in data['recurring_expenses']} == {'Netflix', 'Electricity'}
    assert [r['merchant'] for r in data['possible_subscriptions']] == ['Netflix']
    assert len(data['possible_subscriptions'][0]['evidence_transaction_ids']) == 3
    assert data['summary']['total_expense'] == 829  # April only, not six months


def test_nonrecurring_different_amounts_or_stale(ledger):
    for month, amount in [('02', 100), ('03', 200), ('04', 300)]:
        add(ledger, f'2026-{month}-10', amount, payee='Varying')
    for month in ('11', '12'):
        add(ledger, f'2025-{month}-10', 100, payee='Old')
    add(ledger, '2026-01-10', 100, payee='Old')
    assert analytics(ledger)['recurring_expenses'] == []


def test_empty_and_defaults(ledger):
    data = get_advanced_analytics(ledger, 1, today=date(2026, 4, 7))
    assert data['period']['start_date'] == '2026-04-01'
    assert len(data['heatmap']) == 7
    assert data['summary']['total_transactions'] == 0
    assert data['summary']['savings_rate'] is None
    assert data['categories'] == {'expenses': [], 'income': []}


def test_validation(ledger):
    with pytest.raises(ValueError):
        analytics(ledger, '2026-04-30', '2026-04-01')
    with pytest.raises(ValueError):
        resolve_period(date(2000, 1, 1), date(2026, 4, 1))
    with pytest.raises(ValueError):
        analytics(ledger, granularity='hour')
    with pytest.raises(ValueError):
        analytics(ledger, limit=0)


def test_read_only_and_current_values(ledger):
    ident = add(ledger, '2026-04-01', 10)
    assert analytics(ledger)['summary']['total_expense'] == 10
    row = ledger.get(Transaction, ident)
    row.amount = Decimal('25')
    ledger.commit()
    assert analytics(ledger)['summary']['total_expense'] == 25
    ledger.delete(row)
    ledger.commit()
    assert analytics(ledger)['summary']['total_transactions'] == 0


def test_authenticated_route(ledger, monkeypatch):
    pytest.importorskip('jose')
    pytest.importorskip('httpx')
    monkeypatch.setenv('SECRET_KEY', 'analytics-test-only')
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.api.routes.dashboard import router
    from app.database.connection import get_db
    from app.utils.jwt import create_access_token
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_db] = lambda: ledger
    add(ledger, '2026-04-01', 50)
    add(ledger, '2026-04-01', 500, user=2)
    client = TestClient(app)
    url = '/dashboard/analytics?start_date=2026-04-01&end_date=2026-04-30'
    assert client.get(url).status_code == 401
    headers = {'Authorization': 'Bearer ' + create_access_token({'sub': '1'})}
    response = client.get(url, headers=headers)
    assert response.status_code == 200
    assert response.json()['summary']['total_expense'] == 50
    assert client.get(url+'&granularity=invalid', headers=headers).status_code == 422
    assert client.get('/dashboard/analytics?start_date=2026-05-01&end_date=2026-04-01', headers=headers).status_code == 422
    assert client.get('/dashboard/summary', headers=headers).status_code == 200
