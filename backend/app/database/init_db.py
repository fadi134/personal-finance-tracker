from app.database.connection import engine
from app.database.base import Base
from app.models import merchant
from app.models.user import User
# Import all models here
from app.models.transaction import Transaction
from app.models.merchant_memory import MerchantMemory


def create_tables():
    Base.metadata.create_all(bind=engine)

