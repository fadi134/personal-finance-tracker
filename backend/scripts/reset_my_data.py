"""Deletes ONE user's transactions (and, if you ask, that user's merchant memory).

Run from the backend folder:

    python -m scripts.reset_my_data --list                      # who is in the database
    python -m scripts.reset_my_data --user-id 1                 # transactions only
    python -m scripts.reset_my_data --user-id 1 --memory        # transactions + remembered payees

It shows what it found and waits for you to type DELETE. It never touches the user account,
other users, or the merchant dictionary.
"""
import argparse
import sys

CONFIRM_WORD = "DELETE"


def list_users(db):
    from app.models.user import User

    return [
        (u.id, getattr(u, "username", None), getattr(u, "email", None))
        for u in db.query(User).order_by(User.id).all()
    ]


def count_rows(db, user_id: int) -> dict:
    from sqlalchemy import func

    from app.models.merchant_memory import MerchantMemory
    from app.models.transaction import Transaction

    rows = (
        db.query(Transaction.source, func.count(Transaction.id))
        .filter(Transaction.user_id == user_id)
        .group_by(Transaction.source)
        .all()
    )
    by_source = {(source or "unknown"): count for source, count in rows}
    memory = db.query(MerchantMemory).filter(MerchantMemory.user_id == user_id).count()
    return {"transactions": sum(by_source.values()), "by_source": by_source, "memory": memory}


def delete_rows(db, user_id: int, include_memory: bool) -> dict:
    from app.models.merchant_memory import MerchantMemory
    from app.models.transaction import Transaction

    try:
        transactions = (
            db.query(Transaction).filter(Transaction.user_id == user_id).delete(synchronize_session=False)
        )
        memory = 0
        if include_memory:
            memory = (
                db.query(MerchantMemory)
                .filter(MerchantMemory.user_id == user_id)
                .delete(synchronize_session=False)
            )
        db.commit()
    except Exception:
        db.rollback()
        raise
    return {"transactions": transactions, "memory": memory}


def run(argv, db, ask=input, out=print) -> int:
    parser = argparse.ArgumentParser(prog="python -m scripts.reset_my_data", description=__doc__.split("\n")[0])
    parser.add_argument("--list", action="store_true", help="show the users in the database and stop")
    parser.add_argument("--user-id", type=int, help="whose transactions to delete")
    parser.add_argument("--memory", action="store_true", help="also delete this user's remembered payees")
    args = parser.parse_args(argv)

    if args.list:
        for user_id, username, email in list_users(db):
            out(f"  id={user_id}  {username or ''}  {email or ''}")
        return 0

    if args.user_id is None:
        parser.error("give --user-id (use --list to see the ids)")

    found = count_rows(db, args.user_id)
    to_delete_memory = args.memory and found["memory"] > 0

    if found["transactions"] == 0 and not to_delete_memory:
        out(f"Nothing to delete for user {args.user_id}.")
        return 0

    out(f"User {args.user_id} has {found['transactions']} transactions: {found['by_source']}")
    out(f"Remembered payees: {found['memory']}" + ("  (will be deleted)" if args.memory else "  (kept; add --memory to delete)"))
    out("The user account, other users and the merchant dictionary are not touched.")

    if ask(f"Type {CONFIRM_WORD} to continue: ").strip() != CONFIRM_WORD:
        out("Cancelled. Nothing was deleted.")
        return 1

    done = delete_rows(db, args.user_id, args.memory)
    out(f"Deleted {done['transactions']} transactions and {done['memory']} remembered payees.")
    return 0


def main(argv=None):
    from app.database.connection import get_db

    generator = get_db()
    db = next(generator)
    try:
        code = run(argv, db)
    finally:
        generator.close()
    sys.exit(code)


if __name__ == "__main__":
    main()
