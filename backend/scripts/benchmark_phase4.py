"""Repeatable synthetic benchmark; never opens the application's finance.db.

Run from backend: python -m scripts.benchmark_phase4
Run the same script on a Phase 3 checkout for comparison. Output is JSON.
"""
import hashlib
import json
import os
import shutil
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter
from types import SimpleNamespace
import tracemalloc

from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session
from app.database.base import Base
from app.models.user import User
from app.models.transaction import Transaction
from app.models.merchant import Merchant
from app.models.merchant_memory import MerchantMemory
from app.models.category_correction import CategoryCorrection
from app.models.budget import Budget
from app.parsers.base import ParsedRow
from app.services.dashboard_service import get_dashboard_summary, get_monthly_expenses
from app.services.digital_twin_service import profile
from app.services.expense_prediction_service import shift_month
from app.services.statement_import_service import save_parsed_rows
from app.services import manual_match_logic as matching

TODAY = date(2026, 12, 10)
REPEATS = 5


def seed(engine):
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add_all([User(id=i, username=f'synthetic{i}', email=f'user{i}@example.test',
                         hashed_password='benchmark-only') for i in (1, 2)])
        db.commit()
        items = []
        for offset in range(-23, 1):
            month = shift_month(TODAY.replace(day=1), offset)
            for i in range(400):
                direction, category = [('Expense', 'Groceries'), ('Expense', 'Food & Dining'),
                    ('Income', 'Income'), ('Income', 'Shared expenses'),
                    ('Expense', 'Transfers'), ('Income', None), ('Expense', None)][i % 7]
                items.append(dict(user_id=1, date=month.replace(day=1+i%9),
                                  description=f'Synthetic shop {i%25}', payee=f'Shop {i%25}',
                                  amount=Decimal(i+1)/100, transaction_type=direction,
                                  category=category, source='CSV'))
            for i in range(100):
                items.append(dict(user_id=2, date=month, description='Other user',
                                  amount=500, transaction_type='Expense', source='CSV'))
        db.bulk_insert_mappings(Transaction, items)
        db.bulk_insert_mappings(Merchant, [dict(merchant_name=f'Synthetic merchant {i}',
            normalized_name=f'SYNTHETIC MERCHANT {i}', category='Groceries') for i in range(6210)])
        db.commit()
    rows = [ParsedRow(date=TODAY, description=f'Benchmark row {i}', raw_description=f'Benchmark row {i}',
                       amount=Decimal('10.25'), transaction_type='Expense', balance=None, payee=None,
                       payee_key=None, external_ref=f'benchmark-{i}', bank='CSV', category='Groceries')
            for i in range(300)]
    with Session(engine, autoflush=False) as db:
        assert save_parsed_rows(db, rows, 1, 'CSV')['imported'] == len(rows)
    return rows


def measure(fn, counts):
    fn()  # warm-up outside timings
    timings, selects, sql_counts = [], [], []
    for _ in range(REPEATS):
        counts.clear()
        start = perf_counter()
        result = fn()
        timings.append((perf_counter()-start)*1000)
        selects.append(sum(s.lstrip().upper().startswith('SELECT') for s in counts))
        sql_counts.append(len(counts))
    counts.clear()
    tracemalloc.start()
    try:
        fn()
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    digest = hashlib.sha256(json.dumps(result, sort_keys=True).encode()).hexdigest()
    return dict(median_ms=round(median(timings), 3), select_count=int(median(selects)),
                sql_count=int(median(sql_counts)), python_peak_kib=round(peak/1024, 1),
                result_sha256=digest)


def manual_matching():
    manual = [SimpleNamespace(id=i, date=TODAY-timedelta(days=i%3), amount=Decimal(i%100+1),
                               transaction_type='Expense') for i in range(1, 4001)]
    incoming = [SimpleNamespace(date=TODAY, amount=Decimal(i%100+1), transaction_type='Expense')
                for i in range(1000)]
    if hasattr(matching, 'ManualMatchIndex'):
        index = matching.ManualMatchIndex(manual)
        matches = [index.take(r) for r in incoming]
    else:
        used, matches = set(), []
        for r in incoming:
            match = matching.find_manual_match(r, manual, used)
            if match:
                used.add(match.id)
            matches.append(match)
    return [r.id if r else None for r in matches]


def _run():
    with TemporaryDirectory(prefix='finance-benchmark-') as tmp:
        models = Path(tmp) / 'models'
        models.mkdir()
        starter = Path(__file__).resolve().parents[1] / 'category_models' / 'starter.json'
        if starter.is_file():
            shutil.copyfile(starter, models / 'starter.json')
        os.environ['CATEGORY_MODEL_DIR'] = str(models)
        engine = create_engine(f'sqlite:///{(Path(tmp)/"synthetic.db").as_posix()}')
        rows = seed(engine)
        counts = []
        def count(*args):
            counts.append(args[2])
        event.listen(engine, 'before_cursor_execute', count)
        def call(fn, *args, **kwargs):
            with Session(engine, autoflush=False) as db:
                return fn(db, 1, *args, **kwargs)
        def reimport():
            with Session(engine, autoflush=False) as db:
                return save_parsed_rows(db, rows, 1, 'CSV')
        tasks = {'dashboard_summary': lambda: call(get_dashboard_summary),
                 'monthly_expenses': lambda: call(get_monthly_expenses),
                 'digital_twin_profile': lambda: call(profile, today=TODAY),
                 'duplicate_reimport': reimport, 'manual_matching': manual_matching}
        results = {name: measure(fn, counts) for name, fn in tasks.items()}
        with engine.connect() as conn:
            plans = {}
            for name, query in {'user_date': 'SELECT * FROM transactions WHERE user_id=1 AND date BETWEEN \'2026-01-01\' AND \'2026-12-31\'',
                                'user_ref': "SELECT external_ref FROM transactions WHERE user_id=1 AND external_ref IN ('benchmark-1', 'benchmark-2')"}.items():
                plans[name] = [r[3] for r in conn.exec_driver_sql('EXPLAIN QUERY PLAN '+query)]
        engine.dispose()
    print(json.dumps({'repeats': REPEATS, 'ledger_rows': 12300, 'merchant_rows': 6210,
                      'duplicate_upload_rows': 300, 'manual_candidates': 4000, 'manual_incoming': 1000,
                      'measurements': results, 'query_plans': plans}, indent=2))


def main():
    previous = os.environ.get('CATEGORY_MODEL_DIR')
    try:
        _run()
    finally:
        if previous is None:
            os.environ.pop('CATEGORY_MODEL_DIR', None)
        else:
            os.environ['CATEGORY_MODEL_DIR'] = previous


if __name__ == '__main__':
    main()
