from pydantic import BaseModel


class DashboardSummary(BaseModel):
    total_income: float
    total_expense: float
    balance: float
    total_transactions: int
    # moved between your own accounts: left out of income and expense above
    transfers_in: float = 0.0
    transfers_out: float = 0.0