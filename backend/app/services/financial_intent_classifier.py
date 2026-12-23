"""Small local classifier. Predictions are advisory, never executable commands."""
import csv
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / 'data' / 'financial_intents.csv'

def rows():
    with DATA.open(encoding='utf-8', newline='') as f:
        return list(csv.DictReader(f))

def fit():
    from sklearn.pipeline import FeatureUnion, Pipeline
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    train = [r for r in rows() if r['split'] == 'train']
    model = Pipeline([('features', FeatureUnion([
        ('word', TfidfVectorizer(ngram_range=(1,2), sublinear_tf=True)),
        ('char', TfidfVectorizer(analyzer='char_wb', ngram_range=(3,5), sublinear_tf=True))])),
        ('classifier', LogisticRegression(C=12, max_iter=1000, random_state=42))])
    return model.fit([r['text'] for r in train], [r['intent'] for r in train])

@lru_cache(maxsize=1)
def model():
    return fit()

def predict(question):
    try:
        m = model()
    except (ImportError, OSError):
        return {'intent': None, 'confidence': None, 'accepted': False}
    scores = m.predict_proba([question])[0]
    order = scores.argsort()[::-1]
    best, second = order[:2]
    confidence = float(scores[best])
    return {'intent': str(m.classes_[best]), 'confidence': confidence,
            'accepted': bool(confidence >= .55 and confidence - scores[second] >= .20)}
