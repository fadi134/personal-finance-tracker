from app.services import financial_intent_classifier as clf
from app.services import financial_nlp_service as nlp

def test_dataset():
    rows=clf.rows(); train={r['text'].casefold() for r in rows if r['split']=='train'}; test={r['text'].casefold() for r in rows if r['split']=='test'}
    assert not train & test
    assert len(train)==420 and len(test)==28

def test_prediction():
    p=clf.predict('show budget usage')
    assert p['intent']=='budgets' and 0<=p['confidence']<=1

def test_rule_priority(monkeypatch):
    monkeypatch.setattr(nlp,'_rule_chat',lambda *a,**k:{'status':'answered'})
    monkeypatch.setattr(clf,'predict',lambda q: (_ for _ in ()).throw(AssertionError('must not call ML')))
    assert nlp.chat(None,1,'my income')['status']=='answered'

def test_ml_clarification(monkeypatch):
    monkeypatch.setattr(nlp,'_rule_chat',lambda *a,**k:{'status':'unsupported'})
    monkeypatch.setattr(clf,'predict',lambda q:{'intent':'income','confidence':.9,'accepted':True})
    r=nlp.chat(None,1,'earnings in 2020')
    assert r['status']=='clarification_required' and 'intent_prediction' in r

def test_low_confidence(monkeypatch):
    monkeypatch.setattr(nlp,'_rule_chat',lambda *a,**k:{'status':'unsupported'})
    monkeypatch.setattr(clf,'predict',lambda q:{'intent':'income','confidence':.2,'accepted':False})
    assert nlp.chat(None,1,'random')['status']=='unsupported'

def test_simulation_not_reinterpreted(monkeypatch):
    monkeypatch.setattr(clf,'predict',lambda q: (_ for _ in ()).throw(AssertionError('must not call ML')))
    assert nlp.chat(None,1,'what if I change everything')['status']=='unsupported'

def test_missing_ml_fallback(monkeypatch):
    def missing(): raise ImportError('sklearn')
    monkeypatch.setattr(clf,'model',missing)
    assert not clf.predict('income')['accepted']
