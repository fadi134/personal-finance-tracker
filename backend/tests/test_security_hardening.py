"""Security regressions use synthetic credentials and an isolated in-memory ledger."""
import hashlib
import time

import pytest
from pydantic import ValidationError

from app.schemas.user import ChangePassword, UserCreate
from app.utils import ocr_confirmation as previews
from app.utils.password_policy import password_bytes


@pytest.mark.parametrize('password', ['a' * 73, 'é' * 37, '🔑' * 19])
def test_overlong_password_rejected_at_schema_and_service(password):
    with pytest.raises(ValueError, match='72 UTF-8 bytes'):
        password_bytes(password)
    with pytest.raises(ValidationError):
        UserCreate(username='demo', email='demo@example.com', password=password)
    with pytest.raises(ValidationError):
        ChangePassword(current_password='old-password', new_password=password)


def test_password_boundary_and_existing_bcrypt_hashes():
    bcrypt = pytest.importorskip('bcrypt')
    from app.utils.security import hash_password, verify_password
    password = 'é' * 36
    assert len(password_bytes(password)) == 72
    # Legacy bcrypt hashes for passwords within the limit remain valid.
    legacy = bcrypt.hashpw(password.encode(), bcrypt.gensalt(rounds=4)).decode()
    assert verify_password(password, legacy)
    assert not verify_password(password + 'x', legacy)
    assert not verify_password(password + 'y', legacy)
    assert not verify_password(password, 'invalid-hash')
    with pytest.raises(ValueError):
        hash_password(password + 'x')
    assert verify_password('new-password', hash_password('new-password'))


def test_signed_ocr_token_binding_and_expiration(monkeypatch):
    clock = [1000]
    monkeypatch.setattr(previews.time, 'time', lambda: clock[0])
    payload = '[1,"bank","file",[]]'
    secret = 'test-only-key'
    token = previews.issue_preview_token(payload, secret)
    assert previews.verify_preview_token(token, payload, secret)
    for changed in ('[2,"bank","file",[]]', '[1,"other","file",[]]',
                    '[1,"bank","different",[]]', '[1,"bank","file",[1]]'):
        assert not previews.verify_preview_token(token, changed, secret)
    assert not previews.verify_preview_token(token, payload, 'different-key')
    assert not previews.verify_preview_token(hashlib.sha256(payload.encode()).hexdigest(), payload, secret)
    assert not previews.verify_preview_token(token[:-1] + ('0' if token[-1] != '0' else '1'), payload, secret)
    assert not previews.verify_preview_token('🔑' * 65, payload, secret)
    clock[0] = 999
    assert not previews.verify_preview_token(token, payload, secret)
    clock[0] = 1000 + previews.PREVIEW_TTL_SECONDS - 1
    assert previews.verify_preview_token(token, payload, secret)
    clock[0] += 1
    assert not previews.verify_preview_token(token, payload, secret)


@pytest.fixture
def api(monkeypatch):
    pytest.importorskip('jwt')
    pytest.importorskip('bcrypt')
    pytest.importorskip('httpx')
    monkeypatch.setenv('SECRET_KEY', 'synthetic-test-secret-key-not-for-production')
    from fastapi.testclient import TestClient
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool
    from app.database.base import Base
    from app.database.connection import get_db
    from app.main import app
    from app.models.user import User
    from app.utils.security import hash_password

    engine = create_engine('sqlite://', poolclass=StaticPool, connect_args={'check_same_thread': False})
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine)
    with factory() as db:
        db.add_all([User(id=i, username=f'user{i}', email=f'u{i}@example.com',
                         hashed_password=hash_password('valid-password')) for i in (1, 2)])
        db.commit()
    def isolated_db():
        with factory() as db:
            yield db
    monkeypatch.setitem(app.dependency_overrides, get_db, isolated_db)
    with TestClient(app) as client:
        yield client
    engine.dispose()


def _headers(token):
    return {'Authorization': 'Bearer ' + token}


def test_jwt_rejects_invalid_claims_and_signature(api):
    import jwt
    from app.utils.jwt import SECRET_KEY, create_access_token
    future = int(time.time()) + 600
    valid = create_access_token({'sub': '1'})
    assert api.get('/auth/me', headers=_headers(valid)).json()['id'] == 1
    invalid_claims = [
        {'sub': '1'}, {'exp': future}, {'sub': '1', 'exp': int(time.time()) - 1},
        {'sub': '1', 'exp': str(future)}, {'sub': '1', 'exp': None},
        {'sub': '1', 'exp': future + .5}, {'sub': '0', 'exp': future},
        {'sub': '-1', 'exp': future}, {'sub': '01', 'exp': future},
        {'sub': '9223372036854775808', 'exp': future}, {'sub': 1, 'exp': future},
        {'sub': '9999', 'exp': future},
    ]
    tokens = [jwt.encode(claims, SECRET_KEY, algorithm='HS256') for claims in invalid_claims]
    tokens += [jwt.encode({'sub': '1', 'exp': future}, 'wrong-key-that-is-long-enough-for-hs256', algorithm='HS256'),
               jwt.encode({'sub': '1', 'exp': future}, SECRET_KEY, algorithm='HS384'),
               'not-a-jwt']
    for token in tokens:
        response = api.get('/auth/me', headers=_headers(token))
        assert response.status_code == 401, response.text
        assert response.headers['www-authenticate'] == 'Bearer'


def test_auth_password_validation_and_no_echo(api):
    from app.utils.jwt import create_access_token
    password = '🔑' * 19
    headers = _headers(create_access_token({'sub': '1'}))
    register = api.post('/auth/register', json={'username': 'demo', 'email': 'demo@example.com', 'password': password})
    assert register.status_code == 422
    assert password not in register.text and 'input' not in register.json()['detail'][0]
    changed = api.put('/auth/change-password', headers=headers, json={'current_password': 'valid-password', 'new_password': password})
    assert changed.status_code == 422 and password not in changed.text
    assert api.post('/auth/login', data={'username': 'u1@example.com', 'password': 'valid-password'}).status_code == 200
    assert api.post('/auth/login', data={'username': 'u1@example.com', 'password': password}).status_code == 401
    changed = api.put('/auth/change-password', headers=headers, json={'current_password': 'valid-password', 'new_password': 'changed-password'})
    assert changed.status_code == 200
    assert api.post('/auth/login', data={'username': 'u1@example.com', 'password': 'valid-password'}).status_code == 401
    assert api.post('/auth/login', data={'username': 'u1@example.com', 'password': 'changed-password'}).status_code == 200


def test_ocr_confirmation_route_rejects_wrong_user_and_unsigned_tokens(api, monkeypatch):
    from app.api.routes import pdf_import
    from app.parsers.statement_reader import StatementRead
    from app.utils.jwt import create_access_token
    from app.parsers.base import ParsedRow, ParseResult
    from datetime import date
    from decimal import Decimal
    row = ParsedRow(date=date(2026, 12, 1), description='Synthetic row', amount=Decimal('10.00'),
                    transaction_type='Expense', balance=Decimal('90.00'),
                    raw_description='Synthetic row', payee=None, payee_key=None,
                    external_ref=None, bank='canara')
    parsed = ParseResult(rows=[row])
    monkeypatch.setattr(pdf_import, 'read_statement', lambda *args: StatementRead(parsed, (1,)))
    writes = []
    def save(db, rows, user_id, source):
        writes.append(user_id)
        return dict(imported=1, duplicates=0, merged_with_manual=0, needs_review=0)
    monkeypatch.setattr(pdf_import, 'save_parsed_rows', save)
    def upload(user, token=None, data=b'%PDF-1.7\nsynthetic'):
        fields = {'bank': 'canara'}
        if token is not None:
            fields['ocr_preview_token'] = token
        return api.post('/import/pdf', data=fields, files={'file': ('x.pdf', data, 'application/pdf')},
                        headers=_headers(create_access_token({'sub': str(user)})))
    assert upload(1, data=b'not a pdf').status_code == 400
    assert not writes
    result = upload(1)
    assert result.status_code == 200, result.text
    token = result.json()['ocr_preview_token']
    assert upload(2, token).json()['confirmation_required']
    assert upload(1, '0'*64).json()['confirmation_required']
    assert not writes
    assert upload(1, token).json()['imported'] == 1
    assert writes == [1]


def test_unexpected_errors_do_not_leak_into_logs_or_response(caplog):
    from fastapi import FastAPI
    from fastapi.middleware.cors import CORSMiddleware
    from fastapi.testclient import TestClient
    from app.exceptions.handlers import register_exception_handlers
    app = FastAPI()
    register_exception_handlers(app)
    app.add_middleware(CORSMiddleware, allow_origins=['http://localhost:5173'])
    @app.get('/demo/{value}')
    def fail(value: str):
        raise RuntimeError('secret-narration-and-password')
    with TestClient(app) as client:
        response = client.get('/demo/private-path', headers={'Origin': 'http://localhost:5173'})
    assert response.status_code == 500
    assert response.json() == {'detail': 'An unexpected error occurred.'}
    assert response.headers['access-control-allow-origin'] == 'http://localhost:5173'
    messages = '\n'.join(record.getMessage() for record in caplog.records
                         if record.name == 'app.utils.logger')
    assert 'secret-narration-and-password' not in messages
    assert 'private-path' not in messages
    assert '/demo/{value}' in messages
    assert all(record.exc_info is None for record in caplog.records
               if record.name == 'app.utils.logger')


def test_database_hides_parameters():
    from app.database.connection import engine
    assert engine.hide_parameters is True
