import pytest

from scripts import reset_my_data as reset


@pytest.fixture
def fake(monkeypatch):
    calls = []
    monkeypatch.setattr(reset, "count_rows", lambda db, uid: {"transactions": 85, "by_source": {"PDF": 84, "Manual": 1}, "memory": 3})
    monkeypatch.setattr(reset, "delete_rows", lambda db, uid, mem: calls.append((uid, mem)) or {"transactions": 85, "memory": 3 if mem else 0})
    monkeypatch.setattr(reset, "list_users", lambda db: [(1, "fadi", "f@x.com")])
    return calls


def run(argv, answer="DELETE"):
    lines = []
    code = reset.run(argv, db=object(), ask=lambda prompt: answer, out=lines.append)
    return code, "\n".join(lines)


def test_needs_a_user_id():
    with pytest.raises(SystemExit):
        reset.run([], db=object(), ask=lambda p: "DELETE", out=lambda s: None)


def test_list_shows_users_and_deletes_nothing(fake):
    code, text = run(["--list"])
    assert code == 0 and "f@x.com" in text and fake == []


def test_deletes_transactions_only_by_default(fake):
    code, text = run(["--user-id", "1"])
    assert code == 0
    assert fake == [(1, False)]
    assert "85 transactions" in text and "kept" in text


def test_memory_only_with_the_flag(fake):
    run(["--user-id", "1", "--memory"])
    assert fake == [(1, True)]


@pytest.mark.parametrize("answer", ["", "yes", "delete", "no", "DELETE IT"])
def test_anything_but_the_exact_word_cancels(fake, answer):
    code, text = run(["--user-id", "1", "--memory"], answer=answer)
    assert code == 1 and fake == [] and "Nothing was deleted" in text


def test_nothing_to_delete_does_not_even_ask(monkeypatch):
    monkeypatch.setattr(reset, "count_rows", lambda db, uid: {"transactions": 0, "by_source": {}, "memory": 0})
    asked = []
    code = reset.run(["--user-id", "9"], db=object(), ask=lambda p: asked.append(p) or "DELETE", out=lambda s: None)
    assert code == 0 and asked == []
