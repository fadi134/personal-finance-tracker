from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.user import User
from app.schemas.user import UserCreate
from app.utils.security import hash_password, verify_password


def create_user(db: Session, user: UserCreate):

    existing = db.query(User).filter(
        (User.username == user.username) |
        (func.lower(User.email) == user.email)
    ).first()

    if existing:
        return None

    db_user = User(
        username=user.username,
        email=user.email,
        hashed_password=hash_password(user.password),
    )

    db.add(db_user)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return None

    db.refresh(db_user)
    return db_user


def authenticate_user(db, email: str, password: str):

    user = (
        db.query(User)
        .filter(func.lower(User.email) == email.strip().lower())
        .first()
    )

    if not user:
        return None

    if not verify_password(password, user.hashed_password):
        return None

    return user

def change_password(
    db: Session,
    user: User,
    current_password: str,
    new_password: str,
):

    if not verify_password(
        current_password,
        user.hashed_password
    ):
        return False

    user.hashed_password = hash_password(new_password)

    db.commit()

    return True