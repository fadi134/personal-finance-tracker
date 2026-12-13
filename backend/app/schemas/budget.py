from datetime import date
from decimal import Decimal
import re
from typing import Annotated
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from app.constants.categories import categories_for
from app.services.dashboard_logic import UNCATEGORIZED

OVERALL = 'Overall'
BUDGET_CATEGORIES = [OVERALL] + [c for c in categories_for('Expense') if c != 'Transfers'] + [UNCATEGORIZED]
Money = Annotated[Decimal, Field(gt=0, max_digits=12, decimal_places=2)]
Threshold = Annotated[int, Field(ge=1, le=100)]


def parse_month(value: str) -> date:
    if not re.fullmatch(r'[0-9]{4}-(0[1-9]|1[0-2])', value):
        raise ValueError('Month must be YYYY-MM.')
    year, month = map(int, value.split('-'))
    if not 1900 <= year <= 9998:
        raise ValueError('Year must be between 1900 and 9998.')
    return date(year, month, 1)


class BudgetCreate(BaseModel):
    model_config = ConfigDict(extra='forbid')
    month: str = Field(pattern=r'^[0-9]{4}-(0[1-9]|1[0-2])$')
    category: str = OVERALL
    amount: Money
    alert_threshold: Threshold = 80

    @field_validator('month')
    @classmethod
    def valid_month(cls, value):
        parse_month(value)
        return value

    @field_validator('category')
    @classmethod
    def valid_category(cls, value):
        canonical = {c.casefold(): c for c in BUDGET_CATEGORIES}.get(value.strip().casefold())
        if canonical is None:
            raise ValueError('Choose Overall or an expense category other than Transfers.')
        return canonical


class BudgetUpdate(BaseModel):
    model_config = ConfigDict(extra='forbid')
    amount: Money | None = None
    alert_threshold: Threshold | None = None

    @model_validator(mode='after')
    def validate_patch(self):
        if not self.model_fields_set or any(getattr(self, key) is None for key in self.model_fields_set):
            raise ValueError('Provide at least one non-null field to update.')
        return self
