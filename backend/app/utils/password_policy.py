"""bcrypt accepts at most 72 UTF-8 bytes, not 72 Unicode characters."""
MAX_PASSWORD_BYTES = 72


def password_bytes(password: str) -> bytes:
    try:
        encoded = password.encode('utf-8')
    except UnicodeEncodeError as exc:
        raise ValueError('Password must be valid UTF-8.') from exc
    if len(encoded) > MAX_PASSWORD_BYTES:
        raise ValueError('Password must be at most 72 UTF-8 bytes.')
    return encoded


def validate_password_length(password: str) -> str:
    password_bytes(password)
    return password
