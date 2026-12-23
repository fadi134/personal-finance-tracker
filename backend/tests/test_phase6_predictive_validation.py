"""Independent numerical checks on the existing prediction and twin services."""
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.database.base import Base
from app.models.user import User
from app.models.transaction import Transaction
from app.schemas.digital_twin import SimulationRequest
from app.services.digital_twin_service import profile, simulate
from app.services.expense_prediction_service import get_expense_prediction, shift_month
from scripts.evaluate_phase6 import add_month, backtest, evaluate, metrics, START


@pytest.fixture
def ledger():
    engine = create_engine('sqlite://')
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add_all([User(id=i, username=f'u{i}', email=f'u{i}@example.invalid', hashed_password='test') for i in (1,2)])
        db.commit()
        yield db
    engine.dispose()


def seed(db, values, uid=1):
    for i, value in enumerate(values):
        add_month(db, uid, shift_month(START,i), value)
    db.commit()


def test_metrics_against_hand_calculation():
    assert metrics([100,200],[110,180]) == dict(n=2,mae=15.0,rmse=15.81,wape_percent=10.0,mean_signed_error=-5.0)


def test_metrics_signed_zero_and_empty():
    assert metrics([-100,100],[0,0])['wape_percent']==100
    assert metrics([0,0],[10,-10])['wape_percent'] is None
    assert metrics([],[])['mae'] is None
    with pytest.raises(ValueError):
        metrics([1],[])


def test_horizons_and_last_month_baseline(ledger):
    values = [99999, 100, 200, 300, 400, 500, 600, 700]
    seed(ledger,values)
    rows, _, _ = backtest(ledger,1,values)
    first = [r for r in rows if r['origin']=='2023-05']
    assert [r['target'] for r in first]==['2023-05','2023-06','2023-07','2023-08']
    assert [r['actual'] for r in first]==[400,500,600,700]
    assert [r['deployed'] for r in first]==[233.33]*4
    assert [r['last_month'] for r in first]==[300]*4


def test_missing_targets_not_scored_and_gaps_reset_history(ledger):
    values = [100]*5+[None]+[200]*6
    seed(ledger,values)
    rows, skipped, _ = backtest(ledger,1,values)
    assert skipped['missing_target_pairs']>0
    assert all(r['target']!='2023-06' for r in rows)
    assert not any(r['origin'] in ('2023-07','2023-08','2023-09') for r in rows)
    assert any(r['origin']=='2023-10' for r in rows)


def test_short_history_produces_no_metrics(ledger):
    seed(ledger,[100]*3)
    rows, skipped, _ = backtest(ledger,1,[100]*3)
    assert not rows and skipped['insufficient_history_origins']==2


def test_future_mutation_does_not_change_prior_forecasts(ledger):
    seed(ledger,[1000+i*100 for i in range(18)])
    seed(ledger,[999999]*18,2)
    cutoff = date(2024,2,1)
    first = get_expense_prediction(ledger,1,3,today=cutoff)
    ledger.query(Transaction).filter(Transaction.user_id==1,Transaction.date>=cutoff).update({Transaction.amount:Decimal('888888.88')},synchronize_session=False)
    ledger.commit()
    assert get_expense_prediction(ledger,1,3,today=cutoff)==first
    assert get_expense_prediction(ledger,2,3,today=cutoff)['forecasts'][0]['predicted_net_expense']==999999


def test_income_only_observations_do_not_enable_forecast(ledger):
    for i in range(8):
        ledger.add(Transaction(user_id=1,date=shift_month(START,i),description='salary',amount=35000,category='Income',transaction_type='Income'))
    ledger.commit()
    as_of=shift_month(START,8)
    assert get_expense_prediction(ledger,1,today=as_of)['status']=='insufficient_data'
    assert profile(ledger,1,today=as_of)['status']=='insufficient_history'


def test_negative_net_expense_and_twin_reconcile(ledger):
    seed(ledger,[-200]*5)
    as_of=shift_month(START,5)
    p=profile(ledger,1,today=as_of)
    assert p['baseline']['monthly_expense']==-200
    assert p['baseline']['monthly_surplus']==35200
    r=simulate(ledger,1,SimulationRequest(months=2,starting_savings=0),today=as_of)
    assert r['total_scenario_surplus']==70400
    assert r['months'][-1]['scenario_ending_savings']==70400


def test_fractional_percent_and_penny_conservation(ledger):
    r=simulate(ledger,1,SimulationRequest(months=3,monthly_income_override='100.05',monthly_expense_override='40.01',income_change_percent='12.50',extra_monthly_expense='0.03',one_time_expense='1.01',one_time_month=2,starting_savings='0.01'),today=date(2026,12,31))
    assert [m['month'] for m in r['months']]==['2027-01','2027-02','2027-03']
    assert [m['scenario_income'] for m in r['months']]==[112.56]*3
    assert [m['scenario_surplus'] for m in r['months']]==[72.52,71.51,72.52]
    assert r['total_scenario_surplus']==216.55
    assert r['surplus_difference']==36.43
    assert r['months'][-1]['scenario_ending_savings']==216.56
    assert ledger.query(Transaction).count()==0


@pytest.mark.parametrize('starting,goal,expected',[(None,100,'starting_savings_required'),(100,100,'reached_at_start'),(0,100,'not_reached_within_horizon'),(0,None,'not_requested')])
def test_goal_status_boundaries(ledger,starting,goal,expected):
    r=simulate(ledger,1,SimulationRequest(months=1,monthly_income_override=0,monthly_expense_override=0,starting_savings=starting,savings_goal=goal),today=START)
    assert r['goal_status']==expected and r['goal_reached_month'] is None
    assert r['first_projected_shortfall_month'] is None


def test_twin_recalculates_after_edit_and_delete(ledger):
    seed(ledger,[24000]*4)
    as_of=shift_month(START,4)
    assert profile(ledger,1,today=as_of)['baseline']['monthly_expense']==24000
    last=shift_month(START,3)
    row=ledger.query(Transaction).filter(Transaction.date==last.replace(day=10),Transaction.user_id==1).one()
    row.amount=Decimal('26100')
    ledger.commit()
    assert profile(ledger,1,today=as_of)['baseline']['monthly_expense']==25000
    ledger.query(Transaction).filter(Transaction.user_id==1,Transaction.date>=last).delete()
    ledger.commit()
    assert profile(ledger,1,today=as_of)['status']=='insufficient_history'


def test_evaluation_reproducible_counts_and_equal_comparators():
    report=evaluate()
    assert all(report['twin_checks'].values())
    for h,results in report['pooled_metrics'].items():
        assert len({r['n'] for r in results.values()})==1
        assert results['deployed']['n']>0
    assert report['cases']['zero_net']['metrics']['1']['deployed']['wape_percent'] is None
    assert report['cases']['short_history']['metrics']['1']['deployed']['n']==0
