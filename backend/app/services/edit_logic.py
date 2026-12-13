"""What the edit form needs: the editable fields of a transaction, exactly as PUT accepts them."""

EDITABLE_FIELDS = ("date", "description", "amount", "transaction_type", "category", "source", "notes")


def editable_fields(t) -> dict:
    """The current values of every field PUT /transactions/{id} can change, in the shape its
    body takes. Copy it, change what you want, send it back; fields you delete from the body
    stay as they are."""
    return {name: getattr(t, name, None) for name in EDITABLE_FIELDS}
