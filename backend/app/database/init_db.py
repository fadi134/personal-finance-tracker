from app.database.connection import engine
from app.database.base import Base
from app.models import merchant
from app.models.user import User
# Import all models here
from app.models.transaction import Transaction


def create_tables():
    Base.metadata.create_all(bind=engine)

create_tables()