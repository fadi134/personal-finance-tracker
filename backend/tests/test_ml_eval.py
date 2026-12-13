import pytest

from app.services.ml_eval_logic import amount_bucket, clean_text, evaluate, load_rows


def correction(i, description, label, direction="Expense", amount=100, predicted="Others", transaction_id=None):
    return {"id": i, "transaction_id": transaction_id or i, "description": description, "amount": amount,
            "direction": direction, "predicted_category": predicted, "new_category": label}


def test_clean_text_keeps_only_the_payee_words():
    assert clean_text("UPI/DR/127297290285/FADI AMAN/CNRB") == "FADI AMAN CNRB"
    assert clean_text("UPI/DR/GRAVIT Y F") == "GRAVIT Y F"


def test_amount_buckets():
    assert [amount_bucket(a) for a in (5, 99.99, 100, 999, 1000, 9999, 10000)] == [
        "amtsmall", "amtsmall", "amtmid", "amtmid", "amtlarge", "amtlarge", "amthuge"]


def test_only_the_latest_correction_per_transaction_is_used():
    newest_first = [
        correction(9, "UPI/DR/SHOP", "Groceries", transaction_id=5),
        correction(3, "UPI/DR/SHOP", "Others", transaction_id=5),
        correction(2, "UPI/DR/OTHER SHOP", "Shopping", transaction_id=6),
    ]
    rows = load_rows(newest_first)
    assert [r["label"] for r in rows] == ["Groceries", "Shopping"]


def test_too_little_data_says_so():
    rows = load_rows([correction(i, f"UPI/DR/SHOP {i}", "Groceries") for i in range(4)])
    assert evaluate(rows)["verdict"].startswith("Too little data")



def test_a_clear_text_signal_is_learned_for_payees_it_has_never_seen():
    pytest.importorskip("sklearn")
    data = []
    for i in range(1, 16):
        data.append(correction(i, f"UPI/DR/FUEL STATION {i}", "Transportation", predicted="Others"))
        data.append(correction(100 + i, f"UPI/DR/SUPER MART {i}", "Groceries", predicted="Others"))
    report = evaluate(load_rows(data))
    assert report["payees"] == 30
    assert report["text_model_on_unseen_payees"] >= 0.9
    assert report["pipeline_accuracy_at_import"] == 0.0
    assert "hint, not evidence" in report["verdict"]            # 30 rows is still too few to trust


def test_a_payee_is_never_in_both_training_and_test():
    pytest.importorskip("sklearn")
    # the same payee 12 times with one label: if it leaked into training the model would be
    # perfect; unseen it has nothing to go on and cannot beat chance on its own name
    data = [correction(i, "UPI/DR/ONLY ONE NAME", "Groceries", transaction_id=i) for i in range(12)]
    data += [correction(100 + i, f"UPI/DR/OTHER {i}", "Shopping") for i in range(12)]
    report = evaluate(load_rows(data))
    assert report["text_model_on_unseen_payees"] < 1.0


def test_an_income_only_category_is_never_suggested_for_an_expense():
    pytest.importorskip("sklearn")
    data = [correction(i, f"UPI/CR/PERSON {i}", "Income", direction="Income") for i in range(10)]
    data += [correction(50 + i, f"UPI/DR/PERSON {i}", "Groceries") for i in range(10)]
    report = evaluate(load_rows(data))
    assert report["text_model_on_unseen_payees"] > 0.5          # direction decides it, and "Income" is masked on expenses
