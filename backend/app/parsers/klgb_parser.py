import re
from datetime import datetime
from app.schemas.transaction import TransactionCreate

DATE_PATTERN = r"^\d{2}-\d{2}-\d{4}"


def parse_klgb_statement(text):

    lines = [
        line.strip()
        for line in text.splitlines()
        if line.strip()
    ]

    transactions = []

    i = 0

    while i < len(lines):

        if re.match(DATE_PATTERN, lines[i]):

            block = [lines[i]]
            i += 1

            while (
                i < len(lines)
                and not re.match(DATE_PATTERN, lines[i])
            ):
                block.append(lines[i])
                i += 1

            transaction = parse_block(block)

            if transaction:
                transactions.append(transaction)

        else:
            i += 1
    print("Transactions parsed:", len(transactions))
    return transactions

def parse_block(block):
    print("BLOCK:")
    for line in block:
       print(line)
    print("----------------")

    try:

        first = block[0]

        date = datetime.strptime(
            first[:10],
            "%d-%m-%Y"
        ).date()

        description = " ".join(block)

        if "/Cr/" in description:
            transaction_type = "Income"
        else:
            transaction_type = "Expense"

        amount = None

        for line in reversed(block):

            numbers = re.findall(
                r"\d+(?:,\d{3})*\.\d{2}",
                line
            )

            if len(numbers) >= 2:

                amount = float(
                    numbers[0].replace(",", "")
                )

                break

        if amount is None:
            return None

        return TransactionCreate(
            date=date,
            description=description,
            amount=amount,
            transaction_type=transaction_type,
            category=None,
            source="PDF",
        )

    except Exception as e:
        import traceback
        traceback.print_exc()
        return None