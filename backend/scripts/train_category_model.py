"""Train an optional review-only classifier, locally. Run from backend directory.

python -m scripts.train_category_model --starter
python -m scripts.train_category_model --user-id 1
"""
import argparse
import csv
import json
import os
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

from app.constants.categories import category_allowed
from app.services.ml_category_model import VERSION, features, model_path, words, MAX_BYTES


def distinct_rows(rows):
    """Collapse repeated normalized descriptions and exclude contradictory labels."""
    grouped = defaultdict(set)
    for row in rows:
        direction, category = row['direction'], row['category']
        text = ' '.join(words(row['description']))
        if direction in ('Income', 'Expense') and text and category_allowed(category, direction):
            grouped[(direction, text)].add(category)
    return grouped


def training_status(rows):
    grouped = distinct_rows(rows)
    status = {}
    for direction in ('Income', 'Expense'):
        counts = Counter(next(iter(labels)) for (d, _), labels in grouped.items()
                         if d == direction and len(labels) == 1)
        retained = {label: n for label, n in counts.items() if n >= 3}
        total = sum(retained.values())
        status[direction] = {
            'distinct_by_category': dict(sorted(counts.items())),
            'conflicting_descriptions': sum(d == direction and len(labels) > 1
                                            for (d, _), labels in grouped.items()),
            'retained_descriptions': total,
            'retained_categories': len(retained),
            'eligible': total >= 10 and len(retained) >= 2,
        }
    return status


def train(rows, owner=None):
    from sklearn.feature_extraction import DictVectorizer
    from sklearn.feature_extraction.text import TfidfTransformer
    from app.utils.ml_compat import make_logistic_regression

    grouped = distinct_rows(rows)
    model = {'version': VERSION, 'owner': owner, 'directions': {}, 'training': {}}
    for direction in ('Income', 'Expense'):
        unique = [(text, next(iter(labels))) for (d,text),labels in grouped.items()
                  if d == direction and len(labels) == 1]
        counts = Counter(label for _,label in unique)
        unique = [(text,label) for text,label in unique if counts[label] >= 3]
        if len(unique) < 10 or len({label for _,label in unique}) < 2:
            continue
        unique.sort()
        vec = DictVectorizer()
        tfidf = TfidfTransformer(sublinear_tf=True)
        x = tfidf.fit_transform(vec.fit_transform([features(t) for t,_ in unique]))
        clf = make_logistic_regression(C=5.0, max_iter=1000, class_weight='balanced')
        clf.fit(x, [label for _,label in unique])
        model['directions'][direction] = {
            'labels': list(clf.classes_), 'vocab': vec.vocabulary_, 'idf': tfidf.idf_.tolist(),
            'coef': clf.coef_.tolist(), 'intercept': clf.intercept_.tolist(),
        }
        model['training'][direction] = dict(Counter(label for _,label in unique))
    if not model['directions']:
        raise ValueError('Too little distinct labeled data: need at least 10 unique descriptions in a direction, at least two categories and at least 3 distinct descriptions per retained category.')
    return model


def write_model(model):
    path = model_path(model['owner'])
    data = json.dumps(model, ensure_ascii=True, allow_nan=False, separators=(',', ':'))
    if len(data.encode('utf-8')) > MAX_BYTES:
        raise ValueError('Trained model is too large; previous model was not replaced.')
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, delete=False) as f:
            tmp = f.name
            f.write(data)
        os.replace(tmp, path)
    finally:
        if tmp and os.path.exists(tmp):
            os.unlink(tmp)
    return path


def collect_personal_rows(db, user_id):
    """Use explicit labels from current transactions and retained correction history.

    Current records supersede historical snapshots (description/direction may have
    changed). Never treat machine-generated labels as ground truth. Deleted rows'
    latest corrections remain eligible, consistent with correction-log retention.
    """
    from app.models.transaction import Transaction
    from app.models.category_correction import CategoryCorrection

    live = set()
    rows = []
    for t in db.query(Transaction).filter(Transaction.user_id == user_id):
        live.add(t.id)
        if t.category_source == 'user' and t.category:
            rows.append({'description': t.description, 'direction': t.transaction_type,
                         'category': t.category})
    seen = set()
    corrections = (db.query(CategoryCorrection)
                   .filter(CategoryCorrection.user_id == user_id)
                   .order_by(CategoryCorrection.id.desc()))
    for c in corrections:
        if c.transaction_id is not None and c.transaction_id in live:
            continue
        ref = ('transaction', c.transaction_id) if c.transaction_id is not None else ('correction', c.id)
        if ref in seen:
            continue
        seen.add(ref)
        rows.append({'description': c.description, 'direction': c.direction, 'category': c.new_category})
    return rows


def personal_rows(user_id):
    from app.database.connection import SessionLocal
    from app.models.user import User
    import app.models  # noqa: F401
    with SessionLocal() as db:
        if db.get(User, user_id) is None:
            raise ValueError('User does not exist.')
        return collect_personal_rows(db, user_id)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--starter', action='store_true')
    source.add_argument('--user-id', type=int)
    parser.add_argument('--status', action='store_true', help='Show training eligibility without saving a model.')
    args = parser.parse_args(argv)
    try:
        if args.starter:
            with open(Path(__file__).with_name('category_starter.csv'), encoding='utf-8', newline='') as f:
                rows = list(csv.DictReader(f))
        else:
            if args.user_id <= 0:
                raise ValueError('User ID must be positive.')
            rows = personal_rows(args.user_id)
        status = training_status(rows)
        print('Training eligibility:', json.dumps(status, indent=2))
        if args.status:
            return 0
        model = train(rows, args.user_id)
        path = write_model(model)
    except (ImportError, ValueError, OSError) as exc:
        print(f'Training not completed: {exc}')
        if args.user_id is not None and isinstance(exc, ValueError) and str(exc).startswith('Too little'):
            print('Personal training is optional. Existing models are unchanged. '
                  'If needed, run python -m scripts.train_category_model --starter to enable the shared model.')
        return 1
    print('Saved:', path)
    print('Distinct training descriptions by direction/category:', json.dumps(model['training']))
    print('ML is review-only. Training counts are not accuracy evidence.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
