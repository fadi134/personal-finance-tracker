import csv
from datetime import date
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.services.categorization_service import Categorizer, MerchantMatcher, REVIEW_BELOW
from app.services.ml_category_model import model_path, predictor_for_user
from scripts.train_category_model import train, write_model


@pytest.fixture
def model_dir(tmp_path, monkeypatch):
    monkeypatch.setenv('CATEGORY_MODEL_DIR', str(tmp_path))
    return tmp_path


@pytest.fixture
def starter(model_dir):
    pytest.importorskip('sklearn')
    with open(Path(__file__).parents[1] / 'scripts' / 'category_starter.csv', encoding='utf-8') as f:
        model = train(list(csv.DictReader(f)))
    write_model(model)
    return model


def test_no_model_preserves_existing_default(model_dir):
    assert predictor_for_user(1) is None
    assert Categorizer(MerchantMatcher([]), {}).categorize('UNKNOWN NAME', None, 'Expense').source == 'default'


def test_starter_predicts_unseen_phrase_and_abstains_for_unknown_name(starter):
    c = Categorizer(MerchantMatcher([]), {}, predictor_for_user(1))
    r = c.categorize('UPI/DR/GREEN LEAF PHARMACY', None, 'Expense')
    assert (r.category, r.source) == ('Healthcare', 'ml')
    assert r.needs_review and r.confidence < REVIEW_BELOW and 'please check' in r.reason
    assert c.categorize('RAHUL', None, 'Expense').source == 'default'
    assert c.categorize('FREELANCE INVOICE', None, 'Income').category == 'Income'
    assert c.categorize('PHARMACY', None, 'Income').source == 'default'


def test_existing_layers_take_priority_even_over_ml(model_dir):
    def never(*args):
        pytest.fail('ML must not run when existing layers have a result')
    merchant = SimpleNamespace(merchant_name='SWIGGY', normalized_name='SWIGGY', aliases='', category='Food & Dining')
    c = Categorizer(MerchantMatcher([merchant]), {('alex', 'Expense'): 'Groceries'}, never)
    assert c.categorize('ALEX', 'alex', 'Expense').source == 'memory'
    assert c.categorize('SALARY', None, 'Income').source == 'rule'
    assert c.categorize('SWIGGY', None, 'Expense').source == 'dictionary'
    assert c.categorize('SWIGGY', None, 'Income').source == 'dictionary'  # weak dictionary still wins


def test_personal_model_not_shared(starter):
    personal = dict(starter, owner=42)
    write_model(personal)
    assert predictor_for_user(42)('GREEN LEAF PHARMACY', 'Expense')[2] == 'personal'
    assert predictor_for_user(43)('GREEN LEAF PHARMACY', 'Expense')[2] == 'starter'
    model_path().unlink()
    assert predictor_for_user(43) is None
    assert predictor_for_user(42)('GREEN LEAF PHARMACY', 'Expense')[2] == 'personal'


def test_corrupt_or_misowned_artifact_fails_closed(model_dir, starter):
    model_path(1).write_text('{not json', encoding='utf-8')
    assert predictor_for_user(1)('GREEN LEAF PHARMACY', 'Expense')[2] == 'starter'
    model_path(1).write_bytes(model_path().read_bytes())  # wrong owner
    model_path().unlink()
    assert predictor_for_user(1) is None


def test_insufficient_data_does_not_create_model(model_dir):
    pytest.importorskip('sklearn')
    with pytest.raises(ValueError, match='Too little'):
        train([{'direction': 'Expense', 'category': 'Groceries', 'description': 'grocery shop'}]*20, 1)
    assert not model_path(1).exists()


def test_binary_personal_model(starter):
    with open(Path(__file__).parents[1] / 'scripts' / 'category_starter.csv', encoding='utf-8') as f:
        rows = [r for r in csv.DictReader(f) if r['category'] in ('Groceries', 'Healthcare')]
    model = train(rows, 7)
    write_model(model)
    p = predictor_for_user(7)
    assert p('GREEN LEAF PHARMACY', 'Expense')[0] == 'Healthcare'
    assert p('LOCAL GROCERY SUPERMARKET', 'Expense')[0] == 'Groceries'


def test_manual_and_import_use_same_ml_and_review(starter):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.database.base import Base
    from app.models.user import User
    from app.models.merchant_memory import MerchantMemory  # register table
    import app.models
    from app.parsers.base import ParsedRow
    from app.schemas.transaction import TransactionCreate
    from app.services import transaction_service as tx
    from app.services.statement_import_service import save_parsed_rows
    engine = create_engine('sqlite://')
    Base.metadata.create_all(engine)
    try:
        with Session(engine) as db:
            db.add(User(id=1, username='mltest', email='mltest@example.com', hashed_password='test'))
            db.commit()
            description = 'GREEN LEAF PHARMACY'
            suggestion = tx.suggest_category(db, 1, description, 'Expense')
            assert suggestion.source == 'ml' and suggestion.needs_review
            row = tx.create_transaction(db, TransactionCreate(date=date(2026, 1, 1), description=description,
                    amount='100', transaction_type='Expense'), 1)
            assert row.category == 'Healthcare' and row.predicted_source == 'ml'
            parsed = ParsedRow(date=date(2026, 2, 1), amount=Decimal('250'), transaction_type='Expense',
                    balance=Decimal('750'), description=description, raw_description=description,
                    payee=description, payee_key='greenleafpharmacy', external_ref='ml-test', bank='SBI')
            assert save_parsed_rows(db, [parsed], 1, 'PDF')['imported'] == 1
            assert len(tx.get_transactions(db, 1, needs_review=True, category_source='ml')) == 2
    finally:
        engine.dispose()
