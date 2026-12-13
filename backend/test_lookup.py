from app.database.connection import SessionLocal
from app.services.merchant_service import lookup_merchant
import app.models.user
import app.models.transaction
import app.models.merchant
db = SessionLocal()

tests = [

    "SWIGY LIMITED",

    "PHONPE",

    "GOOGLEPAY",

    "NETFLIX INDIA",

    "AMZN PAY IND",

    "UBR TRIP",

    "MARGN FREE"

]

for transaction in tests:

    result = lookup_merchant(transaction, db)

    print("=" * 50)
    print(transaction)

    if result:

        print("Merchant :", result.merchant_name)
        print("Category :", result.category)
        print("Subcategory :", result.subcategory)

    else:

        print("NOT FOUND")

db.close()