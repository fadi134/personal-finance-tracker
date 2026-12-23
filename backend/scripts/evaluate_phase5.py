"""Reproducible offline synthetic-data comparison. Never reads the finance database."""
import csv
import json
import time
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

from app.constants.categories import CATEGORIES, category_allowed
from app.services import financial_intent_classifier as intents
from app.services.categorization_service import MerchantMatcher, Categorizer, normalize_text, UNINFORMATIVE_CATEGORIES
from app.services.ml_category_model import _predict, words
from scripts.train_category_model import train, distinct_rows

ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / 'scripts/evaluation_baselines'
ABSTAIN = '<abstain>'


def read_csv(path):
    with Path(path).open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def merchant_audit(rows):
    canonical = Counter(normalize_text(r['normalized_name']) for r in rows)
    names = Counter(r['merchant_name'] for r in rows)
    matcher = MerchantMatcher(SimpleNamespace(**r) for r in rows)
    def conflicts(index):
        return {k: sorted({(m.merchant_name, m.category) for m in v})
                for k, v in sorted(index.items()) if len({m.category for m in v}) > 1}
    return {'rows': len(rows), 'duplicate_canonical_keys': {k: v for k,v in canonical.items() if v > 1},
            'duplicate_merchant_names': {k: v for k,v in names.items() if v > 1},
            'unknown_category_count': sum(r['category'] not in CATEGORIES for r in rows),
            'empty_name_count': sum(not r['merchant_name'].strip() or not normalize_text(r['normalized_name']) for r in rows),
            'uninformative_rows': sum(r['category'] in UNINFORMATIVE_CATEGORIES for r in rows),
            'exact_cross_category_conflicts': conflicts(matcher.index),
            'compact_cross_category_conflicts': conflicts(matcher.by_compact)}


def metrics(actual, predicted, accepted, labels):
    from sklearn.metrics import accuracy_score, classification_report, confusion_matrix
    chosen = [(a,p) for a,p,k in zip(actual,predicted,accepted) if k]
    report = classification_report(actual,predicted,labels=labels,output_dict=True,zero_division=0)
    matrix_labels = sorted(set(labels) | set(predicted))
    return {'count': len(actual), 'accuracy': accuracy_score(actual,predicted),
            'macro_precision': report['macro avg']['precision'], 'macro_recall': report['macro avg']['recall'],
            'macro_f1': report['macro avg']['f1-score'], 'accepted_count': len(chosen),
            'coverage': len(chosen)/len(actual),
            'accepted_accuracy': sum(a==p for a,p in chosen)/len(chosen) if chosen else None,
            'per_label': {k: report[k] for k in labels}, 'confusion_labels': matrix_labels,
            'confusion_matrix': confusion_matrix(actual,predicted,labels=matrix_labels).tolist()}


def check_intent_overlap(dataset, test):
    train_keys = {intents.text_key(r['text']) for r in dataset if r['split']=='train'}
    test_keys = [intents.text_key(r['text']) for r in test]
    if train_keys.intersection(test_keys) or len(test_keys) != len(set(test_keys)):
        raise ValueError('Overlapping or duplicate intent challenge questions')


def check_category_overlap(dataset, test):
    train_keys = distinct_rows(dataset)
    keys = [(r['direction'], ' '.join(words(r['description']))) for r in test]
    if any(k in train_keys for k in keys) or len(keys)!=len(set(keys)):
        raise ValueError('Overlapping or duplicate category challenge descriptions')
    if any(not category_allowed(r['category'],r['direction']) for r in test):
        raise ValueError('Invalid category challenge label')


def intent_evaluation(dataset, test):
    check_intent_overlap(dataset,test)
    start = time.perf_counter(); m = intents.fit(dataset); fit_ms = (time.perf_counter()-start)*1000
    start = time.perf_counter(); p = [intents.score_prediction(m,r['text']) for r in test]; infer_ms = (time.perf_counter()-start)*1000/len(test)
    result = metrics([r['intent'] for r in test], [v['intent'] for v in p], [v['accepted'] for v in p], sorted(intents.INTENTS))
    result.update(train_count=sum(r['split']=='train' for r in dataset), fit_ms=fit_ms, mean_inference_ms=infer_ms)
    return result


def category_evaluation(dataset, test, merchants):
    check_category_overlap(dataset,test)
    start = time.perf_counter(); m = train(dataset); fit_ms = (time.perf_counter()-start)*1000
    def predictor(desc,direction):
        hit = _predict(m,desc,direction)
        return (*hit,'starter') if hit else None
    start = time.perf_counter(); predictions = [predictor(r['description'],r['direction']) for r in test]; infer_ms = (time.perf_counter()-start)*1000/len(test)
    labels = sorted({r['category'] for r in test}); actual = [r['category'] for r in test]
    result = metrics(actual, [p[0] if p else ABSTAIN for p in predictions], [p is not None for p in predictions], labels)
    result.update(train_count=len(dataset), fit_ms=fit_ms, mean_inference_ms=infer_ms, serialized_model_bytes=len(json.dumps(m,separators=(',',':')).encode()))
    hybrid = Categorizer(MerchantMatcher(SimpleNamespace(**r) for r in merchants), {}, predictor)
    predicted = [hybrid.categorize(r['description'],None,r['direction']) for r in test]
    result['hybrid_no_personal_memory'] = metrics(actual,[p.category for p in predicted],[not p.needs_review for p in predicted],labels)
    result['hybrid_no_personal_memory']['source_counts'] = dict(Counter(p.source for p in predicted))
    result['unknown_name_abstentions'] = {s: predictor(s,'Expense') is None for s in ('RAHUL','AMAL','FATHIMA','NIKHIL','ZXQ UNKNOWN')}
    return result


def evaluate():
    import sklearn
    merchants = read_csv(ROOT/'app/data/merchant_dictionary.csv')
    intent_test = read_csv(ROOT/'app/data/financial_intent_challenge.csv')
    category_test = read_csv(ROOT/'scripts/category_challenge.csv')
    result = {'method':'Author-created synthetic challenge sets, exact normalized overlap checked; not independent real-world evidence.',
              'sklearn_version':sklearn.__version__, 'merchant_audit':merchant_audit(merchants)}
    for name, directory in [('before',BASELINE),('after',ROOT)]:
        intent_path = directory/'financial_intents.csv' if name=='before' else directory/'app/data/financial_intents.csv'
        cat_path = directory/'category_starter.csv' if name=='before' else directory/'scripts/category_starter.csv'
        result[name] = {'intent':intent_evaluation(read_csv(intent_path),intent_test),
                        'category':category_evaluation(read_csv(cat_path),category_test,merchants)}
    return result


if __name__=='__main__':
    print(json.dumps(evaluate(),indent=2,allow_nan=False))
