"""Release regressions: signed-token compatibility, ML configuration, fresh setup."""
import base64
import hashlib
import hmac
import json
import time
from pathlib import Path

import pytest


def test_legacy_hs256_wire_format(monkeypatch):
    monkeypatch.setenv('SECRET_KEY', 'release-test-secret-key-at-least-32-bytes')
    import jwt
    from app.utils import jwt as auth
    key = 'release-test-secret-key-at-least-32-bytes'
    monkeypatch.setattr(auth, 'SECRET_KEY', key)
    def b64(data):
        return base64.urlsafe_b64encode(data).rstrip(b'=')
    def encode(header, claims):
        body = b'.'.join(b64(json.dumps(value).encode()) for value in (header, claims))
        return (body + b'.' + b64(hmac.new(key.encode(), body, hashlib.sha256).digest())).decode()
    claims = {'sub': '42', 'exp': int(time.time()) + 600}
    legacy = encode({'alg': 'HS256', 'typ': 'JWT'}, claims)
    assert auth.decode_access_token(legacy) == 42
    assert jwt.decode(auth.create_access_token({'sub': '42'}), key, algorithms=['HS256'])['sub'] == '42'
    for token in [encode({'alg': 'none'}, claims), encode({'alg': 'HS256'}, {'sub': '42'}),
                  encode({'alg': 'HS256'}, {'sub': '42', 'exp': str(claims['exp'])})]:
        with pytest.raises(jwt.InvalidTokenError):
            auth.decode_access_token(token)


@pytest.mark.parametrize('new_api', [False, True])
def test_logistic_regularization_api(monkeypatch, new_api):
    import sklearn.linear_model as lm
    from app.utils.ml_compat import make_logistic_regression
    class Old:
        def __init__(self, *, C=1, **kwargs):
            self.penalty_strength = 1/C
            self.kwargs = kwargs
    class New:
        def __init__(self, *, alpha=1, **kwargs):
            self.penalty_strength = alpha
            self.kwargs = kwargs
    monkeypatch.setattr(lm, 'LogisticRegression', New if new_api else Old)
    model = make_logistic_regression(C=5, max_iter=1000, class_weight='balanced')
    assert model.penalty_strength == pytest.approx(.2)
    assert model.kwargs == {'max_iter': 1000, 'class_weight': 'balanced'}


def test_new_database_initialized_and_existing_preserved(tmp_path):
    from alembic.config import Config
    from alembic.script import ScriptDirectory
    from sqlalchemy import create_engine, inspect, text
    from app.database.base import Base
    from scripts.init_database import initialize, ROOT
    target = tmp_path / 'finance.db'
    initialize(target)
    engine = create_engine(f'sqlite:///{target.as_posix()}')
    try:
        assert set(inspect(engine).get_table_names()) == set(Base.metadata.tables) | {'alembic_version'}
        config = Config(str(ROOT / 'alembic.ini'))
        config.set_main_option('script_location', str(ROOT / 'alembic'))
        with engine.connect() as conn:
            assert conn.execute(text('SELECT version_num FROM alembic_version')).scalar_one() == ScriptDirectory.from_config(config).get_current_head()
    finally:
        engine.dispose()
    before = target.read_bytes()
    with pytest.raises(FileExistsError):
        initialize(target)
    assert target.read_bytes() == before
