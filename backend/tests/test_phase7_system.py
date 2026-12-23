"""Synthetic cross-module workflows and benchmark correctness checks."""
from datetime import date
from decimal import Decimal
from sqlalchemy.orm import Session
import pytest
from scripts.benchmark_phase7 import synthetic_ledger, isolated_api, nearest_rank, measure
from app.parsers.csv_parser import parse_csv
from app.services.statement_import_service import save_parsed_rows
from app.services.dashboard_service import get_dashboard_summary
from app.services.analytics_service import get_advanced_analytics
from app.services.budget_service import create_budget, detail
from app.services.digital_twin_service import profile, simulate
from app.services.financial_nlp_service import chat
from app.services.expense_prediction_service import get_expense_prediction
from app.schemas.budget import BudgetCreate
from app.schemas.digital_twin import SimulationRequest
from app.models.transaction import Transaction


def test_percentile_and_stability():
    assert nearest_rank(list(range(1,21)), .95) == 19
    assert nearest_rank([4, 1], .95) == 4
    with pytest.raises(ValueError):
        nearest_rank([], .95)
    result = measure(lambda: {'x': 1}, 2)
    assert result['samples'] == 2 and result['max_ms'] >= result['median_ms']
    values = iter([1,2,3])
    with pytest.raises(AssertionError, match='inconsistent'):
        measure(lambda: next(values), 2)


def test_cross_module_import_workflow(tmp_path, monkeypatch):
    monkeypatch.setenv('CATEGORY_MODEL_DIR', str(tmp_path/'models'))
    today = date(2026, 12, 10)
    with synthetic_ledger(tmp_path/'synthetic.sqlite', 48, today) as engine:
        with Session(engine, autoflush=False) as db:
            before = get_dashboard_summary(db, 1)
            other = get_dashboard_summary(db, 2)
            start = today.replace(day=1)
            month = start.strftime('%Y-%m')
            old = get_advanced_analytics(db, 1, start, today)['summary']['total_expense']
            budget = create_budget(db, 1, BudgetCreate(month=month, amount=Decimal('9999.00')))
            csv = parse_csv(b'date,description,amount,type,category\n2026-12-10,Synthetic unique purchase,12.34,Expense,Groceries\n')
            assert not csv.errors
            assert save_parsed_rows(db, csv.rows, 1, 'CSV')['imported'] == 1
            assert save_parsed_rows(db, csv.rows, 1, 'CSV')['duplicates'] == 1
            expected = Decimal(str(old)) + Decimal('12.34')
            assert Decimal(str(get_dashboard_summary(db,1)['total_expense'])) == Decimal(str(before['total_expense'])) + Decimal('12.34')
            assert Decimal(str(detail(db,1,budget['id'])['spent'])) == expected
            assert Decimal(str(profile(db,1,today=today)['current_month']['total_expense'])) == expected
            answer = chat(db,1,'How much did I spend this month?',today=today)
            assert Decimal(str(answer['evidence']['total_expense'])) == expected
            assert get_expense_prediction(db,1,1,today=today)['status'] == 'ready'
            snapshot = db.query(Transaction).count()
            scenario = simulate(db,1,SimulationRequest(months=3, extra_monthly_expense=Decimal('12.34')),today=today)
            assert scenario['status'] == 'ready'
            assert Decimal(str(scenario['surplus_difference'])) == Decimal('-37.02')
            assert db.query(Transaction).count() == snapshot
            assert get_dashboard_summary(db,2) == other


def test_authenticated_api_workflow(tmp_path, monkeypatch):
    pytest.importorskip('jwt')
    pytest.importorskip('bcrypt')
    pytest.importorskip('httpx')
    monkeypatch.setenv('CATEGORY_MODEL_DIR', str(tmp_path/'models'))
    today = date.today()
    with synthetic_ledger(tmp_path/'api.sqlite', 48, today) as engine:
        with isolated_api(engine) as (client, headers):
            from app.utils.jwt import create_access_token
            other = {'Authorization':'Bearer '+create_access_token({'sub':'2'})}
            def call(method, url, status=200, auth=headers, **kwargs):
                response = client.request(method,url,headers=auth,**kwargs)
                assert response.status_code == status, (url,response.status_code,response.text)
                return response.json()
            call('GET','/dashboard/summary',401,auth={})
            initial = call('GET','/dashboard/summary')
            other_initial = call('GET','/dashboard/summary',auth=other)
            payload = dict(date=str(today), description='Synthetic API purchase', amount='12.34',transaction_type='Expense',category='Groceries')
            created = call('POST','/transactions/',201,json=payload)
            path = '/transactions/'+str(created['id'])
            call('GET',path,404,auth=other)
            call('DELETE',path,404,auth=other)
            call('PUT',path+'?apply_to_similar=false',json={'amount':'23.45'})
            month = today.strftime('%Y-%m')
            budget = call('POST','/budgets',201,json={'month':month,'amount':'9999.00'})
            twin = call('GET','/digital-twin/profile')
            answer = call('POST','/assistant/chat',json={'question':'How much did I spend this month?'})
            assert answer['evidence']['total_expense'] == twin['current_month']['total_expense'] == budget['spent']
            forecast = call('GET','/dashboard/expense-prediction')
            assert forecast['status'] == 'ready'
            scenario = call('POST','/digital-twin/simulate',json={'months':3,'extra_monthly_expense':'12.34'})
            assert scenario['surplus_difference'] == -37.02
            assert call('GET','/dashboard/summary')['total_transactions'] == initial['total_transactions']+1
            call('DELETE',path)
            assert call('GET','/dashboard/summary') == initial
            assert call('GET','/dashboard/summary',auth=other) == other_initial
