from app.database.connection import SessionLocal
from app.models.transaction import Transaction

db = SessionLocal()

for t in db.query(Transaction).limit(10):
    print(t.description)
    print("Category:", t.category)
    print("-"*40)
    