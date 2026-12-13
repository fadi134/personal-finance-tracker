import datetime as dt
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.constants.categories import CATEGORIES, check_category_direction
from app.constants.transaction_type import TransactionType

_CANONICAL_CATEGORIES = {name.lower(): name for name in CATEGORIES}


def canonical_category(value):
    """'shopping' -> 'Shopping'. Unknown names are rejected, so typos cannot create new groups."""
    if value is None:
        return None

    cleaned = value.strip()
    if not cleaned:
        return None

    found = _CANONICAL_CATEGORIES.get(cleaned.lower())
    if found is None:
        raise ValueError(f"Unknown category '{cleaned}'. Allowed: {', '.join(CATEGORIES)}")
    return found


class TransactionCreate(BaseModel):
    model_config = ConfigDict(use_enum_values=True)

    date: dt.date
    description: str = Field(..., min_length=1, max_length=255)
    amount: Decimal = Field(..., gt=0, max_digits=12, decimal_places=2)
    transaction_type: TransactionType
    category: Optional[str] = None
    source: Optional[str] = "Manual"
    notes: Optional[str] = None

    _check_category = field_validator("category")(canonical_category)

    @model_validator(mode="after")
    def _category_fits_direction(self):
        check_category_direction(self.category, self.transaction_type)
        return self


class TransactionUpdate(BaseModel):
    # Every field is optional: send ONLY what you want to change, the rest stays as it is.
    # The example shows one field so the docs page does not offer made-up values for all of them.
    model_config = ConfigDict(use_enum_values=True, json_schema_extra={"examples": [{"category": "Groceries"}]})

    date: Optional[dt.date] = None
    description: Optional[str] = Field(None, min_length=1, max_length=255)
    amount: Optional[Decimal] = Field(None, gt=0, max_digits=12, decimal_places=2)
    transaction_type: Optional[TransactionType] = None
    category: Optional[str] = None
    source: Optional[str] = None
    notes: Optional[str] = None

    _check_category = field_validator("category")(canonical_category)


class TransactionResponse(BaseModel):
    id: int
    date: dt.date
    description: str
    payee: Optional[str] = None
    amount: float
    transaction_type: str
    category: Optional[str] = None
    category_source: Optional[str] = None
    confidence: Optional[float] = None
    predicted_category: Optional[str] = None
    category_reason: Optional[str] = None
    possible_duplicate_of: Optional[int] = None    # set when you add a transaction an import already has
    source: str
    notes: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class ReviewGroup(BaseModel):
    payee: str
    payees: list[str] = []          # every spelling in the group, biggest first
    direction: str
    count: int
    total_amount: float
    suggested_category: Optional[str] = None
    reason: Optional[str] = None          # why that category is suggested
    example_transaction_id: int
    transaction_ids: list[int]
    first_date: dt.date
    last_date: dt.date


class ReviewBatch(BaseModel):
    date: dt.date
    amount: float
    direction: str
    count: int
    total_amount: float
    payees: list[str]
    suggested_category: Optional[str] = None
    transaction_ids: list[int]


class ReviewGroupsResponse(BaseModel):
    groups: list[ReviewGroup]
    batches: list[ReviewBatch] = []
    ungrouped: int
    total_needing_review: int


class ApplyGroupRequest(BaseModel):
    transaction_ids: list[int] = Field(..., min_length=1, max_length=500)
    category: str

    @field_validator("category")
    @classmethod
    def _check_category(cls, value):
        category = canonical_category(value)
        if category is None:
            raise ValueError("category is required")
        return category


class ApplyGroupResponse(BaseModel):
    updated: int
    skipped: int          # already confirmed by you earlier, left alone
    remembered: int       # payee spellings saved to memory
    also_updated: int = 0     # other unconfirmed rows of the same payee, confirmed along with them


class CorrectionResponse(BaseModel):
    id: int
    transaction_id: Optional[int] = None
    description: str
    amount: float
    direction: str
    old_category: Optional[str] = None
    predicted_category: Optional[str] = None
    predicted_source: Optional[str] = None
    new_category: str
    changed: bool
    via: str
    created_at: Optional[dt.datetime] = None

    model_config = ConfigDict(from_attributes=True)


class SpotCheckItem(BaseModel):
    id: int
    date: dt.date
    description: str
    payee: Optional[str] = None
    amount: float
    transaction_type: str
    category: Optional[str] = None
    category_source: Optional[str] = None
    reason: Optional[str] = None
    rows_with_this_payee: int


class SpotCheckConfirmRequest(BaseModel):
    transaction_ids: list[int] = Field(..., min_length=1, max_length=200)


class SpotCheckConfirmResponse(BaseModel):
    confirmed: int
    skipped: int


class CategorySuggestionRequest(BaseModel):
    model_config = ConfigDict(use_enum_values=True, str_strip_whitespace=True)

    description: str = Field(..., min_length=1, max_length=255)
    transaction_type: TransactionType


class CategorySuggestionResponse(BaseModel):
    category: str
    reason: str
    source: str
    confidence: float
    needs_review: bool


class EditPreviewResponse(BaseModel):
    also_updated: int
    transaction_ids: list[int]


class BulkSelection(BaseModel):
    transaction_ids: list[int] = Field(..., min_length=1, max_length=500)

    @field_validator("transaction_ids")
    @classmethod
    def _positive_ids(cls, ids):
        if any(i <= 0 for i in ids):
            raise ValueError("Transaction IDs must be positive")
        return list(dict.fromkeys(ids))


class BulkEditRequest(BulkSelection):
    category: str
    remember: bool = False

    @field_validator("category")
    @classmethod
    def _check_category(cls, value):
        category = canonical_category(value)
        if category is None:
            raise ValueError("category is required")
        return category


class BulkEditResponse(BaseModel):
    updated: int
    skipped: int
    remembered: int
    transaction_ids: list[int]


class BulkDeleteResponse(BaseModel):
    deleted: int
    transaction_ids: list[int]
