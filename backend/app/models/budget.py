"""One independent spending limit per user, calendar month and category."""
from sqlalchemy import Column, Integer, String, Date, Numeric, ForeignKey, CheckConstraint, UniqueConstraint
from app.database.base import Base


class Budget(Base):
    __tablename__ = 'budgets'
    __table_args__ = (
        UniqueConstraint('user_id', 'month', 'category', name='uq_budget_user_month_category'),
        CheckConstraint('amount > 0', name='ck_budget_positive_amount'),
        CheckConstraint('alert_threshold >= 1 AND alert_threshold <= 100', name='ck_budget_alert_threshold'),
    )
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    month = Column(Date, nullable=False)  # first day of calendar month
    category = Column(String, nullable=False)  # 'Overall' is the non-category limit
    amount = Column(Numeric(12, 2), nullable=False)
    alert_threshold = Column(Integer, nullable=False, default=80, server_default='80')
