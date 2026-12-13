"""Would a text model categorize your payees better than the current pipeline?

    python -m scripts.evaluate_ml --user-id 1
    python -m scripts.evaluate_ml --from-json corrections.json      # the saved GET /transactions/corrections

Read-only: it changes nothing. Needs scikit-learn (pip install scikit-learn)."""
import argparse
import json
import sys

from app.services.ml_eval_logic import evaluate, load_rows


def corrections_from_db(user_id: int) -> list:
    from app.database.connection import get_db
    from app.services.correction_service import get_corrections

    db = next(get_db())
    try:
        return [
            {
                "id": c.id, "transaction_id": c.transaction_id, "description": c.description,
                "amount": float(c.amount), "direction": c.direction,
                "predicted_category": c.predicted_category, "new_category": c.new_category,
            }
            for c in get_corrections(db, user_id, limit=100000)
        ]
    finally:
        db.close()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--user-id", type=int)
    parser.add_argument("--from-json")
    args = parser.parse_args(argv)

    if args.from_json:
        with open(args.from_json, encoding="utf-8") as f:
            corrections = json.load(f)
    elif args.user_id:
        corrections = corrections_from_db(args.user_id)
    else:
        parser.error("give --user-id N or --from-json FILE")

    try:
        report = evaluate(load_rows(corrections))
    except ImportError:
        print("scikit-learn is missing. Run: pip install scikit-learn")
        return 1

    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
