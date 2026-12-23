"""Stateless, short-lived, server-authenticated OCR preview confirmations."""
import hashlib
import hmac
import re
import time

PREVIEW_TTL_SECONDS = 30 * 60
_TOKEN = re.compile(r'v1\.([0-9]{1,12})\.([0-9a-f]{64})', re.ASCII)


def _signature(payload: str, issued: int, secret: str) -> str:
    # Separate this signing purpose from JWT signatures.
    key = hmac.digest(secret.encode('utf-8'), b'finance-tracker/ocr-preview/v1', 'sha256')
    message = f'v1.{issued}.'.encode('ascii') + payload.encode('utf-8')
    return hmac.new(key, message, hashlib.sha256).hexdigest()


def issue_preview_token(payload: str, secret: str) -> str:
    issued = int(time.time())
    return f'v1.{issued}.{_signature(payload, issued, secret)}'


def verify_preview_token(token: str | None, payload: str, secret: str) -> bool:
    if not token or len(token) > 80:
        return False
    match = _TOKEN.fullmatch(token)
    if not match:
        return False
    issued = int(match.group(1))
    age = time.time() - issued
    if not 0 <= age < PREVIEW_TTL_SECONDS:
        return False
    return hmac.compare_digest(match.group(2), _signature(payload, issued, secret))
