"""Budget logic for the interactive app. No input(), print() or files in this module."""
import re

ID_NUMBER = re.compile(r"^T(\d+)$")


def next_id(existing_ids):
    """Return the id after the highest existing one, e.g. T008 when T007 is the highest.

    Using the highest number (not the number of rows) means the new id never clashes
    with an id still in the file, even with gaps in the ids or rows rejected when loading.
    """
    numbers = [int(match.group(1)) for tx_id in existing_ids
               if (match := ID_NUMBER.match(str(tx_id).strip()))]
    return f"T{max(numbers, default=0) + 1:03d}"


def add_transaction(transactions, tx, reserved_ids=()):
    """Add a transaction; raise ValueError if its id is already used."""
    used = {t.id for t in transactions} | {str(i).strip() for i in reserved_ids}
    if tx.id in used:
        raise ValueError(f"id {tx.id} already exists.")
    transactions.append(tx)


def undo_last(transactions):
    """Remove the last transaction and return it (None if the list is empty)."""
    if len(transactions) == 0:
        return None
    return transactions.pop()
