from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from fastapi.security import OAuth2PasswordRequestForm
from app.services.user_service import authenticate_user
from app.utils.jwt import create_access_token
from app.dependencies.auth import get_current_user
from app.models.user import User
from app.database.connection import get_db
from app.schemas.user import UserCreate, UserResponse
from app.services.user_service import create_user
from app.schemas.user import ChangePassword
from app.services.user_service import change_password

router = APIRouter(
    prefix="/auth",
    tags=["Authentication"]
)


@router.post(
    "/register",
    response_model=UserResponse
)
def register(
    user: UserCreate,
    db: Session = Depends(get_db)
):

    db_user = create_user(db, user)

    if db_user is None:
        raise HTTPException(
            status_code=400,
            detail="Username or email already exists."
        )

    return db_user

@router.post("/login")
def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db)
):

    db_user = authenticate_user(
        db,
        form_data.username,   # username field will contain the email
        form_data.password
    )

    if not db_user:
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password."
        )

    access_token = create_access_token(
        {"sub": str(db_user.id)}
    )

    return {
        "access_token": access_token,
        "token_type": "bearer"
    }
@router.get(
    "/me",
    response_model=UserResponse
)
def me(current_user: User = Depends(get_current_user)):
    return current_user

@router.put("/change-password")
def update_password(
    password: ChangePassword,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):

    success = change_password(
        db,
        current_user,
        password.current_password,
        password.new_password,
    )

    if not success:
        raise HTTPException(
            status_code=400,
            detail="Current password is incorrect."
        )

    return {
        "message": "Password changed successfully."
    }

from pydantic import BaseModel, EmailStr

class UserResponse(BaseModel):
    id: int
    name: str
    email: EmailStr

    class Config:
        from_attributes = True
