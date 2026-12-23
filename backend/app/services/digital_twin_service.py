"""On-demand cash-flow twin. Uses recorded data, never writes to the ledger."""
from datetime import date, timedelta
from decimal import Decimal
from app.services.analytics_service import get_advanced_analytics
from app.services.dashboard_logic import ZERO, to_cents
from app.services.expense_prediction_service import get_expense_prediction, shift_month
from app.schemas.digital_twin import SimulationRequest

WARNINGS = [
    'This twin models recorded cash flow, not verified bank balances or net worth.',
    'Only categorized transfers are excluded; existing dashboard accounting applies.',
    'Historical coverage is inferred, not verified. Future income and spending are not guaranteed.',
]


def _average(values):
    return to_cents(sum(values, ZERO) / len(values)) if values else None


def profile(db, user_id, *, today=None):
    now = today or date.today()
    month = now.replace(day=1)
    current = get_advanced_analytics(db, user_id, month, now, 'month', 5)
    forecast = get_expense_prediction(db, user_id, 1, today=now)
    history = forecast['history']
    # Only use the same consecutive months retained by the expense model.
    monthly = []
    if history:
        first = date.fromisoformat(history[0]['month'] + '-01')
        historical = get_advanced_analytics(db, user_id, first, month-timedelta(days=1), 'month', 5)
        monthly = historical['timeline']
    incomes = [to_cents(r['total_income']) for r in monthly]
    expenses = [to_cents(r['total_expense']) for r in monthly]
    income = _average(incomes) if len(incomes) >= 3 and any(v > 0 for v in incomes) else None
    next_forecast = forecast['forecasts'][0] if forecast['status'] == 'ready' else None
    expense = next_forecast['predicted_net_expense'] if next_forecast else None
    baseline = {'monthly_income': float(income) if income is not None else None,
                'monthly_expense': expense, 'income_method': 'mean_of_consecutive_historical_months',
                'expense_method': forecast['model'],
                'categories': next_forecast['categories'] if next_forecast else []}
    baseline['monthly_surplus'] = (float(to_cents(income-to_cents(expense)))
                                   if income is not None and expense is not None else None)
    avg_expense = _average(expenses)
    avg_income = _average(incomes)
    return {'as_of': now.isoformat(), 'currency': 'INR', 'scope': 'recorded_cash_flow',
            'status': 'ready' if baseline['monthly_surplus'] is not None else 'insufficient_history',
            'current_month': current['summary'], 'baseline': baseline,
            'behaviour': {'history_months': len(monthly), 'monthly_history': monthly,
                          'average_monthly_income': float(avg_income) if avg_income is not None else None,
                          'average_monthly_expense': float(avg_expense) if avg_expense is not None else None,
                          'negative_cash_flow_months': sum(r['net_cash_flow'] < 0 for r in monthly),
                          'recurring_payment_candidates': current['recurring_expenses'],
                          'possible_subscriptions': current['possible_subscriptions']},
            'expense_forecast': forecast, 'actual_savings': None, 'warnings': list(WARNINGS)}


def simulate(db, user_id, request: SimulationRequest, *, today=None):
    now = today or date.today()
    data = profile(db, user_id, today=now)
    baseline = data['baseline']
    assumptions = request.model_dump(mode='json')
    response = {'status': 'insufficient_data', 'currency': 'INR', 'as_of': now.isoformat(),
                'assumptions': assumptions, 'baseline': baseline, 'months': [],
                'warnings': list(WARNINGS) + ['Projection starts next full month; current partial month is excluded.',
                    'No interest, inflation or other changes are assumed unless explicitly modeled.']}
    income = request.monthly_income_override if request.monthly_income_override is not None else baseline['monthly_income']
    expense = request.monthly_expense_override if request.monthly_expense_override is not None else baseline['monthly_expense']
    if income is None or expense is None:
        response['reason'] = 'Import sufficient history or supply explicit monthly income and expense assumptions.'
        return response
    income, expense = to_cents(income), to_cents(expense)
    if request.one_time_expense and request.one_time_month > request.months:
        raise ValueError('One-time expense must fall within the simulation horizon.')
    if request.category_change_percent and request.monthly_expense_override is not None:
        raise ValueError('Category adjustments require historical category forecasts, not a total expense override.')
    cats = {item['category']: to_cents(item['amount']) for item in baseline['categories']}
    delta = ZERO
    for name, percent in request.category_change_percent.items():
        if cats.get(name, ZERO) <= 0:
            raise ValueError(f'No positive historical spending forecast for {name}.')
        delta += to_cents(cats[name] * percent / 100)
    scenario_income = to_cents(income * (1 + request.income_change_percent / 100))
    scenario_expense = expense + delta + request.extra_monthly_expense
    normal_total = scenario_total = ZERO
    starting = request.starting_savings
    goal_month = None
    first_shortfall = None
    for i in range(1, request.months+1):
        month = shift_month(now.replace(day=1), i).isoformat()[:7]
        outgoing = scenario_expense + (request.one_time_expense if i == request.one_time_month else ZERO)
        normal = income-expense
        surplus = scenario_income-outgoing
        normal_total += normal
        scenario_total += surplus
        ending = starting+scenario_total if starting is not None else None
        if ending is not None and ending < ZERO and first_shortfall is None:
            first_shortfall = month
        if ending is not None and request.savings_goal is not None and starting < request.savings_goal and ending >= request.savings_goal and goal_month is None:
            goal_month = month
        response['months'].append({'month': month, 'baseline_income': float(income), 'baseline_expense': float(expense),
            'baseline_surplus': float(normal), 'scenario_income': float(scenario_income),
            'scenario_expense': float(outgoing), 'scenario_surplus': float(surplus),
            'baseline_cumulative_surplus': float(normal_total), 'scenario_cumulative_surplus': float(scenario_total),
            'baseline_ending_savings': float(starting+normal_total) if starting is not None else None,
            'scenario_ending_savings': float(ending) if ending is not None else None})
    response.update(status='ready', simulation_baseline={'income': float(income), 'expense': float(expense)},
        total_baseline_surplus=float(normal_total), total_scenario_surplus=float(scenario_total),
        surplus_difference=float(scenario_total-normal_total), first_projected_shortfall_month=first_shortfall,
        goal_reached_month=goal_month, goal_status=('not_requested' if request.savings_goal is None else
            'starting_savings_required' if starting is None else 'reached_at_start' if starting >= request.savings_goal else
            'reached' if goal_month else 'not_reached_within_horizon'))
    return response
