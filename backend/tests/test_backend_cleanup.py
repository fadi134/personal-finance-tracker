import importlib

import pytest

from app.database import connection


@pytest.mark.parametrize('module_name', ['scripts.merchant_lookup', 'scripts.check_merchants'])
def test_diagnostic_import_does_not_access_database(module_name, monkeypatch, capsys):
    def forbidden(*args, **kwargs):
        pytest.fail('Diagnostic must not open a database session when imported')

    monkeypatch.setattr(connection, 'SessionLocal', forbidden)
    module = importlib.import_module(module_name)
    importlib.reload(module)
    assert callable(module.main)
    assert capsys.readouterr().out == ''
