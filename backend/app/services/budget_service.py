"""Live budget progress from recorded transactions, using dashboard accounting rules."""
from collections import defaultdict
from datetime import date
from decimal import Decimal
from sqlalchemy import func, case
from sqlalchemy.exc import IntegrityError
from app.models.budget import Budget
from app.models.transaction import Transaction
from app.schemas.budget import OVERALL, parse_month
from app.constants.categories import SHARED_EXPENSES
from app.services.dashboard_logic import ZERO, UNCATEGORIZED, to_cents


class BudgetNotFound(Exception):
    pass


class BudgetConflict(Exception):
    pass


def next_month(month):
    return date(month.year + (month.month == 12), month.month % 12 + 1, 1)


def month_key(month):
    return month.strftime('%Y-%m')


def get_budget(db, user_id, budget_id):
    row = db.query(Budget).filter(Budget.user_id == user_id, Budget.id == budget_id).first()
    if row is None:
        raise BudgetNotFound('Budget not found.')
    return row


def spending(db, user_id, month):
    """Expense debits less shared reimbursements in the same month; transfers excluded."""
    category = func.coalesce(func.nullif(Transaction.category, ''), UNCATEGORIZED)
    signed_amount = case(
        (Transaction.transaction_type == 'Expense', Transaction.amount),
        (Transaction.category == SHARED_EXPENSES, -Transaction.amount),
        else_=0,
    )
    # Keep uncategorized rows, and do not count regular incoming money as negative spending.
    rows = (db.query(category, func.sum(signed_amount))
            .filter(Transaction.user_id == user_id, Transaction.date >= month,
                    Transaction.date < next_month(month), category != 'Transfers',
                    (Transaction.transaction_type == 'Expense') |
                    ((Transaction.transaction_type == 'Income') & (Transaction.category == SHARED_EXPENSES)))
            .group_by(category).all())
    totals = {name: to_cents(amount) for name, amount in rows}
    return totals, sum(totals.values(), ZERO)


def progress(row, totals, overall):
    net = overall if row.category == OVERALL else totals.get(row.category, ZERO)
    # Reimbursements may make net spending negative. They do not increase the budget limit.
    spent = max(ZERO, net)
    limit = to_cents(row.amount)
    remaining = limit - spent
    raw_pct = spent * Decimal(100) / limit
    if spent > limit:
        status = 'over_budget'
    elif spent == limit:
        status = 'limit_reached'
    elif raw_pct >= row.alert_threshold:
        status = 'near_limit'
    else:
        status = 'within_budget'
    return {'id': row.id, 'month': month_key(row.month), 'category': row.category,
            'amount': float(limit), 'net_spent': float(net), 'spent': float(spent),
            'remaining': float(remaining), 'overspent': float(max(ZERO, -remaining)),
            'used_percent': float(to_cents(raw_pct)), 'alert_threshold': row.alert_threshold,
            'status': status}


def detail(db, user_id, budget_id):
    row = get_budget(db, user_id, budget_id)
    return progress(row, *spending(db, user_id, row.month))


def create_budget(db, user_id, data):
    month = parse_month(data.month)
    row = Budget(user_id=user_id, month=month, category=data.category, amount=data.amount,
                 alert_threshold=data.alert_threshold)
    db.add(row)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        # Do not mislabel unrelated DB failures as duplicates.
        if db.query(Budget).filter_by(user_id=user_id, month=month, category=data.category).first():
            raise BudgetConflict('A budget already exists for this month and category.') from None
        raise
    db.refresh(row)
    return progress(row, *spending(db, user_id, month))


def update_budget(db, user_id, budget_id, data):
    row = get_budget(db, user_id, budget_id)
    for key, value in data.model_dump(exclude_unset=True).items():
        setattr(row, key, value)
    db.commit()
    db.refresh(row)
    return progress(row, *spending(db, user_id, row.month))


def delete_budget(db, user_id, budget_id):
    db.delete(get_budget(db, user_id, budget_id))
    db.commit()


def month_report(db, user_id, month, rows=None):
    if rows is None:
        rows = db.query(Budget).filter_by(user_id=user_id, month=month).all()
    totals, overall = spending(db, user_id, month)
    items = [progress(row, totals, overall) for row in sorted(rows, key=lambda r: (r.category != OVERALL, r.category))]
    return {'month': month_key(month), 'total_net_spending': float(overall), 'budgets': items,
            'alerts': [item for item in items if item['status'] != 'within_budget']}


def history(db, user_id, start, end):
    count = (end.year-start.year)*12 + end.month-start.month + 1
    if not 1 <= count <= 36:
        raise ValueError('History must span 1 to 36 calendar months.')
    groups = defaultdict(list)
    for row in db.query(Budget).filter(Budget.user_id == user_id, Budget.month >= start, Budget.month <= end).all():
        groups[row.month].append(row)
    reports = []
    month = start
    for _ in range(count):
        reports.append(month_report(db, user_id, month, groups[month]))
        month = next_month(month)
    return {'start_month': month_key(start), 'end_month': month_key(end), 'months': reports}
