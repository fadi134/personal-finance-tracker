"""Read-only monthly net-spending forecasts from the user's recorded ledger.

A deliberately small time-series model: recent level estimates, chronological
validation, and no fabricated coverage for missing statement months.
"""
from collections import defaultdict
from datetime import date
from decimal import Decimal, ROUND_FLOOR

from sqlalchemy.orm import Session

from app.constants.categories import SHARED_EXPENSES
from app.models.transaction import Transaction
from app.services.dashboard_logic import ZERO, UNCATEGORIZED, to_cents

MIN_MONTHS = 3
MAX_MONTHS = 12
MODEL_SELECTION_MONTHS = 8
WEIGHTS = {
    'weighted_average_3': (1, 2, 3),
    'moving_average_3': (1, 1, 1),
    'last_month': (1,),
}


def shift_month(month: date, offset: int) -> date:
    year, index = divmod(month.year * 12 + month.month - 1 + offset, 12)
    return date(year, index + 1, 1)


def _key(month):
    return month.isoformat()[:7]


def _aggregate(rows):
    categories = defaultdict(lambda: ZERO)
    gross = back = ZERO
    spending_count = 0
    for row in rows:
        category = row.category or UNCATEGORIZED
        if category == 'Transfers':
            continue
        amount = to_cents(row.amount)
        if row.transaction_type == 'Expense':
            categories[category] += amount
            gross += amount
            spending_count += 1
        elif row.transaction_type == 'Income' and category == SHARED_EXPENSES:
            categories[category] -= amount
            back += amount
            spending_count += 1
    return {'categories': dict(categories), 'net': gross - back, 'gross': gross,
            'back': back, 'count': len(rows), 'spending_count': spending_count}


def _weighted(values, method):
    weights = WEIGHTS[method]
    return sum((v * w for v, w in zip(values[-len(weights):], weights)), ZERO) / sum(weights)


def _errors(values, method, first, stop):
    # Every prediction only sees months earlier than the target month.
    return [abs(to_cents(_weighted(values[:i], method)) - values[i])
            for i in range(first, stop)]


def _mae(errors):
    return float(to_cents(sum(errors, ZERO) / len(errors)))


def _choose_model(values):
    if len(values) < MODEL_SELECTION_MONTHS:
        return 'weighted_average_3', {
            'status': 'insufficient_for_model_comparison',
            'minimum_months': MODEL_SELECTION_MONTHS,
            'selection_mae': {}, 'holdout_months': 0, 'holdout_mae': None,
            'baseline_holdout_mae': None,
        }
    # Select on earlier rolling one-step forecasts; reserve the final two
    # target months for a separate evaluation of the chosen method.
    split = len(values) - 2
    scores = {method: _errors(values, method, 3, split) for method in WEIGHTS}
    method = min(scores, key=lambda name: sum(scores[name], ZERO))
    return method, {
        'status': 'evaluated', 'minimum_months': MODEL_SELECTION_MONTHS,
        'selection_months': split - 3,
        'selection_mae': {name: _mae(errors) for name, errors in scores.items()},
        'holdout_months': 2,
        'holdout_mae': _mae(_errors(values, method, split, len(values))),
        'baseline_holdout_mae': _mae(_errors(values, 'last_month', split, len(values))),
    }


def _category_list(categories):
    return [{'category': name, 'amount': float(amount)}
            for name, amount in sorted(categories.items(), key=lambda kv: (-kv[1], kv[0]))
            if amount != ZERO]


def _history_item(month, summary):
    return {'month': _key(month), 'net_expense': float(summary['net']),
            'gross_expense': float(summary['gross']),
            'shared_reimbursements': float(summary['back']),
            'transaction_count': summary['count'],
            'spending_transaction_count': summary['spending_count'],
            'categories': _category_list(summary['categories'])}


def _forecast(summaries, method):
    window = summaries[-len(WEIGHTS[method]):]
    names = {name for summary in window for name in summary['categories']}
    raw = {name: _weighted([summary['categories'].get(name, ZERO)
                           for summary in window], method) for name in names}
    total = to_cents(_weighted([summary['net'] for summary in window], method))
    # Largest remainder allocation: round down first, then distribute pennies
    # to the largest fractional remainders. Signed categories are supported;
    # the final category sum equals the rounded aggregate exactly.
    penny = Decimal('0.01')
    categories = {name: value.quantize(penny, rounding=ROUND_FLOOR)
                  for name, value in raw.items()}
    pennies = int((total - sum(categories.values(), ZERO)) / penny)
    ranked = sorted(raw, key=lambda name: (-(raw[name] - categories[name]), name))
    for name in ranked[:pennies]:
        categories[name] += penny
    return total, _category_list(categories)


def get_expense_prediction(db: Session, user_id: int, months: int = 3, *, today: date | None = None):
    """Forecast the next 1–3 *full* months, plus a current-month baseline.

    The first observed month is conservatively dropped; a month with no rows
    is treated as missing, not zero. Recent consecutive observed months are
    only a proxy for coverage: this ledger has no statement completeness data.
    """
    if not isinstance(months, int) or isinstance(months, bool) or not 1 <= months <= 3:
        raise ValueError('Forecast months must be between 1 and 3.')
    as_of = today or date.today()
    if not 1901 <= as_of.year <= 9998:
        raise ValueError('Forecast date must be between years 1901 and 9998.')
    current = as_of.replace(day=1)
    # One extra month provides evidence that the first retained month is not
    # the first observed one. Limit queries to the most recent 13 months.
    start = shift_month(current, -(MAX_MONTHS + 1))
    rows = (db.query(Transaction.date, Transaction.category, Transaction.amount,
                     Transaction.transaction_type)
            .filter(Transaction.user_id == user_id, Transaction.date >= start,
                    Transaction.date <= as_of).all())
    grouped = defaultdict(list)
    for row in rows:
        grouped[row.date.replace(day=1)].append(row)
    observed = sorted(m for m in grouped if m < current)
    first = observed[0] if observed else None
    usable = set(observed[1:])  # even if the first appears complete, cannot establish coverage
    consecutive = []
    for offset in range(1, MAX_MONTHS + 1):
        month = shift_month(current, -offset)
        if month not in usable:
            break
        consecutive.append(month)
    consecutive.reverse()
    summaries = [_aggregate(grouped[m]) for m in consecutive]
    current_summary = _aggregate(grouped.get(current, []))
    warnings = [
        'Recorded transactions are not proof of complete monthly statement coverage.',
        'Forecasts are estimates of net spending, not account balances; only categorized transfers are excluded.',
        'Shared expense reimbursements reduce net spending; refunds, cash withdrawals, investments and card payments follow existing dashboard accounting.',
    ]
    if first is not None:
        warnings.append('The first observed historical month is excluded as potentially incomplete.')
    if any(not s['spending_count'] for s in summaries):
        warnings.append('Some observed months have no recorded spending; those months contribute zero recorded spending.')
    data = {
        'status': 'insufficient_data', 'as_of': as_of.isoformat(), 'currency': 'INR',
        'metric': 'net_expense', 'requested_months': months,
        'minimum_history_months': MIN_MONTHS, 'history_months': len(consecutive),
        'first_observed_month_excluded': _key(first) if first else None,
        'history': [_history_item(m, s) for m, s in zip(consecutive, summaries)],
        'current_month': {**_history_item(current, current_summary), 'baseline_net_expense': None},
        'model': None, 'evaluation': None, 'forecasts': [], 'warnings': warnings,
    }
    if len(consecutive) < MIN_MONTHS:
        data['reason'] = ('Need at least 3 consecutive recorded historical months ending last month, '
                          'after excluding the first observed month. Import more complete history.')
        return data
    if not any(s['spending_count'] for s in summaries):
        data['reason'] = 'No recorded expenses or shared reimbursements in the usable historical months.'
        return data
    method, evaluation = _choose_model([s['net'] for s in summaries])
    total, categories = _forecast(summaries, method)
    data.update(status='ready', model=method, evaluation=evaluation)
    data['current_month']['baseline_net_expense'] = float(total)
    data['current_month']['actual_above_baseline'] = current_summary['net'] > total
    data['forecasts'] = [
        {'month': _key(shift_month(current, offset)), 'predicted_net_expense': float(total),
         'categories': categories}
        for offset in range(1, months + 1)
    ]
    warnings.append('Future months use the same recent spending level; no trend, seasonal or one-off event prediction is claimed.')
    warnings.append('Current-month baseline excludes current-month transactions from training and is not a month-end projection.')
    if evaluation['status'] == 'evaluated':
        warnings.append('Holdout MAE measures one-month-ahead historical errors on just two months, not future accuracy or a confidence interval.')
    else:
        warnings.append('Not enough history for separate model selection and evaluation; using a fixed weighted average.')
    return data
