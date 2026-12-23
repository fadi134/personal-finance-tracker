from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database.connection import get_db
from app.dependencies.auth import get_current_user
from app.models.user import User
from app.schemas.digital_twin import SimulationRequest
from app.services.digital_twin_service import profile, simulate

router = APIRouter(prefix='/digital-twin', tags=['Financial Digital Twin'])

@router.get('/profile')
def twin_profile(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return profile(db, current_user.id)

@router.post('/simulate')
def twin_simulate(data: SimulationRequest, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    try:
        return simulate(db, current_user.id, data)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
