from datetime import date
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from app.constants.categories import categories_for, CATEGORIES
from app.constants.transaction_type import TransactionType
from app.database.connection import get_db
from app.dependencies.auth import get_current_user
from app.models.user import User
from app.schemas.transaction import (
    CategorySuggestionRequest,
    CategorySuggestionResponse,
    EditPreviewResponse,
    BulkSelection,
    BulkEditRequest,
    BulkEditResponse,
    BulkDeleteResponse,
    TransactionCreate,
    TransactionUpdate,
    TransactionResponse,
    ReviewGroupsResponse,
    ApplyGroupRequest,
    ApplyGroupResponse,
    CorrectionResponse,
    SpotCheckItem,
    SpotCheckConfirmRequest,
    SpotCheckConfirmResponse,
)
from app.services.edit_logic import editable_fields
from app.services import (
    transaction_service, review_service, correction_service,
    recategorize_service, spot_check_service,
)

router = APIRouter(
    prefix="/transactions",
    tags=["Transactions"],
)


@router.post(
    "/",
    response_model=TransactionResponse,
    status_code=201,
    summary="Create Transaction",
    description="Creates a new income or expense transaction."
)
def create_transaction(
    transaction: TransactionCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return transaction_service.create_transaction(db, transaction, current_user.id)


@router.get(
    "/categories",
    response_model=list[str],
    summary="List Categories",
    description=(
        "The categories a transaction can have (for dropdowns). Send transaction_type=Income "
        "or Expense to get only the ones that fit that direction."
    )
)
def list_categories(transaction_type: Optional[TransactionType] = None):
    if transaction_type is None:
        return CATEGORIES
    return categories_for(transaction_type.value)


@router.get(
    "/review-groups",
    response_model=ReviewGroupsResponse,
    summary="Review By Payee",
    description=(
        "Unconfirmed transactions grouped by payee, biggest group first. Spellings that banks "
        "cut differently are one group (see payees). sort=count (default) puts the groups with "
        "most rows first; sort=amount puts the most money first. batches lists same-day, "
        "same-amount payments to several different people. Answer a group or a batch with "
        "POST /transactions/review-groups/apply using its transaction_ids."
    )
)
def review_groups(
    sort: Literal["count", "amount"] = "count",
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return review_service.get_review_groups(db, current_user.id, sort)


@router.post(
    "/review-groups/apply",
    response_model=ApplyGroupResponse,
    summary="Answer A Review Group",
    description=(
        "Gives all the listed transactions this category as your answer and remembers it for "
        "every payee spelling in the group. Other unconfirmed transactions with exactly the same "
        "payee are confirmed too (also_updated). Transactions you already confirmed are skipped."
    )
)
def apply_review_group(
    body: ApplyGroupRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        return review_service.apply_group(db, current_user.id, body.transaction_ids, body.category)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.get(
    "/categorization-report",
    summary="Categorization Report",
    description="How your transactions were categorized and how much still needs you (coverage, not accuracy)."
)
def categorization_report(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return review_service.get_categorization_report(db, current_user.id)


@router.post(
    "/recategorize",
    summary="Re-run Categorization",
    description=(
        "Runs the categorizer again on every transaction you have NOT confirmed, so new rules, "
        "dictionary entries and hints reach rows imported earlier. Rows you set yourself are "
        "never touched. With apply=false (default) it only shows what would change; send "
        "apply=true to save it."
    )
)
def recategorize(
    apply: bool = False,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return recategorize_service.recategorize_unconfirmed(db, current_user.id, apply)


@router.get(
    "/spot-check",
    response_model=list[SpotCheckItem],
    summary="Spot-Check Automatic Answers",
    description=(
        "A random sample of answers the system gave confidently (memory, rules, dictionary), one "
        "per payee. Confirm the right ones with POST /transactions/spot-check/confirm and fix "
        "the wrong ones with PUT /transactions/{id}. Both count toward the accuracy report. "
        "Add seed=<number> to get the same sample again, or source=dictionary (or memory / rule) "
        "to check only that layer."
    )
)
def spot_check(
    n: int = Query(30, ge=1, le=100),
    seed: Optional[int] = None,
    source: Optional[Literal["memory", "rule", "dictionary"]] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return spot_check_service.get_spot_check(db, current_user.id, n, seed, source)


@router.post(
    "/spot-check/confirm",
    response_model=SpotCheckConfirmResponse,
    summary="Confirm Spot-Check Answers",
    description="Marks these transactions as correct with the category they already have."
)
def confirm_spot_check(
    body: SpotCheckConfirmRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        return spot_check_service.confirm_spot_check(db, current_user.id, body.transaction_ids)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.get(
    "/corrections",
    response_model=list[CorrectionResponse],
    summary="Correction Log",
    description=(
        "Every time you set a category: what the system had guessed and what you chose "
        "(changed=false means the guess was right and you confirmed it). Newest first."
    )
)
def corrections(
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return correction_service.get_corrections(db, current_user.id, limit, offset)


@router.get(
    "/corrections/summary",
    summary="Correction Summary",
    description="How often you confirmed a guess vs changed it, and which changes you make most."
)
def corrections_summary(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return correction_service.get_corrections_summary(db, current_user.id)


@router.get(
    "/",
    response_model=list[TransactionResponse],
    summary="Get All Transactions",
    description=(
        "Newest first. Use needs_review=true for guesses and defaults you have not confirmed. "
        "category_source=dictionary (or memory / rule / hint / default / user) lists only the "
        "transactions that layer categorized, so you can check them. Each row's category_reason "
        "says which merchant or earlier answer it matched."
    )
)
def get_transactions(
    needs_review: bool = False,
    category: Optional[str] = None,
    category_source: Optional[Literal["memory", "rule", "hint", "dictionary", "default", "user"]] = None,
    transaction_type: Optional[str] = None,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    limit: int = Query(200, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return transaction_service.get_transactions(
        db,
        current_user.id,
        limit=limit,
        offset=offset,
        needs_review=needs_review,
        category=category,
        category_source=category_source,
        transaction_type=transaction_type,
        date_from=date_from,
        date_to=date_to,
    )


@router.post("/suggest-category", response_model=CategorySuggestionResponse,
             summary="Suggest a category before saving")
def suggest_category(
    body: CategorySuggestionRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    prediction = transaction_service.suggest_category(
        db, current_user.id, body.description, body.transaction_type
    )
    return {"category": prediction.category, "reason": prediction.reason,
            "source": prediction.source, "confidence": prediction.confidence,
            "needs_review": prediction.needs_review}


@router.post("/bulk-edit", response_model=BulkEditResponse,
             summary="Change the category of selected transactions")
def bulk_edit(
    body: BulkEditRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        return transaction_service.bulk_edit_category(
            db, current_user.id, body.transaction_ids, body.category, body.remember
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.post("/bulk-delete", response_model=BulkDeleteResponse,
             summary="Delete selected transactions in one operation")
def bulk_delete(
    body: BulkSelection,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        return transaction_service.bulk_delete_transactions(db, current_user.id, body.transaction_ids)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.get(
    "/{transaction_id}",
    response_model=TransactionResponse,
    summary="Get Transaction",
    description="Returns a transaction using its ID."
)
def get_transaction(
    transaction_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),

):
    transaction = transaction_service.get_transaction(db, transaction_id, current_user.id)

    if not transaction:
        raise HTTPException(status_code=404, detail="Transaction not found")

    return transaction


@router.get(
    "/{transaction_id}/editable",
    summary="Current Values For Editing",
    description=(
        "The transaction's current values in the exact shape PUT /transactions/{id} takes. "
        "Copy this into the PUT body, change what you want, and send it."
    )
)
def get_editable(
    transaction_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    transaction = transaction_service.get_transaction(db, transaction_id, current_user.id)

    if not transaction:
        raise HTTPException(status_code=404, detail="Transaction not found")

    return editable_fields(transaction)


@router.post("/{transaction_id}/preview", response_model=EditPreviewResponse,
             summary="Preview how many other transactions an edit would change")
def preview_update(
    transaction_id: int,
    transaction: TransactionUpdate,
    apply_to_similar: bool = True,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        result = transaction_service.preview_update(
            db, transaction_id, transaction, current_user.id, apply_similar=apply_to_similar
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    if result is None:
        raise HTTPException(status_code=404, detail="Transaction not found")
    return result


@router.put(
    "/{transaction_id}",
    response_model=TransactionResponse,
    summary="Update Transaction",
    description=(
        "Changes only the fields you send; everything you leave out stays as it is, so send "
        "just {\"category\": \"Groceries\"} to change the category. To see what is there now, "
        "call GET /transactions/{id}/editable first. "
        "Setting a category also remembers it for this payee; "
        "with apply_to_similar=true (default) the payee's other unconfirmed transactions "
        "get it too. The header X-Updated-Similar says how many changed."
    )
)
def update_transaction(
    transaction_id: int,
    transaction: TransactionUpdate,
    response: Response,
    apply_to_similar: bool = True,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        updated_transaction, changed_similar = transaction_service.update_transaction(
            db,
            transaction_id,
            transaction,
            current_user.id,
            apply_similar=apply_to_similar,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    if not updated_transaction:
        raise HTTPException(status_code=404, detail="Transaction not found")

    response.headers["X-Updated-Similar"] = str(changed_similar)
    return updated_transaction


@router.delete(
    "/{transaction_id}",
    summary="Delete Transaction",
    description="Deletes a transaction by ID."
)
def delete_transaction(
    transaction_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    deleted_transaction = transaction_service.delete_transaction(
        db,
        transaction_id,
        current_user.id,
    )

    if not deleted_transaction:
        raise HTTPException(status_code=404, detail="Transaction not found")

    return {"message": "Transaction deleted successfully"}
