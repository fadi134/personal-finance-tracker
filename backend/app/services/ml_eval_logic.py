"""Offline test: would a text model have categorized YOUR payees better than the current
pipeline? Nothing here runs during import and nothing here changes a category.

The test is leave-one-payee-out: for every payee, a model is trained on all OTHER payees and
asked about this one. That is the real situation (a payee the model has never seen), so a
payee never appears in both training and test. scikit-learn is imported inside the function,
so the rest of the app does not need it."""
import re
from collections import Counter

from app.constants.categories import categories_for
from app.services.categorization_service import NOISE_TOKENS, normalize_text

MIN_ROWS_TO_TRUST = 300         # below this the numbers are a hint, not evidence
MIN_GAIN = 0.15                 # the model must beat the current pipeline by this much
THRESHOLDS = (0.5, 0.7)


def clean_text(description: str) -> str:
    """Only the part that names the payee: no UPI/DR/CR words, no long reference numbers."""
    tokens = [t for t in normalize_text(description).split() if t not in NOISE_TOKENS and t != "REV"]
    return " ".join(t for t in tokens if not (t.isdigit() and len(t) >= 6))


def amount_bucket(amount) -> str:
    value = float(amount)
    for limit, name in ((100, "amtsmall"), (1000, "amtmid"), (10000, "amtlarge")):
        if value < limit:
            return name
    return "amthuge"


def load_rows(corrections) -> list:
    """Keeps the LATEST correction per transaction (the list is newest first). A row needs a
    description and the category you finally chose."""
    seen, rows = set(), []
    for c in corrections:
        ref = c.get("transaction_id") or ("id", c.get("id"))
        if ref in seen:
            continue
        seen.add(ref)
        rows.append({
            "text": clean_text(c["description"]),
            "payee": re.sub(r"[^a-z0-9]", "", clean_text(c["description"]).lower()) or str(c.get("id")),
            "direction": c["direction"],
            "amount": c["amount"],
            "label": c["new_category"],
            "pipeline": c.get("predicted_category"),
        })
    return rows


def _split(rows, train_idx, test_idx):
    return [rows[i] for i in train_idx], [rows[i] for i in test_idx]


def evaluate(rows) -> dict:
    n = len(rows)
    payees = sorted({r["payee"] for r in rows})
    labels = sorted({r["label"] for r in rows})
    result = {"rows": n, "payees": len(payees), "categories": len(labels)}
    if n < 10 or len(payees) < 5 or len(labels) < 2:
        result["verdict"] = "Too little data to test anything yet."
        return result

    import numpy as np
    from scipy.sparse import csr_matrix, hstack
    from sklearn.feature_extraction.text import TfidfVectorizer
    from app.utils.ml_compat import make_logistic_regression

    predictions = []                                   # (true, ml_label, confidence, majority_label)

    for payee in payees:
        train = [r for r in rows if r["payee"] != payee]
        test = [r for r in rows if r["payee"] == payee]

        word = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), sublinear_tf=True)
        extra = TfidfVectorizer(token_pattern=r"\S+")

        def extras(rs):
            return [f"dir{r['direction'].lower()} {amount_bucket(r['amount'])}" for r in rs]

        X_train = hstack([word.fit_transform([r["text"] for r in train]),
                          extra.fit_transform(extras(train))]).tocsr()
        X_test = hstack([word.transform([r["text"] for r in test]),
                         extra.transform(extras(test))]).tocsr()

        y_train = [r["label"] for r in train]
        majority = Counter(y_train)

        if len(majority) < 2:             # everything else has ONE category: nothing to learn from
            for r in test:
                allowed = set(categories_for(r["direction"]))
                fitting = [c for c, _ in majority.most_common() if c in allowed]
                predictions.append((r["label"], fitting[0] if fitting else None, 0.0, fitting[0] if fitting else None))
            continue

        model = make_logistic_regression(C=5.0, max_iter=2000)
        model.fit(X_train, y_train)
        classes = list(model.classes_)
        probabilities = model.predict_proba(X_test)

        for r, probs in zip(test, probabilities):
            allowed = set(categories_for(r["direction"]))
            masked = np.array([p if c in allowed else 0.0 for c, p in zip(classes, probs)])
            if masked.sum() == 0:                      # nothing the model knows fits this direction
                ml_label, confidence = None, 0.0
            else:
                masked = masked / masked.sum()
                best = int(masked.argmax())
                ml_label, confidence = classes[best], float(masked[best])
            fitting = [(c, k) for c, k in majority.most_common() if c in allowed]
            predictions.append((r["label"], ml_label, confidence, fitting[0][0] if fitting else None))

    correct = lambda pairs: sum(1 for a, b in pairs if a == b)
    ml_acc = correct((t, m) for t, m, _, _ in predictions) / n
    majority_acc = correct((t, g) for t, _, _, g in predictions) / n
    with_pipeline = [r for r in rows if r["pipeline"]]
    pipeline_acc = (sum(1 for r in with_pipeline if r["pipeline"] == r["label"]) / len(with_pipeline)
                    if with_pipeline else None)

    by_threshold = {}
    for limit in THRESHOLDS:
        kept = [(t, m) for t, m, c, _ in predictions if c >= limit]
        by_threshold[f"confidence>={limit}"] = {
            "answered": len(kept),
            "share_of_rows": round(len(kept) / n, 3),
            "accuracy": round(correct(kept) / len(kept), 3) if kept else None,
        }

    result.update({
        "pipeline_accuracy_at_import": None if pipeline_acc is None else round(pipeline_acc, 3),
        "always_guess_the_commonest_category": round(majority_acc, 3),
        "text_model_on_unseen_payees": round(ml_acc, 3),
        "text_model_by_confidence": by_threshold,
        "label_counts": dict(Counter(r["label"] for r in rows).most_common()),
    })

    beats = pipeline_acc is not None and ml_acc >= pipeline_acc + MIN_GAIN and ml_acc > majority_acc
    if n < MIN_ROWS_TO_TRUST:
        result["verdict"] = (
            f"Only {n} labelled rows: treat these numbers as a hint, not evidence "
            f"(about {MIN_ROWS_TO_TRUST} are needed). Run it again as you confirm more."
        )
    elif beats:
        result["verdict"] = "The text model beats the current pipeline on unseen payees: worth adding as a suggestion layer."
    else:
        result["verdict"] = "The text model does not beat the current pipeline by enough: not worth adding yet."
    return result
