"""The domain model: the Transaction class and the allowed values shared by every module."""
import math

FIELDS = ["id", "date", "kind", "category", "amount", "currency"]
KINDS = ["expense", "income"]
CATEGORIES = ["food", "transport", "housing", "leisure", "salary", "other"]
CURRENCIES = ["EUR", "USD", "GBP"]


class Transaction:
    """One money movement. An invalid Transaction can never be created."""

    def __init__(self, id, date, kind, category, amount, currency):
        # Validate BEFORE storing anything (Session 8: __init__ protects the object)
        if kind not in KINDS:
            raise ValueError("kind must be expense or income.")
        if category not in CATEGORIES:
            raise ValueError("unknown category '" + category + "'.")
        if not math.isfinite(amount) or amount <= 0:
            raise ValueError("amount must be a finite number > 0.")
        if currency not in CURRENCIES:
            raise ValueError("currency must be one of " + ", ".join(CURRENCIES) + ".")
        self.id = id
        self.date = date
        self.kind = kind
        self.category = category
        self.amount = amount
        self.currency = currency

    def signed_amount(self):
        """Income is positive, an expense is negative."""
        if self.kind == "income":
            return self.amount
        return -self.amount

    def to_dict(self):
        """Return the transaction as a dictionary of text values (used to save it to the CSV)."""
        return {
            "id": self.id,
            "date": self.date,
            "kind": self.kind,
            "category": self.category,
            "amount": f"{self.amount:.2f}",
            "currency": self.currency,
        }
