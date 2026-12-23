from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.database.base import Base
from app.models.user import User
from app.models.transaction import Transaction
from app.services.expense_prediction_service import get_expense_prediction, shift_month, _choose_model
from app.services.analytics_service import get_advanced_analytics

TODAY = date(2026, 12, 14)


@pytest.fixture
def ledger():
    engine = create_engine('sqlite://', poolclass=StaticPool, connect_args={'check_same_thread': False})
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add_all([User(id=i, username=f'user{i}', email=f'u{i}@example.com', hashed_password='test') for i in (1, 2)])
        db.commit()
        yield db
    engine.dispose()


def add(db, day, amount, category='Groceries', direction='Expense', user=1):
    row = Transaction(user_id=user, date=day, amount=Decimal(str(amount)),
                      description='synthetic transaction', transaction_type=direction, category=category)
    db.add(row)
    db.commit()
    return row.id


def seed(db, amounts, *, today=TODAY, user=1):
    # First observed month is intentionally a partial month.
    for i, amount in enumerate(amounts):
        month = shift_month(today, i - len(amounts))
        add(db, month.replace(day=15), amount, user=user)


def prediction(db, months=3):
    return get_expense_prediction(db, 1, months, today=TODAY)


def test_empty_has_no_fabricated_forecast(ledger):
    data = prediction(ledger)
    assert data['status'] == 'insufficient_data' and data['history_months'] == 0
    assert data['forecasts'] == [] and data['model'] is None
    assert data['current_month']['baseline_net_expense'] is None


def test_first_partial_month_excluded(ledger):
    seed(ledger, [9999, 100, 200])
    data = prediction(ledger)
    assert data['status'] == 'insufficient_data'
    assert data['first_observed_month_excluded'] == '2026-09'
    assert [m['net_expense'] for m in data['history']] == [100, 200]


def test_weighted_forecast_and_year_rollover(ledger):
    seed(ledger, [9999, 100, 200, 300])
    data = prediction(ledger)
    assert data['status'] == 'ready' and data['history_months'] == 3
    assert data['model'] == 'weighted_average_3'
    assert data['evaluation']['holdout_mae'] is None
    assert [item['month'] for item in data['forecasts']] == ['2027-01', '2027-02', '2027-03']
    assert [item['predicted_net_expense'] for item in data['forecasts']] == [233.33]*3
    assert data['forecasts'][0]['categories'] == [{'category': 'Groceries', 'amount': 233.33}]
    assert len(prediction(ledger, 1)['forecasts']) == 1


def test_missing_month_is_not_zero_and_stale_history_rejected(ledger):
    seed(ledger, [100]*5)
    row = ledger.query(Transaction).filter(Transaction.date == date(2026, 10, 15)).one()
    ledger.delete(row)
    ledger.commit()
    assert prediction(ledger)['history_months'] == 1
    assert prediction(ledger)['status'] == 'insufficient_data'
    ledger.query(Transaction).filter(Transaction.date == date(2026, 11, 15)).delete()
    ledger.commit()
    assert prediction(ledger)['history_months'] == 0


def test_accounting_and_dashboard_parity(ledger):
    seed(ledger, [9999, 100, 100, 100])
    for month in (9, 10, 11):
        day = date(2026, month, 20)
        add(ledger, day, '12.34', None)
        add(ledger, day, 50, 'Shared expenses')
        add(ledger, day, 80, 'Shared expenses', 'Income')
        add(ledger, day, 500, 'Transfers')
        add(ledger, day, 700, 'Transfers', 'Income')
        add(ledger, day, 1000, 'Income', 'Income')
        add(ledger, day, 25, 'Refunds', 'Income')
    data = prediction(ledger)
    history = data['history'][-1]
    assert history['gross_expense'] == 162.34 and history['shared_reimbursements'] == 80
    assert history['net_expense'] == 82.34
    analytics = get_advanced_analytics(ledger, 1, date(2026, 11, 1), date(2026, 11, 30))
    assert analytics['summary']['total_expense'] == history['net_expense']
    forecast = data['forecasts'][0]
    assert forecast['predicted_net_expense'] == 82.34
    assert {x['category']: x['amount'] for x in forecast['categories']} == {
        'Groceries': 100, 'Uncategorized': 12.34, 'Shared expenses': -30,
    }


def test_current_month_and_future_rows_do_not_leak(ledger):
    seed(ledger, [100]*4)
    add(ledger, date(2026,12,14), 300)
    add(ledger, date(2026,12,15), 9999)
    add(ledger, date(2027,1,1), 9999)
    data = prediction(ledger)
    assert data['current_month']['net_expense'] == 300
    assert data['current_month']['actual_above_baseline'] is True
    assert data['current_month']['baseline_net_expense'] == 100
    assert data['forecasts'][0]['predicted_net_expense'] == 100


def test_user_isolation_and_read_only(ledger):
    seed(ledger, [100]*4)
    seed(ledger, [9999]*4, user=2)
    count = ledger.query(Transaction).count()
    assert prediction(ledger)['forecasts'][0]['predicted_net_expense'] == 100
    assert ledger.query(Transaction).count() == count and not ledger.dirty and not ledger.new
    assert get_expense_prediction(ledger, 2, today=TODAY)['forecasts'][0]['predicted_net_expense'] == 9999


def test_income_only_month_is_observed_but_not_spending(ledger):
    for month in (8,9,10,11):
        add(ledger, date(2026, month, 2), 1000, 'Income', 'Income')
    data = prediction(ledger)
    assert data['history_months'] == 3 and data['status'] == 'insufficient_data'
    assert 'No recorded expenses' in data['reason']
    add(ledger, date(2026,11,3), 100)
    assert prediction(ledger)['forecasts'][0]['predicted_net_expense'] == 50


def test_model_selection_and_separate_holdout(ledger):
    seed(ledger, [9999]+[100]*6+[300, 100])
    data = prediction(ledger)
    assert data['history_months'] == 8
    e = data['evaluation']
    assert e['status'] == 'evaluated' and e['selection_months'] == 3 and e['holdout_months'] == 2
    assert set(e['selection_mae'].values()) == {0}
    assert e['holdout_mae'] == 150 and e['baseline_holdout_mae'] == 200
    # Changing only holdout targets cannot change the selected method.
    assert _choose_model([Decimal(i) for i in [100]*6+[1,1000]])[0] == data['model']


def test_model_selection_can_choose_last_month():
    method, report = _choose_model([Decimal(i) for i in (10,20,30,40,50,60,70,80)])
    assert method == 'last_month'
    assert report['holdout_mae'] == 10


def test_month_history_limit(ledger):
    seed(ledger, [100]*16)
    data = prediction(ledger)
    assert data['history_months'] == 12
    assert data['history'][0]['month'] == '2025-12'


def test_category_rounding_and_negative_net(ledger):
    seed(ledger, [1, '0.01', '0.01', '0.01'])
    for category in ('Healthcare', 'Utilities', 'Shopping'):
        add(ledger, date(2026,10,20), '.01', category)
    add(ledger, date(2026,11,20), '.20', 'Shared expenses', 'Income')
    data = prediction(ledger)['forecasts'][0]
    assert data['predicted_net_expense'] < 0
    assert sum(Decimal(str(x['amount'])) for x in data['categories']) == Decimal(str(data['predicted_net_expense']))
    assert all(x['amount'] >= 0 for x in data['categories'] if x['category'] != 'Shared expenses')


def test_updates_and_deletions_change_forecast(ledger):
    seed(ledger, [100]*4)
    row = ledger.query(Transaction).filter(Transaction.date == date(2026,11,15)).one()
    row.amount = 200
    ledger.commit()
    assert prediction(ledger)['forecasts'][0]['predicted_net_expense'] == 150
    ledger.delete(row)
    ledger.commit()
    assert prediction(ledger)['status'] == 'insufficient_data'


@pytest.mark.parametrize('months', [0,4,-1,True,1.5])
def test_invalid_horizon(ledger, months):
    with pytest.raises(ValueError):
        prediction(ledger, months)


def test_authenticated_route(ledger, monkeypatch):
    pytest.importorskip('jose')
    pytest.importorskip('httpx')
    monkeypatch.setenv('SECRET_KEY', 'prediction-test-only')
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.api.routes.dashboard import router
    from app.database.connection import get_db
    from app.utils.jwt import create_access_token
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_db] = lambda: ledger
    seed(ledger, [100]*4, today=date.today())
    seed(ledger, [9999]*4, today=date.today(), user=2)
    client = TestClient(app)
    url = '/dashboard/expense-prediction'
    assert client.get(url).status_code == 401
    headers = {'Authorization': 'Bearer ' + create_access_token({'sub':'1'})}
    response = client.get(url+'?months=1', headers=headers)
    assert response.status_code == 200
    assert response.json()['forecasts'][0]['predicted_net_expense'] == 100
    assert len(response.json()['forecasts']) == 1
    assert client.get(url+'?months=4', headers=headers).status_code == 422
    assert client.get('/dashboard/summary', headers=headers).status_code == 200
