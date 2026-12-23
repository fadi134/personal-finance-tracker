"""Offline bounded financial NLP: explicit entities and safe intent routing."""
import re
from decimal import Decimal
from datetime import date, timedelta
from app.services.financial_assistant_service import answer_question, identify_intent, money
from app.services.analytics_service import get_advanced_analytics
from app.services.expense_prediction_service import shift_month
from app.services.digital_twin_service import simulate
from app.schemas.digital_twin import SimulationRequest
from app.schemas.budget import BUDGET_CATEGORIES, OVERALL

ALIASES = {c.casefold(): c for c in BUDGET_CATEGORIES if c != OVERALL}
ALIASES.update(food='Food & Dining', transport='Transportation', rent='Housing & Rent', medical='Healthcare')
EXAMPLES = ['How much did I spend last month?', 'How much did I spend on groceries last month?', 'What if I reduce food spending by 20% for 6 months?', 'What if I buy a laptop for ₹50000?', 'What if my income increases by 10%?']
NUM = r'\d+(?:\.\d{1,2})?'
AMOUNT = r'(?:₹|rs\.?\s*|inr\s*)?(\d+(?:,\d+)*(?:\.\d{1,2})?)(?:\s*(lakh|thousand))?'

def normalize(q):
    return ' '.join(q.casefold().strip().rstrip('?! .').split())

def amount(n, unit):
    return Decimal(n.replace(',', '')) * {'lakh': 100000, 'thousand': 1000, None: 1}[unit]

def parse_simulation(q):
    q = normalize(q)
    if not q.startswith('what if '):
        return None
    q = q[8:]
    horizon = re.search(r' for (?:the next )?(\d+) months?$', q)
    months = int(horizon[1]) if horizon else 1
    if horizon: q = q[:horizon.start()]
    m = re.fullmatch(r'i (reduce|cut|increase) (?:my )?(.+?) spending by ('+NUM+r')\s*%', q)
    if m and m[2] in ALIASES:
        return SimulationRequest(months=months, category_change_percent={ALIASES[m[2]]: Decimal(m[3]) * (-1 if m[1] != 'increase' else 1)})
    m = re.fullmatch(r'my income (increases|decreases) by ('+NUM+r')\s*%', q)
    if m:
        return SimulationRequest(months=months, income_change_percent=Decimal(m[2]) * (-1 if m[1]=='decreases' else 1))
    m = re.fullmatch(r'i buy [\w -]+ for '+AMOUNT+r'(?: next month)?', q)
    if m:
        return SimulationRequest(months=months, one_time_expense=amount(m[1],m[2]))
    m = re.fullmatch(r'i add '+AMOUNT+r' (?:in )?monthly expenses', q)
    if m:
        return SimulationRequest(months=months, extra_monthly_expense=amount(m[1],m[2]))
    return None

def chat(db, user_id, question, *, today=None):
    now = today or date.today()
    q = normalize(question)
    def reply(intent, status, answer, evidence=None):
        return dict(mode='local_nlp', routing='lightweight_nlp', intent=intent, status=status, answer=answer, evidence=evidence or {}, suggested_questions=EXAMPLES)
    if q.startswith('what if '):
        try:
            req = parse_simulation(q)
            if req is None:
                return reply('simulation','unsupported','Please specify one supported change, amount or percentage, and optional duration in months.')
            result = simulate(db,user_id,req,today=now)
        except ValueError as exc:
            return reply('simulation','invalid_request',str(exc))
        if result['status'] != 'ready':
            return reply('simulation','insufficient_data',result['reason'],result)
        return reply('simulation','answered',f'Over {req.months} month(s), projected cash-flow surplus is {money(result["total_scenario_surplus"])} versus {money(result["total_baseline_surplus"])} without the change. This is hypothetical, not guaranteed.',result)
    # Only explicit supported date phrases; never silently substitute another period.
    if q.endswith(' last month') and not q.startswith('compare '):
        base = q[:-11].strip()
        intent, category = identify_intent(base)
        if intent in {'spending','income','cash_flow','category','savings'}:
            end = now.replace(day=1)-timedelta(days=1)
            data = get_advanced_analytics(db,user_id,end.replace(day=1),end,'month',5)
            s = data['summary']
            if not s['total_transactions']:
                return reply(intent,'insufficient_data','No transactions recorded last month.')
            if intent=='category':
                value = next((r['amount'] for r in data['categories']['expenses'] if r['category']==category),0)
                return reply(intent,'answered',f'Recorded {category} spending last month: {money(value)}.',{'category':category,'amount':value,'period':data['period']})
            key = {'spending':'total_expense','income':'total_income','cash_flow':'net_cash_flow','savings':'net_cash_flow'}[intent]
            return reply(intent,'answered',f'Last month: {money(s[key])} recorded {key.replace("_"," ")}.', {key:s[key],'savings_rate':s['savings_rate'],'period':data['period']})
    aliases = {'how much money came in':'my income','where did my money go':'spending breakdown','show my spending':'total spending','how can i improve my savings':'how can i save money','am i overspending':'am i over budget'}
    result = answer_question(db,user_id,aliases.get(q,q),today=now)
    return dict(result,mode='local_nlp',routing='lightweight_nlp')

# Keep exact rules authoritative. ML only proposes a supported rephrasing;
# never silently execute an inferred intent or drop amounts, dates or categories.
_rule_chat = chat

def chat(db, user_id, question, *, today=None):
    result = _rule_chat(db, user_id, question, today=today)
    if result.get('status') != 'unsupported' or normalize(question).startswith('what if '):
        return result
    from app.services.financial_intent_classifier import predict
    prediction = predict(normalize(question))
    result['intent_prediction'] = prediction
    canonical = {
        'spending': 'How much did I spend this month?',
        'income': 'What is my income this month?',
        'cash_flow': 'What is my net cash flow?',
        'savings': 'What is my savings rate?',
        'categories': 'Show spending breakdown',
        'top_expenses': 'What are my top expenses?',
        'budgets': 'Am I over budget?',
        'comparison': 'Compare spending with last month',
        'subscriptions': 'List subscriptions',
        'forecast': 'Predict expenses next month',
        'recommendations': 'How can I save money?',
        'category': 'How much did I spend on groceries last month?',
        'simulation': 'What if I reduce food spending by 20% for 6 months?',
    }
    suggestion = canonical.get(prediction['intent'])
    if prediction['accepted'] and suggestion:
        result.update(status='clarification_required', answer='I may have recognized the topic, but cannot safely infer all details. Please confirm or rephrase your question using a supported format.', suggested_questions=[suggestion, *EXAMPLES])
    return result
