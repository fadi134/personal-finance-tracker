import pytest
from types import SimpleNamespace

from app.services import financial_intent_classifier as clf
from app.services.categorization_service import Categorizer, MerchantMatcher
from app.services.ml_category_model import _predict
from scripts.train_category_model import train, training_status
from scripts.evaluate_phase5 import (ROOT, BASELINE, merchant_audit, read_csv,
    check_category_overlap, check_intent_overlap, metrics, ABSTAIN)


def test_intent_challenge_is_disjoint_from_both_training_sets():
    test = read_csv(ROOT/'app/data/financial_intent_challenge.csv')
    assert len(test) == 112
    assert {r['intent'] for r in test} == clf.INTENTS
    for data in (clf.rows(), read_csv(BASELINE/'financial_intents.csv')):
        clf.validate_rows(data)
        check_intent_overlap(data, test)
    with pytest.raises(ValueError, match='Overlapping'):
        check_intent_overlap(clf.rows(), [{'text': clf.rows()[0]['text']}])


def test_category_challenge_is_disjoint_after_model_normalization():
    test = read_csv(ROOT/'scripts/category_challenge.csv')
    assert len(test) == 120
    for path in (ROOT/'scripts/category_starter.csv', BASELINE/'category_starter.csv'):
        check_category_overlap(read_csv(path), test)
    data = read_csv(ROOT/'scripts/category_starter.csv')
    with pytest.raises(ValueError, match='Overlapping'):
        check_category_overlap(data, [dict(data[0], description='UPI DR '+data[0]['description']+' 123')])
    status = training_status(data)
    assert all(v['eligible'] and v['conflicting_descriptions']==0 for v in status.values())


def test_bad_intent_dataset_fails_closed(monkeypatch):
    data = clf.rows()
    duplicate = dict(data[0], text='  '+data[0]['text'].upper()+'  ', split='test')
    with pytest.raises(ValueError, match='Duplicate'):
        clf.validate_rows(data+[duplicate])
    with pytest.raises(ValueError, match='incomplete'):
        clf.validate_rows([r for r in data if r['intent']!='unsupported'])
    def fail():
        raise ValueError('invalid dataset')
    monkeypatch.setattr(clf,'model',fail)
    assert clf.predict('what is my income') == {'intent':None,'confidence':None,'accepted':False}


def test_merchant_audit_reports_cross_category_collisions_without_mutation():
    rows = [dict(merchant_name='First shop',normalized_name='first shop',aliases='SAME WORD',category='Shopping'),
            dict(merchant_name='Second shop',normalized_name='second shop',aliases='SAME WORD',category='Groceries'),
            dict(merchant_name='Third shop',normalized_name='third shop',aliases='SAMEWORD',category='Healthcare')]
    report = merchant_audit(rows)
    assert set(report['exact_cross_category_conflicts']) == {'SAME WORD'}
    assert set(report['compact_cross_category_conflicts']) == {'SAMEWORD'}
    result = Categorizer(MerchantMatcher(SimpleNamespace(**r) for r in rows),{}).categorize('SAME WORD',None,'Expense')
    assert result.needs_review


def test_refined_starter_still_abstains_on_unknown_names_and_is_review_only():
    model = train(read_csv(ROOT/'scripts/category_starter.csv'))
    for name in ('RAHUL','AMAL','FATHIMA','NIKHIL','ZXQ UNKNOWN'):
        assert _predict(model,name,'Expense') is None
    def predictor(description,direction):
        hit = _predict(model,description,direction)
        return (*hit,'starter') if hit else None
    c = Categorizer(MerchantMatcher([]),{},predictor)
    result = c.categorize('GREEN LEAF PHARMACY',None,'Expense')
    assert result.category == 'Healthcare' and result.source == 'ml' and result.needs_review


def test_metrics_count_abstentions_in_full_denominator():
    result = metrics(['a','a','b'],['a',ABSTAIN,'a'],[True,False,True],['a','b'])
    assert result['accuracy'] == pytest.approx(1/3)
    assert result['coverage'] == pytest.approx(2/3)
    assert result['accepted_accuracy'] == .5
