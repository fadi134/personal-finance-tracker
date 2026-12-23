"""Print a local transaction/category spot check; not an automated test."""


def main():
    from app.database.connection import SessionLocal
    from app.models.transaction import Transaction

    with SessionLocal() as db:
        for transaction in db.query(Transaction).limit(10):
            print(transaction.description)
            print('Category:', transaction.category)
            print('-' * 40)


if __name__ == '__main__':
    main()
