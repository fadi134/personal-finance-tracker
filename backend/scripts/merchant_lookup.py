"""Manual merchant dictionary lookup diagnostic; run from backend as a module."""

SAMPLES = (
    'SWIGY LIMITED', 'PHONPE', 'GOOGLEPAY', 'NETFLIX INDIA',
    'AMZN PAY IND', 'UBR TRIP', 'MARGN FREE',
)


def main():
    from app.database.connection import SessionLocal
    from app.services.merchant_service import lookup_merchant

    with SessionLocal() as db:
        for description in SAMPLES:
            result = lookup_merchant(description, db)
            print('=' * 50)
            print(description)
            if result:
                print('Merchant :', result.merchant_name)
                print('Category :', result.category)
                print('Subcategory :', result.subcategory)
            else:
                print('NOT FOUND')


if __name__ == '__main__':
    main()
