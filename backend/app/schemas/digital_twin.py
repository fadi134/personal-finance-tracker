"""Validated, explicit hypothetical assumptions; nothing is persisted."""
from decimal import Decimal
from typing import Annotated
from pydantic import BaseModel, ConfigDict, Field, field_validator
from app.schemas.budget import BUDGET_CATEGORIES, OVERALL

Money = Annotated[Decimal, Field(ge=0, max_digits=12, decimal_places=2)]
Percent = Annotated[Decimal, Field(ge=-100, le=1000, max_digits=7, decimal_places=2)]


class SimulationRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    months: int = Field(default=6, ge=1, le=12)
    starting_savings: Money | None = None  # at start of next full month, not current bank balance
    monthly_income_override: Money | None = None
    monthly_expense_override: Money | None = None
    income_change_percent: Percent = Decimal('0')
    category_change_percent: dict[str, Percent] = Field(default_factory=dict, max_length=21)
    extra_monthly_expense: Money = Decimal('0')
    one_time_expense: Money = Decimal('0')
    one_time_month: int = Field(default=1, ge=1, le=12)
    savings_goal: Money | None = None

    @field_validator('category_change_percent')
    @classmethod
    def known_categories(cls, value):
        if any(key not in BUDGET_CATEGORIES or key == OVERALL for key in value):
            raise ValueError('Use an exact spending category (not Overall or Transfers).')
        return value
