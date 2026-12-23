import os
import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from dotenv import load_dotenv
import jwt
from jwt import InvalidTokenError

from app.utils.logger import logger

load_dotenv(Path(__file__).resolve().parents[2] / '.env')
SECRET_KEY = os.getenv('SECRET_KEY')
if not SECRET_KEY or not SECRET_KEY.strip():
    raise RuntimeError('SECRET_KEY is not set. Add it to backend/.env')
if len(SECRET_KEY.encode('utf-8')) < 32:
    # Do not break existing installations; operators should rotate weak secrets.
    logger.warning('SECRET_KEY is shorter than 32 bytes; configure a strong random secret.')

ALGORITHM = 'HS256'
ACCESS_TOKEN_EXPIRE_MINUTES = 60
_MAX_USER_ID = 2**63 - 1


def create_access_token(data: dict):
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({'exp': expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


def decode_access_token(token: str) -> int:
    """Accept only signed HS256 tokens with a valid expiry and SQLite user ID."""
    payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM],
                         options={'require': ['exp', 'sub']})
    subject = payload.get('sub')
    expiry = payload.get('exp')
    if type(expiry) is not int or expiry <= time.time():
        raise InvalidTokenError('Invalid expiration claim')
    if not isinstance(subject, str) or not re.fullmatch(r'[1-9][0-9]{0,18}', subject):
        raise InvalidTokenError('Invalid subject claim')
    user_id = int(subject)
    if user_id > _MAX_USER_ID:
        raise InvalidTokenError('Invalid subject claim')
    return user_id
