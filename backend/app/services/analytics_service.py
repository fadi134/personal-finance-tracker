"""Read-only, date-scoped analytics; existing dashboard accounting is preserved."""
from collections import Counter, defaultdict
from datetime import date, timedelta
from decimal import Decimal
import re

from sqlalchemy.orm import Session

from app.constants.categories import SHARED_EXPENSES
from app.models.transaction import Transaction
from app.services.dashboard_logic import ZERO, UNCATEGORIZED, to_cents

DAY = timedelta(days=1)
TRANSFERS = 'Transfers'
MAX_DAYS = 1830
GRAINS = ('day', 'week', 'month', 'year')
# These names indicate a possible subscription, not proof of a contract.
SUBSCRIPTION_HINT = re.compile(r'\b(?:netflix|spotify|hotstar|prime video|youtube premium|apple music|subscription)\b', re.I)


def resolve_period(start_date=None, end_date=None, today=None):
    end = end_date or today or date.today()
    start = start_date or end.replace(day=1)
    days = (end - start).days + 1
    if not 1 <= days <= MAX_DAYS:
        raise ValueError('Date range must contain between 1 and 1830 days.')
    # Allow room for the previous period and recurrence lookback.
    if start.year < 1900 or end.year > 9998:
        raise ValueError('Dates must be between 1900 and 9998.')
    return start, end, days


def _percent(numerator, denominator):
    return None if denominator <= 0 else float(to_cents(numerator * 100 / denominator))


def _totals(rows):
    income = expense = back = transfers_in = transfers_out = ZERO
    for row in rows:
        amount = to_cents(row.amount)
        incoming = row.transaction_type == 'Income'
        if row.category == TRANSFERS:
            if incoming:
                transfers_in += amount
            else:
                transfers_out += amount
        elif incoming:
            income += amount
            if row.category == SHARED_EXPENSES:
                back += amount
        else:
            expense += amount
    net_income, net_expense = income - back, expense - back
    return dict(total_income=net_income, total_expense=net_expense,
                net_cash_flow=income-expense, gross_inflow=income, gross_outflow=expense,
                shared_reimbursements=back, transfers_in=transfers_in,
                transfers_out=transfers_out, total_transactions=len(rows))


def _numbers(totals):
    result = {key: float(value) if isinstance(value, Decimal) else value for key, value in totals.items()}
    result['savings_rate'] = _percent(totals['net_cash_flow'], totals['total_income'])
    return result


def _period(start, end):
    return {'start_date': start.isoformat(), 'end_date': end.isoformat(), 'days': (end-start).days+1}


def _bucket(day, grain):
    if grain == 'day':
        return day
    if grain == 'week':
        return day - timedelta(days=day.weekday())
    if grain == 'month':
        return day.replace(day=1)
    return day.replace(month=1, day=1)


def _timeline(rows, start, days, grain):
    buckets = {_bucket(start + timedelta(days=i), grain): [] for i in range(days)}
    for row in rows:
        buckets[_bucket(row.date, grain)].append(row)
    return [{'period_start': key.isoformat(), **_numbers(_totals(items))}
            for key, items in sorted(buckets.items())]


def _categories(rows):
    expenses, income = defaultdict(lambda: ZERO), defaultdict(lambda: ZERO)
    for row in rows:
        category = row.category or UNCATEGORIZED
        if category == TRANSFERS:
            continue
        amount = to_cents(row.amount)
        if row.transaction_type == 'Expense':
            expenses[category] += amount
        elif category == SHARED_EXPENSES:
            expenses[category] -= amount
        else:
            income[category] += amount
    def format_totals(data):
        return [{'category': key, 'amount': float(value)}
                for key, value in sorted(data.items(), key=lambda pair: (-pair[1], pair[0])) if value]
    return {'expenses': format_totals(expenses), 'income': format_totals(income)}


def _payee(row):
    # Manual descriptions are not necessarily merchant names. Do not invent one.
    return ' '.join((row.payee or '').split()).casefold()


def _outgoing(rows):
    return [r for r in rows if r.transaction_type == 'Expense' and r.category != TRANSFERS]


def _merchants(outgoing, limit):
    groups = defaultdict(list)
    for row in outgoing:
        groups[_payee(row)].append(row)
    ranked = []
    unknown = groups.pop('', [])
    for key, items in groups.items():
        label = Counter(' '.join(r.payee.split()) for r in items).most_common(1)[0][0]
        total = sum((to_cents(r.amount) for r in items), ZERO)
        ranked.append((total, key, {'merchant': label, 'amount': float(total), 'count': len(items)}))
    ranked.sort(key=lambda item: (-item[0], item[1]))
    return {'items': [item[2] for item in ranked[:limit]], 'distinct_merchants': len(ranked),
            'unidentified_count': len(unknown),
            'unidentified_amount': float(sum((to_cents(r.amount) for r in unknown), ZERO))}


def _recurring(rows, end):
    """Conservative monthly candidates: latest 3 payments, separate months, similar amounts.
    Exclude cash, investments, transfers, gifts and reimbursements from the heuristic.
    """
    excluded = {SHARED_EXPENSES, 'Cash Withdrawal', 'Credit Card Payment', 'Investments & Savings',
                'Personal & Gifts', 'Donations & Charity', 'Others', None}
    groups = defaultdict(list)
    for row in _outgoing(rows):
        if _payee(row) and row.category not in excluded:
            groups[(_payee(row), row.category)].append(row)
    result = []
    for (_, category), items in groups.items():
        items.sort(key=lambda r: (r.date, r.id))
        if len(items) < 3:
            continue
        latest = items[-3:]
        intervals = [(b.date-a.date).days for a,b in zip(latest, latest[1:])]
        months = {(r.date.year, r.date.month) for r in latest}
        amounts = [to_cents(r.amount) for r in latest]
        typical = sorted(amounts)[1]
        if len(months) != 3 or not all(25 <= gap <= 35 for gap in intervals):
            continue
        if (end-latest[-1].date).days > 45 or max(amounts)-min(amounts) > max(Decimal('1'), typical*Decimal('.10')):
            continue
        merchant = latest[-1].payee
        hint = bool(SUBSCRIPTION_HINT.search(merchant) or SUBSCRIPTION_HINT.search(latest[-1].description or ''))
        result.append({'merchant': merchant, 'category': category, 'typical_amount': float(typical),
                       'observed_payments': len(latest), 'evidence_transaction_ids': [r.id for r in latest],
                       'last_payment_date': latest[-1].date.isoformat(), 'cadence': 'approximately monthly',
                       'possible_subscription': hint})
    return sorted(result, key=lambda r: (-r['typical_amount'], r['merchant'].casefold(), r['category']))


def get_monthly_timeline(db: Session, user_id: int, start_date, end_date):
    """Only the timeline needed by the twin, with identical accounting logic."""
    start, end, days = resolve_period(start_date, end_date)
    rows = (db.query(Transaction.date, Transaction.amount, Transaction.category,
                     Transaction.transaction_type)
            .filter(Transaction.user_id == user_id, Transaction.date >= start,
                    Transaction.date <= end).all())
    return _timeline(rows, start, days, 'month')


def get_twin_current_context(db: Session, user_id: int, start_date, end_date):
    """Current summary and recurrence evidence, without building unused charts."""
    start, end, _ = resolve_period(start_date, end_date)
    lookback = end - timedelta(days=179)
    rows = (db.query(Transaction.id, Transaction.date, Transaction.amount,
                     Transaction.category, Transaction.transaction_type,
                     Transaction.payee, Transaction.description)
            .filter(Transaction.user_id == user_id,
                    Transaction.date >= min(start, lookback), Transaction.date <= end)
            .order_by(Transaction.date, Transaction.id).all())
    recurring = _recurring([r for r in rows if r.date >= lookback], end)
    return {'summary': _numbers(_totals([r for r in rows if r.date >= start])),
            'recurring_expenses': recurring,
            'possible_subscriptions': [r for r in recurring if r['possible_subscription']]}


def get_advanced_analytics(db: Session, user_id: int, start_date=None, end_date=None,
                           granularity='month', limit=10, *, today=None):
    if granularity not in GRAINS:
        raise ValueError('Invalid granularity.')
    if not 1 <= limit <= 50:
        raise ValueError('Limit must be between 1 and 50.')
    start, end, days = resolve_period(start_date, end_date, today)
    previous_start, previous_end = start - timedelta(days=days), start - DAY
    lookback = end - timedelta(days=179)
    # One user-scoped query for current, prior and recent recurrence evidence. No writes.
    rows = (db.query(Transaction).filter(Transaction.user_id == user_id,
            Transaction.date >= min(previous_start, lookback), Transaction.date <= end)
            .order_by(Transaction.date, Transaction.id).all())
    current = [r for r in rows if start <= r.date <= end]
    previous = [r for r in rows if previous_start <= r.date <= previous_end]
    now, before = _totals(current), _totals(previous)
    outgoing = _outgoing(current)
    daily = defaultdict(list)
    for row in current:
        daily[row.date].append(row)
    heatmap = []
    for offset in range(days):
        day = start + timedelta(days=offset)
        totals = _totals(daily[day])
        heatmap.append({'date': day.isoformat(), 'expense': float(totals['total_expense']),
                        'gross_outflow': float(totals['gross_outflow']), 'count': len(_outgoing(daily[day]))})
    top = sorted(outgoing, key=lambda r: (-to_cents(r.amount), -r.date.toordinal(), -r.id))[:limit]
    recurring = _recurring([r for r in rows if lookback <= r.date <= end], end)
    return {
        'period': _period(start, end), 'previous_period': _period(previous_start, previous_end),
        'summary': _numbers(now), 'previous_summary': _numbers(before),
        'comparison': {key: {'change': float(now[key]-before[key]),
                             'change_pct': _percent(now[key]-before[key], before[key])}
                       for key in ('total_income', 'total_expense', 'net_cash_flow')},
        'granularity': granularity, 'timeline': _timeline(current, start, days, granularity),
        'categories': _categories(current), 'merchants': _merchants(outgoing, limit),
        'top_expenses': [{'id': r.id, 'date': r.date.isoformat(), 'description': r.description,
                          'payee': r.payee, 'amount': float(to_cents(r.amount)),
                          'category': r.category or UNCATEGORIZED} for r in top],
        'heatmap': heatmap,
        'recurring_lookback': _period(lookback, end),
        'recurring_expenses': recurring,
        'possible_subscriptions': [item for item in recurring if item['possible_subscription']],
    }
