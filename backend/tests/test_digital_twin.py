from datetime import date
from decimal import Decimal
import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app.database.base import Base
from app.models.user import User
from app.models.transaction import Transaction
from app.schemas.digital_twin import SimulationRequest
from app.services.digital_twin_service import profile, simulate
from app.services.financial_nlp_service import chat

TODAY = date(2026, 12, 14)

@pytest.fixture
def ledger():
    engine = create_engine('sqlite://')
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add_all([User(id=i, username=f'u{i}', email=f'u{i}@example.com', hashed_password='x') for i in (1,2)])
        db.commit()
        yield db
    engine.dispose()


def add(db, month, amount, category, direction='Expense', user=1):
    db.add(Transaction(user_id=user, date=date(2026,month,10), description='synthetic', amount=Decimal(str(amount)), category=category, transaction_type=direction))
    db.commit()


def seed(db):
    for month in (8,9,10,11):
        add(db, month, 35000, 'Income', 'Income')
        add(db, month, 6000, 'Food & Dining')
        add(db, month, 18000, 'Groceries')
        add(db, month, 50000, 'Transfers')
        add(db, month, 99999, 'Shopping', user=2)


def test_empty_and_overrides(ledger):
    assert profile(ledger,1,today=TODAY)['status']=='insufficient_history'
    assert simulate(ledger,1,SimulationRequest(),today=TODAY)['status']=='insufficient_data'
    result=simulate(ledger,1,SimulationRequest(months=1,monthly_income_override=35000,monthly_expense_override=24000,starting_savings=50000,one_time_expense=30000),today=TODAY)
    assert result['months'][0]['scenario_ending_savings']==31000
    assert result['surplus_difference']==-30000
    assert ledger.query(Transaction).count()==0


def test_profile_and_category_scenario(ledger):
    seed(ledger)
    p=profile(ledger,1,today=TODAY)
    assert p['baseline']['monthly_income']==35000
    assert p['baseline']['monthly_expense']==24000
    assert p['behaviour']['history_months']==3
    assert p['actual_savings'] is None
    result=simulate(ledger,1,SimulationRequest(months=12,category_change_percent={'Food & Dining':-25}),today=TODAY)
    assert result['surplus_difference']==18000
    assert result['months'][0]['month']=='2027-01'
    assert result['months'][0]['scenario_ending_savings'] is None
    assert ledger.query(Transaction).count()==20


def test_income_reduction_and_goal(ledger):
    seed(ledger)
    r=simulate(ledger,1,SimulationRequest(months=3,starting_savings=50000,income_change_percent=-20,savings_goal=58000),today=TODAY)
    assert r['months'][0]['scenario_surplus']==4000
    assert r['goal_reached_month']=='2027-02'
    assert r['goal_status']=='reached'


def test_shortfall(ledger):
    r=simulate(ledger,1,SimulationRequest(months=1,monthly_income_override=0,monthly_expense_override=1000,starting_savings=100),today=TODAY)
    assert r['first_projected_shortfall_month']=='2027-01'


@pytest.mark.parametrize('kwargs',[{'months':13},{'starting_savings':-1},{'income_change_percent':-101},{'category_change_percent':{'Transfers':-50}},{'user_id':2}])
def test_invalid_inputs(kwargs):
    with pytest.raises(ValidationError):
        SimulationRequest(**kwargs)


def test_no_mixed_category_override(ledger):
    seed(ledger)
    with pytest.raises(ValueError):
        simulate(ledger,1,SimulationRequest(monthly_expense_override=100,category_change_percent={'Groceries':-10}),today=TODAY)



def test_nlp_chat_routes_to_owned_data(ledger):
    add(ledger,12,123,'Groceries')
    add(ledger,12,1000,'Groceries',user=2)
    response=chat(ledger,1,'How much did I spend on groceries this month?',today=TODAY)
    assert response['status']=='answered'
    assert response['evidence']['amount']==123
    assert response['routing']=='lightweight_nlp'
