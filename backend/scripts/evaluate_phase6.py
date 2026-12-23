"""Reproducible offline evaluation of the existing forecast and cash-flow twin.

Synthetic fixtures only. Never opens the application's database. The production
forecast is called at historical cutoffs; truth is taken from the fixture, not
from the model's own history aggregation. All target months are fully specified.
"""
import argparse
from collections import Counter
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
import json
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.database.base import Base
from app.models.user import User
from app.models.transaction import Transaction
from app.schemas.digital_twin import SimulationRequest
from app.services.digital_twin_service import profile, simulate
from app.services.expense_prediction_service import get_expense_prediction, shift_month

START = date(2023, 1, 1)
HORIZONS = (1, 2, 3, 4)  # relative to last completed month
METHODS = ('deployed', 'last_month', 'moving_average_3', 'weighted_average_3')
PENNY = Decimal('0.01')


def money(value):
    return Decimal(str(value)).quantize(PENNY, rounding=ROUND_HALF_UP)


def metrics(actual, predicted):
    if len(actual) != len(predicted):
        raise ValueError('Actual and predicted lengths differ.')
    if not actual:
        return dict(n=0, mae=None, rmse=None, wape_percent=None, mean_signed_error=None)
    a, p = list(map(money, actual)), list(map(money, predicted))
    errors = [y-x for x, y in zip(a, p)]
    absolute = sum(map(abs, errors))
    denominator = sum(map(abs, a))  # signed net spending can be negative
    return dict(n=len(a), mae=float(money(absolute / len(a))),
                rmse=float(money((sum(e*e for e in errors)/len(a)).sqrt())),
                wape_percent=float(money(100*absolute/denominator)) if denominator else None,
                mean_signed_error=float(money(sum(errors)/len(a))))


def fixtures():
    """None means no observed transactions, zero means a recorded zero net month."""
    return {
        'stable': [24000]*24,
        'rising': [12000+500*i for i in range(24)],
        'falling': [30000-600*i for i in range(24)],
        'seasonal': [18000, 18000, 20000, 25000, 22000, 19000, 18000, 21000, 30000, 32000, 23000, 28000]*2,
        'one_off_shocks': [20000]*5+[60000]+[20000]*8+[5000]+[20000]*9,
        'irregular_signed': [10000, 0, -2500, 18000, 6000, 0, 25000, -1000]*3,
        'missing_months': [18000]*5+[None]+[21000]*7+[None]+[19000]*10,
        'zero_net': [0]*24,
        'short_history': [19000, 20000, 21000],
    }


def add_month(db, user_id, month, net):
    if net is None:
        return
    # Independent construction: gross spending minus reimbursement = net.
    # Even zero months have observed spending (a fully reimbursed shared expense).
    gross = max(0, net) + 100
    back = gross - net
    for day, amount, category, direction in (
        (5, 35000, 'Income', 'Income'),
        (10, gross, 'Shared expenses', 'Expense'),
        (15, back, 'Shared expenses', 'Income'),
        (20, 9999, 'Transfers', 'Expense'),
        (21, 8888, 'Transfers', 'Income'),
    ):
        db.add(Transaction(user_id=user_id, date=month.replace(day=day), amount=money(amount),
                           category=category, transaction_type=direction, description='synthetic'))


def month_key(month):
    return month.isoformat()[:7]


def baselines(history):
    """Independent fixed comparators using the exact same past window."""
    a, b, c = history[-3:]
    return {'last_month': money(c), 'moving_average_3': money((a+b+c)/3),
            'weighted_average_3': money((a+2*b+3*c)/6)}


def backtest(db, user_id, values, start=START):
    """Cutoff = first day of month i. No complete data from i onwards in fit.

    Current baseline is 1 step ahead; API future forecasts are 2–4 steps ahead.
    Last-month and both averages are evaluated on the same scored pairs.
    """
    records = []
    skipped = Counter()
    selection = Counter()
    for i in range(1, len(values)):
        origin = shift_month(start, i)
        result = get_expense_prediction(db, user_id, 3, today=origin)
        if result['status'] != 'ready':
            skipped['insufficient_history_origins'] += 1
            continue
        selection[result['model']] += 1
        retained = result['history_months']
        history = [money(v) for v in values[i-retained:i]]
        # Also verifies that the service sees precisely the intended past totals.
        assert [money(r['net_expense']) for r in result['history']] == history
        assert [r['month'] for r in result['history']] == [month_key(shift_month(start, j)) for j in range(i-retained, i)]
        comparisons = baselines(history)
        estimates = [result['current_month']['baseline_net_expense']] + [r['predicted_net_expense'] for r in result['forecasts']]
        assert [r['month'] for r in result['forecasts']] == [month_key(shift_month(origin, j)) for j in (1,2,3)]
        for forecast in result['forecasts']:
            assert sum(money(c['amount']) for c in forecast['categories']) == money(forecast['predicted_net_expense'])
        for h, estimate in zip(HORIZONS, estimates):
            j = i+h-1
            if j >= len(values):
                skipped['beyond_fixture_pairs'] += 1
                continue
            if values[j] is None:
                skipped['missing_target_pairs'] += 1
                continue
            records.append({'origin': month_key(origin), 'target': month_key(shift_month(start,j)),
                            'horizon': h, 'selected_model': result['model'], 'actual': float(money(values[j])),
                            'deployed': float(money(estimate)), **{k:float(v) for k,v in comparisons.items()}})
    return records, dict(skipped), dict(selection)


def summarize(records):
    return {str(h): {m: metrics([r['actual'] for r in records if r['horizon']==h],
                               [r[m] for r in records if r['horizon']==h]) for m in METHODS} for h in HORIZONS}


def validate_twin(db, user_id):
    """Hand-calculated checks on the stable fixture, not forecasts of actual users."""
    as_of = date(2024, 12, 1)
    before = db.query(Transaction).count()
    p = profile(db, user_id, today=as_of)
    assert p['status']=='ready'
    assert p['baseline']['monthly_income']==35000
    assert p['baseline']['monthly_expense']==24000
    assert p['baseline']['monthly_surplus']==11000
    assert p['actual_savings'] is None
    assert all(r['net_cash_flow']==11000 for r in p['behaviour']['monthly_history'])
    checks = {'state_and_accounting': True}
    scenarios = {
        'no_change': (SimulationRequest(months=12), 132000, 0),
        'spending_reduction': (SimulationRequest(months=6, category_change_percent={'Shared expenses':-25}), 102000, 36000),
        'income_reduction': (SimulationRequest(months=3, income_change_percent=-20), 12000, -21000),
        'combined_changes': (SimulationRequest(months=3, income_change_percent=10, extra_monthly_expense=500, one_time_expense=10000, one_time_month=2), 32000, -1000),
    }
    for name, (request, total, diff) in scenarios.items():
        r = simulate(db, user_id, request, today=as_of)
        assert r['status']=='ready'
        assert r['total_scenario_surplus']==total and r['surplus_difference']==diff, name
        assert sum(money(m['scenario_surplus']) for m in r['months'])==money(total)
        checks[name]=True
    r = simulate(db,user_id,SimulationRequest(months=2,starting_savings=1000,one_time_expense=20000),today=as_of)
    assert r['first_projected_shortfall_month']=='2025-01' and r['months'][0]['scenario_ending_savings']==-8000
    checks['shortfall']=True
    r = simulate(db,user_id,SimulationRequest(months=3,starting_savings=1000,savings_goal=23000),today=as_of)
    assert r['goal_reached_month']=='2025-02' and r['goal_status']=='reached'
    checks['goal']=True
    assert db.query(Transaction).count()==before and not db.dirty and not db.new and not db.deleted
    checks['read_only']=True
    return checks


def evaluate():
    engine = create_engine('sqlite://')
    Base.metadata.create_all(engine)
    try:
        with Session(engine) as db:
            scenarios = fixtures()
            for uid, (name, values) in enumerate(scenarios.items(),1):
                db.add(User(id=uid, username=name, email=f'{name}@example.invalid', hashed_password='synthetic'))
                for i, net in enumerate(values):
                    add_month(db, uid, shift_month(START,i), net)
            db.commit()
            cases, pooled = {}, []
            for uid, (name, values) in enumerate(scenarios.items(),1):
                rows, skipped, selected = backtest(db, uid, values)
                cases[name] = {'fixture_months':len(values), 'observed_months':sum(v is not None for v in values),
                               'skipped':skipped, 'selected_models':selected, 'metrics':summarize(rows), 'pairs':rows}
                pooled.extend(rows)
            return {'methodology': {'data':'deterministic synthetic monthly ledgers, not independent real users',
                     'origin':'first day of historical month; earlier complete-calendar months only for fitting',
                     'horizons':{'1':'current-month baseline','2':'next full month','3':'second future full month','4':'third future full month'},
                     'wape':'100 * sum(abs(error)) / sum(abs(actual)); null when denominator is zero',
                     'pooling':'micro pooled forecast-target pairs per horizon; overlapping targets are not independent',
                     'model_selection':'unchanged production selection; no tuning on these fixtures'},
                    'pooled_metrics':summarize(pooled), 'cases':cases, 'twin_checks':validate_twin(db,1)}
    finally:
        engine.dispose()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, help='Optional path for JSON report (synthetic data only).')
    args = parser.parse_args()
    report = evaluate()
    print('Synthetic rolling-origin forecast evaluation (INR)')
    for horizon, results in report['pooled_metrics'].items():
        print(f'\nHorizon {horizon}:')
        for name, row in results.items():
            print(f'  {name:20s} n={row["n"]:3d} MAE={row["mae"]} RMSE={row["rmse"]} WAPE={row["wape_percent"]}%')
    print(f'\nDigital Twin checks: {sum(report["twin_checks"].values())}/{len(report["twin_checks"])} passed')
    if args.output:
        args.output.write_text(json.dumps(report, indent=2, allow_nan=False)+'\n', encoding='utf-8')
        print(f'Report: {args.output}')


if __name__ == '__main__':
    main()
