import csv
import os
import sys
from app.constants.categories import CATEGORIES
sys.path.append(os.path.dirname(os.path.dirname(__file__)))

from app.database.connection import SessionLocal
from app.models.merchant import Merchant

CSV_PATH = os.path.join(
    os.path.dirname(__file__), "..", "app", "data", "merchant_dictionary.csv"
)

REQUIRED = {"merchant_name", "normalized_name", "category"}


def clean(value):
    return (value or "").strip()


db = SessionLocal()

try:
    # autoflush is off, so track rows in a dict instead of re-querying
    existing = {m.merchant_name: m for m in db.query(Merchant).all()}
    added = updated = skipped = 0

    with open(CSV_PATH, newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)

        missing = REQUIRED - set(reader.fieldnames or [])
        if missing:
            raise SystemExit(f"CSV is missing columns: {sorted(missing)}")

        for row in reader:
            name = clean(row.get("merchant_name"))
            normalized = clean(row.get("normalized_name"))
            category = clean(row.get("category"))

            if not name or not normalized or not category:
                skipped += 1
                continue

            if category not in CATEGORIES:
                unknown[category] = unknown.get(category, 0) + 1

            aliases = ";".join(
                a.strip() for a in clean(row.get("aliases")).split(";") if a.strip()
            )

            values = dict(
                normalized_name=normalized,
                category=category,
                subcategory=clean(row.get("subcategory")) or None,
                country=clean(row.get("country")) or "India",
                state=clean(row.get("state")) or "Kerala",
                aliases=aliases or None,
            )

            merchant = existing.get(name)

            if merchant:
                for key, value in values.items():
                    setattr(merchant, key, value)
                updated += 1
            else:
                merchant = Merchant(merchant_name=name, **values)
                db.add(merchant)
                existing[name] = merchant
                added += 1

    db.commit()

    print(f"Added: {added}  Updated: {updated}  Skipped (bad rows): {skipped}")
    if unknown:
                    print("Categories not in CATEGORIES:", unknown)
finally:
    db.close()