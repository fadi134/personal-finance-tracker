import os
import sys

sys.path.append(os.path.dirname(os.path.dirname(__file__)))

from app.database.connection import engine
from app.models.merchant import Merchant

print("Dropping merchant_dictionary table...")
Merchant.__table__.drop(bind=engine, checkfirst=True)

print("Creating merchant_dictionary table...")
Merchant.__table__.create(bind=engine)

print("Done!")