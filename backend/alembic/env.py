from logging.config import fileConfig

from alembic import context

from app.database.base import Base
from app.database.connection import engine, DATABASE_URL

# import every model so Base.metadata knows about all tables
import app.models.user
import app.models.transaction
import app.models.merchant
import app.models.merchant_memory
from app.models.category_correction import CategoryCorrection

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline():
    context.configure(
        url=DATABASE_URL,
        target_metadata=target_metadata,
        literal_binds=True,
        render_as_batch=True,   # SQLite can't ALTER most things directly
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online():
    with engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            render_as_batch=True,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()