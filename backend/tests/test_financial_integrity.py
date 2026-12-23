"""Ledger boundary and cross-module checks using only synthetic data."""
from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.database.base import Base
from app.models.user import User
from app.models.transaction import Transaction
from app.models.merchant import Merchant
from app.models.merchant_memory import MerchantMemory
from app.models.category_correction import CategoryCorrection
from app.models.budget import Budget
from app.parsers.base import ParsedRow
from app.parsers.csv_parser import parse_csv
from app.schemas.digital_twin import SimulationRequest
from app.services.analytics_service import get_advanced_analytics
from app.services.dashboard_service import get_dashboard_summary
from app.services.digital_twin_service import profile, simulate
from app.services.expense_prediction_service import get_expense_prediction
from app.services.financial_nlp_service import chat
from app.services.statement_import_service import save_parsed_rows
from app.utils.money_validation import InvalidStatementMoney

DAY = date(2026, 12, 10)


@pytest.fixture
def ledger():
    engine = create_engine('sqlite://')
    Base.metadata.create_all(engine)
    with Session(engine, autoflush=False) as db:
        db.add_all([User(id=i, username=f'u{i}', email=f'u{i}@example.com', hashed_password='test') for i in (1, 2)])
        db.commit()
        yield db
    engine.dispose()


def parsed(description='Tea', balance=None, amount='50.00', ref=None):
    return ParsedRow(date=DAY, amount=Decimal(amount), transaction_type='Expense',
        balance=Decimal(balance) if balance is not None else None,
        description=description, raw_description=description, payee=None, payee_key=None,
        external_ref=ref, bank='CSV', category='Food & Dining')


def upload(db, rows, user=1):
    return save_parsed_rows(db, rows, user, 'CSV')


@pytest.mark.parametrize('amount', ['12abc34', '1e3', '1,2,3', '0.001', '10000000000', 'NaN', 'Infinity', '0'])
def test_bad_csv_amount_is_not_silently_changed(amount):
    result = parse_csv(f'date,description,amount,type\n2026-12-10,Tea,"{amount}",Expense\n'.encode())
    assert not result.rows and result.errors


@pytest.mark.parametrize('text,expected', [('₹ 1,23,456.70', '123456.70'), ('INR 1,200.00', '1200.00'), ('Rs. 15.20', '15.20'), ('0.0100', '0.01')])
def test_valid_money_formats(text, expected):
    result = parse_csv(f'date,description,amount,type\n2026-12-10,Tea,"{text}",Expense\n'.encode())
    assert not result.errors and result.rows[0].amount == Decimal(expected)


def test_bad_balance_cannot_become_wildcard():
    result = parse_csv(b'date,description,amount,type,balance\n2026-12-10,Tea,50,Expense,12oops34\n')
    assert not result.rows and result.errors


@pytest.mark.parametrize('amount', ['NaN', 'Infinity', '-1', '0.001', '10000000000'])
def test_service_rejects_invalid_money_before_any_write(ledger, amount):
    with pytest.raises(InvalidStatementMoney):
        upload(ledger, [parsed(), parsed(amount=amount)])
    assert ledger.query(Transaction).count() == 0


def test_long_description_reimport_preserves_distinct_suffixes(ledger):
    prefix = 'Long narration ' * 20
    # CSV already clips its display text, while the PDF parser may return full text.
    csv = parse_csv(('date,description,amount,type\n' +
        f'2026-12-10,{prefix}alpha,50,Expense\n2026-12-10,{prefix}beta,50,Expense\n').encode())
    assert not csv.errors
    assert csv.rows[0].description == csv.rows[1].description
    assert upload(ledger, csv.rows)['imported'] == 2
    assert upload(ledger, csv.rows)['duplicates'] == 2
    assert upload(ledger, [parsed(prefix + 'gamma')])['imported'] == 1
    assert upload(ledger, [parsed(prefix + 'gamma')])['duplicates'] == 1
    assert upload(ledger, csv.rows, user=2)['imported'] == 2
    assert ledger.query(Transaction).filter_by(user_id=1).count() == 3


def test_existing_row_cannot_cover_both_exact_and_wildcard_balance(ledger):
    known = parsed(balance='1000')
    unknown = parsed()
    assert upload(ledger, [known])['imported'] == 1
    result = upload(ledger, [unknown, known])
    assert result['duplicates'] == result['imported'] == 1
    assert upload(ledger, [unknown, known])['duplicates'] == 2
    assert ledger.query(Transaction).count() == 2


def test_reference_and_unreferenced_rows_are_not_double_counted(ledger):
    referenced = parsed(ref='test-reference')
    assert upload(ledger, [referenced])['imported'] == 1
    result = upload(ledger, [referenced, parsed()])
    assert result['duplicates'] == result['imported'] == 1
    assert upload(ledger, [referenced, parsed()])['duplicates'] == 2


def test_identical_purchase_multiplicity(ledger):
    assert upload(ledger, [parsed(), parsed()])['imported'] == 2
    result = upload(ledger, [parsed(), parsed(), parsed()])
    assert result['duplicates'] == 2 and result['imported'] == 1
    assert upload(ledger, [parsed(), parsed(), parsed()])['duplicates'] == 3


def test_financial_modules_reconcile_with_refunds_and_reimbursements(ledger):
    entries = [('1000.25', 'Income', 'Income'), ('20.01', 'Income', 'Refunds'),
        ('100.10', 'Expense', 'Groceries'), ('10.10', 'Expense', 'Shared expenses'),
        ('5.05', 'Income', 'Shared expenses'), ('999.99', 'Expense', 'Transfers')]
    for month in (8, 9, 10, 11, 12):
        for amount, direction, category in entries:
            ledger.add(Transaction(user_id=1, date=DAY.replace(month=month), description='synthetic',
                amount=Decimal(amount), transaction_type=direction, category=category))
    ledger.add(Transaction(user_id=2, date=DAY, description='other', amount=Decimal('900'),
        transaction_type='Expense', category='Groceries'))
    ledger.commit()
    analytics = get_advanced_analytics(ledger, 1, DAY.replace(day=1), DAY)['summary']
    assert analytics['total_income'] == 1020.26
    assert analytics['total_expense'] == 105.15
    assert analytics['net_cash_flow'] == 915.11
    assert get_dashboard_summary(ledger, 1)['balance'] == 4575.55
    assert get_expense_prediction(ledger, 1, 1, today=DAY)['forecasts'][0]['predicted_net_expense'] == 105.15
    twin = profile(ledger, 1, today=DAY)
    assert twin['current_month']['net_cash_flow'] == twin['baseline']['monthly_surplus'] == 915.11
    assert chat(ledger, 1, 'How much did I spend this month?', today=DAY)['evidence']['total_expense'] == 105.15
    scenario = simulate(ledger, 1, SimulationRequest(months=12, category_change_percent={'Groceries': -50}), today=DAY)
    assert scenario['surplus_difference'] == 600.60
    assert scenario['total_scenario_surplus'] == 11581.92
    assert ledger.query(Transaction).count() == 31
