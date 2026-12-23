"""Validation for statement values at the ledger's Numeric(p, 2) boundary."""
from decimal import Decimal, InvalidOperation


class InvalidStatementMoney(ValueError):
    """A parsed amount cannot be stored exactly in the transaction schema."""


def validate_statement_money(value, *, max_digits: int, positive: bool = False) -> Decimal:
    label = 'Amount' if positive else 'Balance'
    try:
        number = Decimal(str(value))
        if not number.is_finite():
            raise InvalidStatementMoney(f'{label} must be finite.')
        if positive and number <= 0:
            raise InvalidStatementMoney('Amount must be greater than zero.')
        if abs(number) >= Decimal(10) ** (max_digits - 2):
            raise InvalidStatementMoney(f'{label} exceeds the supported monetary range.')
        if number != number.quantize(Decimal('0.01')):
            raise InvalidStatementMoney(f'{label} must have at most two decimal places.')
        return number
    except (InvalidOperation, TypeError) as exc:
        raise InvalidStatementMoney(f'{label} is not a valid monetary value.') from exc
