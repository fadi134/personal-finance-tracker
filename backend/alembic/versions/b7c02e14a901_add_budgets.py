"""Add monthly budgets without modifying transaction data."""
from alembic import op
import sqlalchemy as sa

revision = 'b7c02e14a901'
down_revision = '74994481fbce'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'budgets',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('month', sa.Date(), nullable=False),
        sa.Column('category', sa.String(), nullable=False),
        sa.Column('amount', sa.Numeric(12, 2), nullable=False),
        sa.Column('alert_threshold', sa.Integer(), server_default='80', nullable=False),
        sa.UniqueConstraint('user_id', 'month', 'category', name='uq_budget_user_month_category'),
        sa.CheckConstraint('amount > 0', name='ck_budget_positive_amount'),
        sa.CheckConstraint('alert_threshold >= 1 AND alert_threshold <= 100', name='ck_budget_alert_threshold'),
    )


def downgrade():
    op.drop_table('budgets')
