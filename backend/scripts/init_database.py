"""Initialize a NEW local database at the current ORM schema, then stamp Alembic.

Never run this as a repair or migration tool for an existing database.
"""
from pathlib import Path
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine
from sqlalchemy.engine import URL
from app.database.base import Base
import app.models  # registers ORM tables
import app.models.merchant_memory  # not imported by app.models.__init__

ROOT = Path(__file__).resolve().parents[1]


def initialize(path: Path):
    path = Path(path).resolve()
    # Exclusive creation: even an empty existing file must never be stamped here.
    with path.open('xb'):
        pass
    engine = create_engine(URL.create('sqlite', database=str(path)))
    try:
        config = Config(str(ROOT / 'alembic.ini'))
        config.set_main_option('script_location', str(ROOT / 'alembic'))
        with engine.begin() as connection:
            Base.metadata.create_all(connection)
            MigrationContext.configure(connection).stamp(ScriptDirectory.from_config(config), 'head')
    finally:
        engine.dispose()


def main():
    path = ROOT / 'finance.db'
    try:
        initialize(path)
    except FileExistsError:
        raise SystemExit('Existing finance.db preserved; initialization refused.')
    print('Created new finance.db at the current schema revision.')


if __name__ == '__main__':
    main()
