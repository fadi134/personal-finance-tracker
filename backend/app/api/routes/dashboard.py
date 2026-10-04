from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.dependencies.auth import get_current_user
from app.models.user import User
from app.database.connection import get_db
from app.services.dashboard_service import (
    get_dashboard_summary,
    get_category_summary,
    get_monthly_expenses,
    get_recent_transactions,

)
from app.schemas.dashboard import DashboardSummary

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

@router.get("/monthly")
def monthly_dashboard(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    return get_monthly_expenses(
        db,
        current_user.id
    )

@router.get("/recent")
def recent_transactions(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    return get_recent_transactions(
        db,
        current_user.id
    )