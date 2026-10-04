import csv
import os
import sys

# Allow imports from app/
sys.path.append(os.path.dirname(os.path.dirname(__file__)))

from app.database.connection import SessionLocal
from app.models.merchant import Merchant


db = SessionLocal()

csv_file = os.path.join(
    os.path.dirname(__file__),
    "..",
    "app",
    "data",
    "merchant_dictionary.csv"
)

with open(csv_file, newline="", encoding="utf-8") as file:

    reader = csv.DictReader(file)

    added = 0
    skipped = 0

    for row in reader:

        exists = db.query(Merchant).filter(
            Merchant.normalized_name == row["normalized_name"]
        ).first()

        if exists:
            skipped += 1
            continue

        merchant = Merchant(
            merchant_name=row["merchant_name"],
            normalized_name=row["normalized_name"],
            category=row["category"],
            subcategory=row["subcategory"],
            country=row["country"],
            state=row["state"]
        )

        db.add(merchant)
        added += 1

    db.commit()

print(f"\nAdded: {added}")
print(f"Skipped: {skipped}")

db.close()