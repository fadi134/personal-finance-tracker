from datetime import date

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from scripts.train_category_model import collect_personal_rows, training_status, main
from app.database.base import Base
from app.models.user import User
from app.models.transaction import Transaction
from app.models.category_correction import CategoryCorrection
import app.models  # noqa: F401


def test_current_explicit_labels_and_history_are_scoped_and_not_duplicated():
    engine = create_engine('sqlite://')
    Base.metadata.create_all(engine)
    try:
        with Session(engine) as db:
            db.add_all([User(id=i, username=f'user{i}', email=f'u{i}@example.com', hashed_password='test') for i in (1, 2)])
            db.flush()
            def tx(i, owner, description, source, category):
                return Transaction(id=i, user_id=owner, date=date(2026,1,1), description=description,
                                   transaction_type='Expense', amount=100, category=category, category_source=source)
            def correction(i, owner, transaction, description, category):
                return CategoryCorrection(id=i, user_id=owner, transaction_id=transaction,
                                          description=description, amount=100, direction='Expense', new_category=category)
            db.add_all([tx(1,1,'current grocery','user','Groceries'), tx(2,1,'unconfirmed','ml','Shopping'),
                        tx(3,2,'other user','user','Healthcare'), tx(4,1,'manual lunch','user','Food & Dining'),
                        correction(1,1,1,'old description','Shopping'), correction(2,1,2,'old unconfirmed','Shopping'),
                        correction(3,1,100,'deleted payment','Shopping'), correction(4,1,100,'deleted payment','Groceries'),
                        correction(5,2,101,'private other history','Shopping')])
            db.commit()
            actual = {(r['description'], r['category']) for r in collect_personal_rows(db,1)}
            assert actual == {('current grocery','Groceries'), ('manual lunch','Food & Dining'), ('deleted payment','Groceries')}
    finally:
        engine.dispose()


def test_status_matches_minimums_and_discards_conflicts():
    def row(text, label):
        return {'description':text,'direction':'Expense','category':label}
    rows = [row('grocery '+s,'Groceries') for s in ('apple','milk','bread','rice','fruit')]
    rows += [row('cafe '+s,'Food & Dining') for s in ('lunch','dinner','meal','coffee','snack')]
    rows += [row('grocery apple 123','Groceries'), row('ambiguous shop','Shopping'),row('ambiguous shop','Groceries')]
    s = training_status(rows)['Expense']
    assert s['eligible'] and s['retained_descriptions']==10 and s['conflicting_descriptions']==1
    assert not training_status(rows[:5])['Expense']['eligible']


def test_status_does_not_write_artifact(tmp_path, monkeypatch):
    monkeypatch.setenv('CATEGORY_MODEL_DIR',str(tmp_path))
    assert main(['--starter','--status']) == 0
    assert not list(tmp_path.iterdir())
