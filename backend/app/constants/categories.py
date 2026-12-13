CATEGORIES = [
    "Income", "Food & Dining", "Groceries", "Transportation", "Housing & Rent", "Utilities",
    "Healthcare", "Education", "Shopping", "Entertainment", "EMI & Loans", "Investments & Savings",
    "Personal & Gifts", "Donations & Charity", "Shared expenses", "Transfers", "Cash Withdrawal", "Credit Card Payment",
    "Bank Charges & Fees", "Refunds", "Others",
]

SHARED_EXPENSES = "Shared expenses"

# Money coming IN can only be one of these. To change what an income row may be called,
# edit this list: nothing else needs to change.
INCOME_CATEGORIES = [
    "Income", "Refunds", "Personal & Gifts", SHARED_EXPENSES, "Transfers", "Investments & Savings",
]

# Money going OUT can be anything except the two that only make sense as money in.
INCOME_ONLY = {"Income", "Refunds"}


def categories_for(direction: str) -> list:
    """The categories a transaction of this direction ('Income' / 'Expense') may have."""
    if direction == "Income":
        return list(INCOME_CATEGORIES)
    return [c for c in CATEGORIES if c not in INCOME_ONLY]


def category_allowed(category: str, direction: str) -> bool:
    return category in categories_for(direction)


def check_category_direction(category: str, direction: str) -> None:
    """Raises ValueError if the category does not fit the direction."""
    if category and not category_allowed(category, direction):
        kind = "an income" if direction == "Income" else "an expense"
        raise ValueError(
            f"'{category}' cannot be used on {kind} transaction. "
            f"Allowed: {', '.join(categories_for(direction))}"
        )
