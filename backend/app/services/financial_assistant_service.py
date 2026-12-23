"""Read-only financial insights and a deliberately bounded natural-language assistant.

No LLM, external API, account-balance inference or transaction modifications.
All numerical answers are derived from the authenticated user's recorded ledger.
"""
import calendar
import re
from datetime import date

from app.models.budget import Budget
from app.schemas.budget import OVERALL, BUDGET_CATEGORIES
from app.services.analytics_service import get_advanced_analytics
from app.services.budget_service import progress
from app.services.dashboard_logic import ZERO, to_cents
from app.services.expense_prediction_service import get_expense_prediction, shift_month

EXAMPLES = [
    'How much did I spend this month?', 'What is my income this month?',
    'How much did I spend on groceries?', 'What are my top expenses?',
    'Where is my money going?', 'Am I over budget?', 'What is my savings rate?',
    'Compare my spending with last month', 'What subscriptions do I have?',
    'How much might I spend next month?', 'How can I reduce spending?',
]
WARNINGS = [
    'Based on recorded transactions, not a verified complete statement or bank balance.',
    'Only categorized transfers are excluded; shared reimbursements reduce net spending. Other categories follow the existing dashboard accounting.',
    'Recommendations are informational spending observations, not investment, loan or tax advice.',
]


def money(value):
    return f'₹{to_cents(value):,.2f}'


def _card(code, severity, title, message, evidence):
    return dict(code=code, severity=severity, title=title, message=message, evidence=evidence)


def get_financial_insights(db, user_id, *, today=None):
    as_of = today or date.today()
    month = as_of.replace(day=1)
    last = shift_month(month, -1)
    # Compare the same number of calendar days, even across short months.
    elapsed = min(as_of.day, calendar.monthrange(last.year, last.month)[1])
    matched_end = month.replace(day=elapsed)
    last_end = last.replace(day=elapsed)
    analytics = get_advanced_analytics(db, user_id, month, as_of, 'day', 5)
    matched = analytics if matched_end == as_of else get_advanced_analytics(db, user_id, month, matched_end, 'day', 5)
    previous = get_advanced_analytics(db, user_id, last, last_end, 'day', 5)
    summary = analytics['summary']
    categories = analytics['categories']['expenses']
    totals = {r['category']: to_cents(r['amount']) for r in categories}
    budget_rows = db.query(Budget).filter(Budget.user_id == user_id, Budget.month == month).all()
    budgets = [progress(row, totals, to_cents(summary['total_expense']))
               for row in sorted(budget_rows, key=lambda r: (r.category != OVERALL, r.category))]
    prediction = get_expense_prediction(db, user_id, 1, today=as_of)
    comparison = {
        'status': 'insufficient_data', 'current_period': matched['period'],
        'previous_period': previous['period'], 'current_expense': matched['summary']['total_expense'],
        'previous_expense': previous['summary']['total_expense'], 'change': None, 'change_percent': None,
    }
    if matched['summary']['total_transactions'] and previous['summary']['total_transactions']:
        now = to_cents(comparison['current_expense'])
        before = to_cents(comparison['previous_expense'])
        change = now - before
        comparison.update(status='available', change=float(change),
                          change_percent=float(to_cents(change * 100 / before)) if before > ZERO else None)
    cards = []
    has_data = bool(summary['total_transactions'])
    if not has_data:
        cards.append(_card('no_current_data', 'info', 'No current-month transactions',
                           'Import or record transactions before evaluating this month’s spending.', analytics['period']))
    else:
        if summary['net_cash_flow'] < 0:
            cards.append(_card('negative_cash_flow', 'warning', 'Recorded outflows exceed inflows',
                               f'Net cash flow is {money(summary["net_cash_flow"])} so far this month. Check for missing income or large one-off payments.',
                               {'net_cash_flow': summary['net_cash_flow']}))
        positive = [r for r in categories if r['amount'] > 0]
        if positive:
            top = positive[0]
            cards.append(_card('top_category', 'info', 'Largest recorded spending category',
                               f'{top["category"]}: {money(top["amount"])}. Review individual transactions if you want to understand this spending.', top))
        if comparison['status'] == 'available' and comparison['change'] > 0:
            cards.append(_card('spending_increase', 'info', 'Spending increased over matched days',
                               f'Recorded net spending rose by {money(comparison["change"])} compared with the same number of days last month.', comparison))
    for item in budgets:
        if has_data and item['status'] != 'within_budget':
            cards.append(_card('budget_' + item['status'], 'warning', f'{item["category"]} budget',
                               f'{money(item["spent"])} of {money(item["amount"])} used as of {as_of.isoformat()}.', item))
    if has_data:
        discretionary = [r for r in categories if r['category'] in {'Entertainment', 'Shopping', 'Food & Dining'} and r['amount'] > 0]
        if discretionary:
            candidate = discretionary[0]
            cards.append(_card('review_optional_spending', 'info', 'Review potentially flexible spending',
                               f'{candidate["category"]} accounts for {money(candidate["amount"])} in recorded net spending. Review which purchases are optional before choosing any reductions.', candidate))
    if not budgets and has_data:
        cards.append(_card('no_budgets', 'info', 'No budget set for this month',
                           'Consider setting a monthly limit based on your recorded spending and priorities.', {}))
    if analytics['possible_subscriptions']:
        cards.append(_card('possible_subscriptions', 'info', 'Possible recurring subscriptions',
                           'Review these repeated payments and keep only services you still want. Recurrence is inferred, not confirmed.',
                           {'items': analytics['possible_subscriptions']}))
    if prediction['status'] == 'ready':
        forecast = prediction['forecasts'][0]
        cards.append(_card('expense_forecast', 'info', 'Next full month spending estimate',
                           f'{forecast["month"]}: {money(forecast["predicted_net_expense"])} estimated net spending. This is not a guaranteed result.',
                           {'forecast': forecast, 'model': prediction['model'], 'history_months': prediction['history_months']}))
    return {
        'as_of': as_of.isoformat(), 'currency': 'INR', 'mode': 'local_rule_based',
        'status': 'ready' if has_data else 'no_current_data', 'period': analytics['period'],
        'summary': summary, 'categories': categories, 'top_expenses': analytics['top_expenses'],
        'budgets': budgets, 'comparison': comparison, 'recurring_expenses': analytics['recurring_expenses'],
        'possible_subscriptions': analytics['possible_subscriptions'], 'prediction': prediction,
        'insights': cards, 'warnings': list(WARNINGS),
    }


def identify_intent(question):
    """Only accept supported question shapes; no broad keyword fallback."""
    text = ' '.join(question.casefold().strip().rstrip('?! .').split())
    if text.startswith('please '):
        text = text[7:]
    category = re.fullmatch(r'(?:how much (?:did i spend|have i spent|do i spend) on|spending on|expenses for) (.+?)(?: this month)?', text)
    if category:
        names = {c.casefold(): c for c in BUDGET_CATEGORIES if c != OVERALL}
        names.update({'food': 'Food & Dining', 'transport': 'Transportation', 'rent': 'Housing & Rent',
                      'medical': 'Healthcare', 'bills': 'Utilities'})
        if category[1] in names:
            return 'category', names[category[1]]
    patterns = {
        'spending': r'(?:how much (?:did i spend|have i spent)|(?:what (?:is|are) )?my (?:spending|expenses)|(?:total )?(?:spending|expenses))(?: this month)?',
        'income': r'(?:how much (?:did i earn|have i earned)|(?:what is )?my (?:income|earnings)|(?:total )?income)(?: this month)?',
        'cash_flow': r'(?:(?:what is )?my (?:net )?cash flow|(?:net )?cash flow)(?: this month)?',
        'savings': r'(?:(?:what is )?my savings rate|savings rate|how much (?:did i save|have i saved))(?: this month)?',
        'top_expenses': r'(?:(?:what are )?my (?:top|largest|biggest) expenses|(?:top|largest|biggest) expenses)(?: this month)?',
        'categories': r'(?:where is my money going|where (?:did i|do i) spend the most|(?:show )?(?:my )?(?:spending categories|category breakdown|spending breakdown))(?: this month)?',
        'budgets': r'(?:am i over budget|am i within budget|(?:show |check |what are )?(?:my )?budgets?|budget (?:status|progress))(?: this month)?',
        'comparison': r'(?:compare (?:my )?spending with last month|compare (?:my )?spending to last month|(?:am i|have i been) spending more than last month)',
        'subscriptions': r'(?:what subscriptions do i have|(?:show |list )?(?:my )?(?:subscriptions|recurring expenses|recurring payments))',
        'forecast': r'(?:how much (?:might|will) i spend next month|predict (?:my )?(?:expenses|spending)(?: next month)?|(?:next month )?(?:expense|spending) (?:forecast|prediction))',
        'recommendations': r'(?:how can i (?:reduce spending|save money|spend less)|(?:show )?(?:my )?(?:financial insights|recommendations|spending tips))',
    }
    for name, pattern in patterns.items():
        if re.fullmatch(pattern, text):
            return name, None
    return 'unsupported', None


def answer_question(db, user_id, question, *, today=None):
    intent, category = identify_intent(question)
    response = dict(mode='local_rule_based', intent=intent, status='unsupported', answer='', evidence={},
                    warnings=list(WARNINGS), suggested_questions=EXAMPLES)
    if intent == 'unsupported':
        response['answer'] = 'I can answer supported questions about your recorded spending, income, cash flow, budgets, subscriptions and next-month forecast. Try one of the suggested questions. I cannot infer account balances or give investment, loan or tax advice.'
        return response
    data = get_financial_insights(db, user_id, today=today)
    response.update(status='answered', as_of=data['as_of'], period=data['period'])
    summary = data['summary']
    if intent in {'spending', 'income', 'cash_flow', 'savings', 'category', 'categories', 'top_expenses', 'comparison'} and data['status'] == 'no_current_data':
        response.update(status='insufficient_data', answer='No transactions are recorded this month. Import or add transactions to answer this question.', evidence={'transaction_count': 0})
        return response
    if intent in {'spending', 'income', 'cash_flow'}:
        key, label = {'spending': ('total_expense', 'Recorded net spending'), 'income': ('total_income', 'Recorded net income'), 'cash_flow': ('net_cash_flow', 'Recorded net cash flow')}[intent]
        response.update(answer=f'{label} this month through {data["as_of"]} is {money(summary[key])}.', evidence={key: summary[key]})
    elif intent == 'savings':
        rate = summary['savings_rate']
        answer = f'Recorded net cash flow is {money(summary["net_cash_flow"])}. '
        answer += 'Savings rate is unavailable because recorded net income is not positive.' if rate is None else f'Savings rate is {rate:.2f}% of recorded net income.'
        response.update(answer=answer, evidence={'net_cash_flow': summary['net_cash_flow'], 'total_income': summary['total_income'], 'savings_rate': rate})
    elif intent == 'category':
        amount = next((r['amount'] for r in data['categories'] if r['category'] == category), 0)
        response.update(answer=f'Recorded net spending on {category} this month is {money(amount)}.', evidence={'category': category, 'amount': amount})
    elif intent in {'categories', 'top_expenses'}:
        items = ([r for r in data['categories'] if r['amount'] > 0] if intent == 'categories' else data['top_expenses'])
        label = 'Largest positive net spending category' if intent == 'categories' else 'Largest recorded expense'
        answer = f'{label}: {items[0]["category"]} — {money(items[0]["amount"])}.' if items else 'No positive spending items are recorded for this period.'
        response.update(answer=answer, evidence={'items': items})
    elif intent == 'budgets':
        items = data['budgets']
        flagged = [r for r in items if r['status'] != 'within_budget']
        exceeded = [r for r in items if r['status'] == 'over_budget']
        answer = (f'{len(items)} budget(s) set this month; {len(exceeded)} over budget and {len(flagged)} at or above their warning threshold.'
                  if items else 'No budgets have been set for this month.')
        if exceeded:
            answer += ' Over limit: ' + '; '.join(f'{r["category"]} by {money(r["overspent"])}' for r in exceeded) + '.'
        if data['status'] == 'no_current_data':
            answer += ' No current-month transactions are recorded, so progress may be incomplete.'
        response.update(answer=answer, evidence={'budgets': items, 'alerts': flagged})
    elif intent == 'comparison':
        item = data['comparison']
        if item['status'] != 'available':
            response.update(status='insufficient_data', answer='Recorded transactions are needed in both matched periods to compare spending.', evidence=item)
        else:
            change = to_cents(item['change'])
            answer = f'Net spending is {money(abs(change))} {"higher" if change > 0 else "lower"} than the same number of days last month.' if change else 'Recorded net spending is unchanged over the matched periods.'
            response.update(answer=answer, evidence=item)
    elif intent == 'subscriptions':
        items = data['recurring_expenses']
        response.update(answer=f'Found {len(data["possible_subscriptions"])} possible subscriptions and {len(items)} recurring payment candidates in total. These are not confirmed contracts.', evidence={'possible_subscriptions': data['possible_subscriptions'], 'recurring_expenses': items})
    elif intent == 'forecast':
        item = data['prediction']
        if item['status'] != 'ready':
            response.update(status='insufficient_data', answer=item['reason'], evidence=item)
        else:
            forecast = item['forecasts'][0]
            response.update(answer=f'Estimated net spending for {forecast["month"]}: {money(forecast["predicted_net_expense"])}. This is a historical estimate, not a guarantee.', evidence=item)
    else:
        response.update(answer='Review these observations from your recorded transactions; decide which changes fit your needs.', evidence={'insights': data['insights']})
    return response
