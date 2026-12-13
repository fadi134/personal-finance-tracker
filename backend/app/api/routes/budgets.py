from datetime import date
from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session
from app.database.connection import get_db
from app.dependencies.auth import get_current_user
from app.models.user import User
from app.schemas.budget import BudgetCreate, BudgetUpdate, BUDGET_CATEGORIES, parse_month
from app.services import budget_service as service

router = APIRouter(prefix='/budgets', tags=['Budgets'])


def checked_month(value):
    try:
        return parse_month(value)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get('/categories')
def budget_categories(current_user: User = Depends(get_current_user)):
    return {'categories': BUDGET_CATEGORIES}


@router.get('')
def list_budgets(month: str | None = None, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    selected = checked_month(month) if month is not None else date.today().replace(day=1)
    return service.month_report(db, current_user.id, selected)


@router.get('/history')
def budget_history(start_month: str, end_month: str, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    try:
        return service.history(db, current_user.id, checked_month(start_month), checked_month(end_month))
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post('', status_code=201)
def add_budget(data: BudgetCreate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    try:
        return service.create_budget(db, current_user.id, data)
    except service.BudgetConflict as exc:
        raise HTTPException(409, str(exc)) from exc


@router.get('/{budget_id}')
def budget_detail(budget_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    try:
        return service.detail(db, current_user.id, budget_id)
    except service.BudgetNotFound as exc:
        raise HTTPException(404, str(exc)) from exc


@router.patch('/{budget_id}')
def edit_budget(budget_id: int, data: BudgetUpdate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    try:
        return service.update_budget(db, current_user.id, budget_id, data)
    except service.BudgetNotFound as exc:
        raise HTTPException(404, str(exc)) from exc


@router.delete('/{budget_id}', status_code=204)
def remove_budget(budget_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    try:
        service.delete_budget(db, current_user.id, budget_id)
    except service.BudgetNotFound as exc:
        raise HTTPException(404, str(exc)) from exc
    return Response(status_code=204)
