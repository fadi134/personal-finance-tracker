"""Synthetic service / authenticated in-process API benchmark, no real ledger access."""
import argparse
import json
import math
import platform
import secrets
import sys
import tracemalloc
from contextlib import contextmanager
from datetime import date
from decimal import Decimal
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter

from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session
from app.database.base import Base
from app.models.user import User
from app.models.transaction import Transaction
from app.models.budget import Budget
from app.models.merchant import Merchant
from app.models.merchant_memory import MerchantMemory
from app.models.category_correction import CategoryCorrection
from app.schemas.digital_twin import SimulationRequest
from app.services.dashboard_service import get_dashboard_summary
from app.services.analytics_service import get_advanced_analytics
from app.services.expense_prediction_service import get_expense_prediction, shift_month
from app.services.digital_twin_service import profile, simulate
from app.services.financial_nlp_service import chat


@contextmanager
def synthetic_ledger(path, rows, today):
    engine = create_engine(f'sqlite:///{Path(path).as_posix()}', connect_args={'check_same_thread': False})
    @event.listens_for(engine, 'connect')
    def foreign_keys(connection, _):
        connection.execute('PRAGMA foreign_keys=ON')
    try:
        Base.metadata.create_all(engine)
        with Session(engine) as db:
            db.add_all([User(id=i, username=f'synthetic{i}', email=f'synthetic{i}@example.com',
                             hashed_password='benchmark-not-a-password') for i in (1, 2)])
            db.commit()
            # Six consecutive months, with income and expense in every month.
            for user, n in ((1, rows), (2, max(1, rows//10))):
                for start in range(0, n, 1000):
                    batch = []
                    for i in range(start, min(start+1000, n)):
                        income = (i//6)%4 == 0
                        batch.append(dict(user_id=user, date=shift_month(today.replace(day=1), -(i%6)),
                            description=f'Synthetic {"salary" if income else "grocery"} {i%12}',
                            payee=f'Synthetic merchant {i%12}', amount=Decimal('1000.00' if income else '100.25'),
                            transaction_type='Income' if income else 'Expense',
                            category='Income' if income else 'Groceries', source='CSV'))
                    db.bulk_insert_mappings(Transaction, batch)
                db.commit()
        yield engine
    finally:
        engine.dispose()


def nearest_rank(values, fraction):
    if not values or not 0 < fraction <= 1:
        raise ValueError('Require samples and a fraction in (0, 1].')
    return sorted(values)[math.ceil(len(values)*fraction)-1]


def measure(fn, repeats):
    expected = fn()  # warm-up; correctness and JSON serialization outside service timer
    times = []
    for _ in range(repeats):
        start = perf_counter()
        result = fn()
        times.append((perf_counter()-start)*1000)
        if result != expected:
            raise AssertionError('Benchmark workload returned inconsistent results')
    tracemalloc.start()
    try:
        result = fn()
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    if result != expected:
        raise AssertionError('Memory sample returned inconsistent results')
    return dict(samples=repeats, median_ms=round(median(times), 3),
                p95_ms=round(nearest_rank(times, .95), 3), max_ms=round(max(times), 3),
                python_peak_kib=round(peak/1024, 1),
                json_bytes=len(json.dumps(expected, ensure_ascii=False).encode('utf-8')))


@contextmanager
def isolated_api(engine):
    # No auth bypass: use a real signed token. The explicit synthetic key takes precedence over any .env.
    from fastapi.testclient import TestClient
    from app.database.connection import get_db, engine as default_engine
    from unittest.mock import patch as mock_patch
    import os
    with mock_patch.dict(os.environ, {'SECRET_KEY': secrets.token_hex(32)}):
        from app.main import app
        from app.utils import jwt
    def forbidden(*args, **kwargs):
        raise AssertionError('Unexpected access to application database')
    def db_override():
        with Session(engine, autoflush=False) as db:
            yield db
    # Block checkout as well as connection creation on the default engine.
    event.listen(default_engine, 'checkout', forbidden)
    try:
        with mock_patch.object(jwt, 'SECRET_KEY', secrets.token_hex(32)):
            headers = {'Authorization': 'Bearer '+jwt.create_access_token({'sub':'1'})}
            with mock_patch.dict(app.dependency_overrides, {get_db: db_override}):
                with TestClient(app) as client:
                    yield client, headers
    finally:
        event.remove(default_engine, 'checkout', forbidden)


def run_case(rows, repeats, api=False):
    today = date.today()
    with TemporaryDirectory(prefix='finance-phase7-') as tmp:
        with synthetic_ledger(Path(tmp)/'synthetic.sqlite', rows, today) as engine:
            def call(fn, *args, **kwargs):
                with Session(engine, autoflush=False) as db:
                    return fn(db, 1, *args, **kwargs)
            summary = call(get_dashboard_summary)
            assert summary['total_transactions'] == rows
            request = SimulationRequest(months=6, category_change_percent={'Groceries': -20})
            tasks = {'summary': lambda: call(get_dashboard_summary),
                     'analytics': lambda: call(get_advanced_analytics, shift_month(today.replace(day=1), -5), today),
                     'forecast': lambda: call(get_expense_prediction, 3, today=today),
                     'twin': lambda: call(profile, today=today),
                     'simulation': lambda: call(simulate, request, today=today),
                     'nlp': lambda: call(chat, 'How much did I spend this month?', today=today)}
            assert tasks['forecast']()['status'] == 'ready'
            assert tasks['simulation']()['status'] == 'ready'
            assert tasks['nlp']()['status'] == 'answered'
            service = {name: measure(fn, repeats) for name, fn in tasks.items()}
            result = dict(user_transactions=rows, other_user_transactions=max(1, rows//10), service=service)
            if api:
                with isolated_api(engine) as (client, headers):
                    def request_api(method, path, **kwargs):
                        response = client.request(method, path, headers=headers, **kwargs)
                        response.raise_for_status()
                        return response.json()
                    assert request_api('GET', '/dashboard/summary') == summary
                    routes = {'summary': ('GET','/dashboard/summary', {}),
                              'transactions_page': ('GET','/transactions/?limit=200', {}),
                              'analytics': ('GET','/dashboard/analytics', {'params':{'start_date':str(shift_month(today.replace(day=1), -5)), 'end_date':str(today)}}),
                              'forecast': ('GET','/dashboard/expense-prediction', {}),
                              'twin': ('GET','/digital-twin/profile', {}),
                              'simulation': ('POST','/digital-twin/simulate', {'json':request.model_dump(mode='json')}),
                              'nlp': ('POST','/assistant/chat', {'json':{'question':'How much did I spend this month?'}})}
                    result['api'] = {name: measure(lambda m=m,p=p,k=k: request_api(m,p,**k), repeats)
                                     for name,(m,p,k) in routes.items()}
            assert call(get_dashboard_summary) == summary  # read-only workloads
            return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sizes', nargs='+', type=int, default=[1000,10000,50000])
    parser.add_argument('--repeats', type=int, default=20)
    parser.add_argument('--api', action='store_true', help='Include real JWT-authenticated TestClient requests')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    if min(args.sizes)<24 or args.repeats<2:
        parser.error('Use at least 24 rows and two repetitions')
    report = dict(python=sys.version.split()[0], platform=platform.platform(), date=str(date.today()),
                  repeats=args.repeats, api_included=args.api,
                  cases=[run_case(n,args.repeats,args.api) for n in args.sizes])
    text = json.dumps(report, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text+'\n', encoding='utf-8')
    print(text)

if __name__ == '__main__':
    main()
