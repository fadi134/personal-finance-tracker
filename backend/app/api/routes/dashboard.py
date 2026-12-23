from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from app.dependencies.auth import get_current_user
from app.models.user import User
from app.schemas.transaction import TransactionResponse
from app.database.connection import get_db
from app.services.dashboard_service import (
    get_dashboard_summary,
    get_category_summary,
    get_monthly_expenses,
    get_income_category_summary,
    get_recent_transactions,

)
from app.schemas.dashboard import DashboardSummary
from app.services.analytics_service import get_advanced_analytics
from app.services.expense_prediction_service import get_expense_prediction

router = APIRouter(
    prefix="/dashboard",
    tags=["Dashboard"]
)


@router.get(
    "/summary",
    response_model=DashboardSummary
)
def dashboard_summary(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):

    return get_dashboard_summary(
        db,
        current_user.id
    )

@router.get("/categories")
def category_dashboard(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):

    return get_category_summary(
        db,
        current_user.id
    )

@router.get("/income-categories")
def income_category_dashboard(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    return get_income_category_summary(
        db,
        current_user.id
    )

@router.get("/monthly")
def monthly_dashboard(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    return get_monthly_expenses(
        db,
        current_user.id
    )

@router.get("/recent", response_model=list[TransactionResponse])
def recent_transactions(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    return get_recent_transactions(
        db,
        current_user.id
    )

@router.get("/analytics")
def advanced_dashboard(
    start_date: date | None = None,
    end_date: date | None = None,
    granularity: Literal["day", "week", "month", "year"] = "month",
    limit: int = Query(10, ge=1, le=50),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Chart-ready analytics for the signed-in user's transactions."""
    try:
        return get_advanced_analytics(db, current_user.id, start_date, end_date, granularity, limit)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get('/expense-prediction')
def expense_prediction(
    months: int = Query(3, ge=1, le=3),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Forecast the next full calendar months using recorded historical spending."""
    return get_expense_prediction(db, current_user.id, months)
