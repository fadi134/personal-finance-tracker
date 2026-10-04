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

print(csv_file)

with open(csv_file, newline="", encoding="utf-8-sig") as file:

    reader = csv.DictReader(file)

    added = 0
    updated = 0

    for row in reader:

        merchant = db.query(Merchant).filter(
            Merchant.normalized_name == row["normalized_name"]
        ).first()

        if merchant:
            # Update existing merchant
            merchant.merchant_name = row["merchant_name"]
            merchant.category = row["category"]
            merchant.subcategory = row["subcategory"]
            merchant.country = row["country"]
            merchant.state = row["state"]
            merchant.aliases = row.get("aliases", "")

            updated += 1

        else:
            # Insert new merchant
            merchant = Merchant(
                merchant_name=row["merchant_name"],
                normalized_name=row["normalized_name"],
                category=row["category"],
                subcategory=row["subcategory"],
                country=row["country"],
                state=row["state"],
                aliases=row.get("aliases", "")
            )
            print(
                row["merchant_name"],
                row["normalized_name"]
            )
            db.add(merchant)
            added += 1

    db.commit()

print(f"\nAdded   : {added}")
print(f"Updated : {updated}")

db.close()