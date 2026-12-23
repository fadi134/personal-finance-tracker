"""Phase 4 invariants, using disposable synthetic SQLite ledgers only."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from decimal import Decimal
from random import Random
from threading import Barrier
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import Session

from app.database.base import Base
from app.models.user import User
from app.models.transaction import Transaction
from app.models.merchant import Merchant
from app.models.merchant_memory import MerchantMemory
from app.models.category_correction import CategoryCorrection
from app.models.budget import Budget
from app.parsers.base import ParsedRow
from app.services import statement_import_service as imports
from app.services.analytics_service import get_advanced_analytics, get_monthly_timeline, get_twin_current_context
from app.services.dashboard_service import get_dashboard_summary, get_monthly_expenses
from app.services.manual_match_logic import ManualMatchIndex, find_manual_match

DAY = date(2026, 12, 10)


@pytest.fixture
def engine(tmp_path):
    engine = create_engine(f'sqlite:///{(tmp_path / "ledger.db").as_posix()}', connect_args={'timeout': 2})
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add_all([User(id=i, username=f'u{i}', email=f'u{i}@example.test', hashed_password='synthetic') for i in (1, 2)])
        db.commit()
    yield engine
    engine.dispose()


def row(ref=None):
    return ParsedRow(date=DAY, amount=Decimal('10.25'), transaction_type='Expense', balance=None,
                     description='Tea', raw_description='Tea', payee=None, payee_key=None,
                     external_ref=ref, bank='CSV', category='Food & Dining')


def test_dashboard_one_query_and_accounting(engine):
    with Session(engine) as db:
        entries = [('Income', None, '100.01'), ('Expense', None, '20.02'),
                   ('Income', 'Shared expenses', '5.01'), ('Income', 'Transfers', '50'),
                   ('Expense', 'Transfers', '60')]
        db.add_all([Transaction(user_id=1, date=DAY, description='sample', amount=Decimal(a),
                                transaction_type=d, category=c) for d,c,a in entries])
        db.add(Transaction(user_id=1, date=DAY.replace(month=11), description='salary', amount=100,
                           transaction_type='Income', category='Income'))
        db.add(Transaction(user_id=2, date=DAY, description='private', amount=999,
                           transaction_type='Expense'))
        db.commit()
        queries = []
        def count(*args):
            queries.append(args[2])
        event.listen(engine, 'before_cursor_execute', count)
        try:
            assert get_dashboard_summary(db, 1) == {'total_income': 200.01, 'total_expense': 15.01,
                'balance': 185.0, 'total_transactions': 6, 'transfers_in': 50., 'transfers_out': 60.}
            assert len(queries) == 1
            queries.clear()
            assert get_monthly_expenses(db, 1) == [{'month': '2026-12', 'expense': 15.01}]
            assert len(queries) == 1
            assert get_dashboard_summary(db, 999)['total_transactions'] == 0
            assert get_monthly_expenses(db, 999) == []
        finally:
            event.remove(engine, 'before_cursor_execute', count)


def test_twin_lightweight_context_matches_full_analytics(engine):
    with Session(engine) as db:
        for month in (8, 9, 10, 11, 12):
            db.add(Transaction(user_id=1, date=DAY.replace(month=month), description='Netflix', payee='Netflix',
                               amount=Decimal('199.99'), transaction_type='Expense', category='Entertainment'))
            db.add(Transaction(user_id=1, date=DAY.replace(month=month), description='Salary', amount=10000,
                               transaction_type='Income', category=None))
        db.add(Transaction(user_id=2, date=DAY, description='other', amount=12345, transaction_type='Expense'))
        db.commit()
        start = DAY.replace(month=8, day=1)
        full = get_advanced_analytics(db, 1, start, DAY)
        assert get_monthly_timeline(db, 1, start, DAY) == full['timeline']
        start = DAY.replace(day=1)
        full = get_advanced_analytics(db, 1, start, DAY)
        assert full['possible_subscriptions']
        assert get_twin_current_context(db, 1, start, DAY) == {k: full[k] for k in
                    ('summary', 'recurring_expenses', 'possible_subscriptions')}


def test_index_preserves_manual_match_order_and_multiplicity():
    rng = Random(42)
    manual = [SimpleNamespace(id=i, date=DAY+timedelta(days=rng.randrange(-3,4)),
              amount=Decimal(rng.randrange(1,5)), transaction_type=rng.choice(['Income','Expense']))
              for i in range(1, 401)]
    rng.shuffle(manual)
    index = ManualMatchIndex(manual)
    used = set()
    for _ in range(500):
        incoming = SimpleNamespace(date=DAY+timedelta(days=rng.randrange(-3,4)),
                   amount=Decimal(rng.randrange(1,5)), transaction_type=rng.choice(['Income','Expense']))
        expected = find_manual_match(incoming, manual, used)
        assert index.take(incoming) is expected
        if expected:
            used.add(expected.id)


def test_duplicate_only_does_not_load_categorizer(engine, monkeypatch):
    with Session(engine, autoflush=False) as db:
        assert imports.save_parsed_rows(db, [row(), row()], 1, 'CSV')['imported'] == 2
        def forbidden(*args):
            pytest.fail('duplicate-only import initialized categorizer')
        monkeypatch.setattr(imports.Categorizer, 'for_user', forbidden)
        assert imports.save_parsed_rows(db, [row(), row()], 1, 'PDF')['duplicates'] == 2


@pytest.mark.parametrize('referenced', [False, True])
def test_concurrent_same_statement_serializes(engine, referenced):
    barrier = Barrier(2)
    def run():
        with Session(engine, autoflush=False) as db:
            # Simulate authentication read before the service takes the writer lock.
            assert db.get(User, 1)
            barrier.wait(timeout=5)
            rows = [row(str(i) if referenced else None) for i in range(2)]
            return imports.save_parsed_rows(db, rows, 1, 'CSV')
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = [f.result(timeout=10) for f in [pool.submit(run), pool.submit(run)]]
    assert sorted(r['imported'] for r in results) == [0, 2]
    assert sorted(r['duplicates'] for r in results) == [0, 2]
    with Session(engine) as db:
        assert db.query(Transaction).count() == 2


def test_busy_database_rolls_back_and_can_retry(engine):
    with engine.connect() as locked, Session(engine, autoflush=False) as db:
        locked.exec_driver_sql('BEGIN IMMEDIATE')
        db.execute(text('PRAGMA busy_timeout=30'))
        with pytest.raises(imports.ImportBusyError):
            imports.save_parsed_rows(db, [row()], 1, 'CSV')
        assert not db.in_transaction()
        locked.rollback()
        assert imports.save_parsed_rows(db, [row()], 1, 'CSV')['imported'] == 1


def test_import_with_existing_physical_transaction(engine):
    with Session(engine, autoflush=False) as db:
        db.execute(text('BEGIN'))
        assert imports.save_parsed_rows(db, [row()], 1, 'CSV')['imported'] == 1
        assert imports.save_parsed_rows(db, [row()], 1, 'CSV')['duplicates'] == 1


def test_failure_releases_writer_without_partial_save(engine, monkeypatch):
    class Failing:
        calls = 0
        def categorize(self, *args):
            self.calls += 1
            if self.calls == 2:
                raise RuntimeError('synthetic failure')
            return SimpleNamespace(category='Food & Dining', source='rule', confidence=1., reason='synthetic', needs_review=False)
    monkeypatch.setattr(imports.Categorizer, 'for_user', lambda *args: Failing())
    with Session(engine, autoflush=False) as db:
        with pytest.raises(RuntimeError):
            imports.save_parsed_rows(db, [row(), row()], 1, 'CSV')
        assert not db.in_transaction()
    with Session(engine) as db:
        assert db.query(Transaction).count() == 0
        assert imports.save_parsed_rows(db, [row()], 1, 'CSV')['imported'] == 1


def test_import_routes_return_retryable_busy_response(monkeypatch):
    from io import BytesIO
    from fastapi import HTTPException, UploadFile
    monkeypatch.setenv("SECRET_KEY", "phase4-synthetic-test-key-not-for-production-123456")
    from app.api.routes import import_routes, pdf_import
    from app.parsers.base import ParseResult
    from app.parsers.statement_reader import StatementRead

    def busy(*args, **kwargs):
        raise imports.ImportBusyError('Database is busy. Retry the import.')
    monkeypatch.setattr(import_routes, 'save_parsed_rows', busy)
    monkeypatch.setattr(pdf_import, 'save_parsed_rows', busy)
    monkeypatch.setattr(pdf_import, 'read_statement', lambda *args: StatementRead(ParseResult(rows=[row()]), ()))
    csv_file = UploadFile(filename='sample.csv', file=BytesIO(b'date,description,amount,type\n2026-12-10,Tea,10.25,Expense\n'))
    pdf_file = UploadFile(filename='sample.pdf', file=BytesIO(b'%PDF-1.7\nsynthetic'))
    user = SimpleNamespace(id=1)
    for call in [lambda: import_routes.upload_csv(False, csv_file, None, user),
                 lambda: pdf_import.import_pdf(bank='sbi', password=None, file=pdf_file,
                                               ocr_preview_token=None, db=None, current_user=user)]:
        with pytest.raises(HTTPException) as exc:
            call()
        assert exc.value.status_code == 503
        assert exc.value.headers['Retry-After'] == '1'
