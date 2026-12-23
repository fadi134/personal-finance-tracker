import bcrypt

from app.utils.password_policy import password_bytes


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password_bytes(password), bcrypt.gensalt()).decode('utf-8')


def verify_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(password_bytes(password), hashed.encode('utf-8'))
    except (ValueError, TypeError, AttributeError):
        return False
