"""Small local classifier. Predictions are advisory, never executable commands."""
import csv
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / 'data' / 'financial_intents.csv'
INTENTS = frozenset(('spending', 'income', 'cash_flow', 'savings', 'categories',
                     'top_expenses', 'budgets', 'comparison', 'subscriptions',
                     'forecast', 'recommendations', 'category', 'simulation', 'unsupported'))
MIN_CONFIDENCE = .55
MIN_MARGIN = .20


def text_key(text):
    return ' '.join(text.casefold().split())


def rows():
    with DATA.open(encoding='utf-8', newline='') as f:
        return list(csv.DictReader(f))


def validate_rows(dataset):
    """Reject invalid labels and duplicate normalized questions, even across splits."""
    seen = set()
    train_labels = set()
    for row in dataset:
        text, intent, split = row.get('text'), row.get('intent'), row.get('split')
        if not isinstance(text, str) or not text_key(text) or intent not in INTENTS or split not in ('train', 'test'):
            raise ValueError('Invalid financial intent dataset row')
        key = text_key(text)
        if key in seen:
            raise ValueError('Duplicate question in financial intent dataset')
        seen.add(key)
        if split == 'train':
            train_labels.add(intent)
    if train_labels != INTENTS:
        raise ValueError('Financial intent training labels are incomplete')


def fit(dataset=None):
    from sklearn.pipeline import FeatureUnion, Pipeline
    from sklearn.feature_extraction.text import TfidfVectorizer
    from app.utils.ml_compat import make_logistic_regression
    dataset = rows() if dataset is None else list(dataset)
    validate_rows(dataset)
    train = [r for r in dataset if r['split'] == 'train']
    model = Pipeline([('features', FeatureUnion([
        ('word', TfidfVectorizer(ngram_range=(1,2), sublinear_tf=True)),
        ('char', TfidfVectorizer(analyzer='char_wb', ngram_range=(3,5), sublinear_tf=True))])),
        ('classifier', make_logistic_regression(C=12, max_iter=1000, random_state=42))])
    return model.fit([r['text'] for r in train], [r['intent'] for r in train])


@lru_cache(maxsize=1)
def model():
    return fit()


def score_prediction(m, question):
    scores = m.predict_proba([question])[0]
    order = scores.argsort()[::-1]
    best, second = order[:2]
    confidence = float(scores[best])
    return {'intent': str(m.classes_[best]), 'confidence': confidence,
            'accepted': bool(confidence >= MIN_CONFIDENCE and confidence - scores[second] >= MIN_MARGIN)}


def predict(question):
    try:
        return score_prediction(model(), question)
    except (ImportError, OSError, ValueError, UnicodeError, csv.Error):
        return {'intent': None, 'confidence': None, 'accepted': False}
