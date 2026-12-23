from decimal import Decimal
import pytest
from app.services import financial_nlp_service as nlp

@pytest.mark.parametrize('question,field,value',[
 ('What if I reduce food spending by 20% for 6 months?', 'category_change_percent', {'Food & Dining':Decimal('-20')}),
 ('What if my income increases by 10%?', 'income_change_percent', Decimal('10')),
 ('What if I buy a laptop for ₹50,000?', 'one_time_expense', Decimal('50000')),
 ('What if I add 2 thousand monthly expenses?', 'extra_monthly_expense', Decimal('2000')),
])
def test_entities(question,field,value):
    assert getattr(nlp.parse_simulation(question),field)==value

def test_horizon():
    assert nlp.parse_simulation('What if I reduce food spending by 20% for 6 months?').months==6

def test_invalid_horizon():
    assert nlp.chat(None,1,'What if my income increases by 10% for 13 months?')['status']=='invalid_request'

def test_ambiguous():
    assert nlp.chat(None,1,'What if I change everything?')['status']=='unsupported'

def test_simulation_dispatch(monkeypatch):
    def fake(db,uid,req,*,today):
        assert uid==42 and req.one_time_expense==50000
        return {'status':'ready','total_scenario_surplus':-1000,'total_baseline_surplus':49000}
    monkeypatch.setattr(nlp,'simulate',fake)
    assert nlp.chat(None,42,'What if I buy a laptop for ₹50000?')['status']=='answered'

def test_alias_dispatch(monkeypatch):
    def fake(db,uid,q,*,today):
        assert uid==42 and q=='my income'
        return {'status':'answered'}
    monkeypatch.setattr(nlp,'answer_question',fake)
    assert nlp.chat(None,42,'How much money came in?')['mode']=='local_nlp'
