"""Validate the arithmetic of a journal before any shop-scoped posting."""

from dataclasses import dataclass
from uuid import UUID


def _valid_cents(value: int) -> bool:
    return type(value) is int and 0 <= value < 2**63


@dataclass(frozen=True, slots=True)
class Entry:
    account_id: UUID
    debit_cents: int = 0
    credit_cents: int = 0

    def __post_init__(self) -> None:
        if (
            not isinstance(self.account_id, UUID)
            or not _valid_cents(self.debit_cents)
            or not _valid_cents(self.credit_cents)
            or (self.debit_cents > 0) == (self.credit_cents > 0)
        ):
            raise ValueError


@dataclass(frozen=True, slots=True)
class Journal:
    entries: tuple[Entry, ...]

    def __post_init__(self) -> None:
        if (
            not isinstance(self.entries, tuple)
            or len(self.entries) < 2
            or not all(isinstance(line, Entry) for line in self.entries)
        ):
            raise ValueError
        balance = 0
        accounts = set()
        for line in self.entries:
            accounts.add(line.account_id)
            balance += line.debit_cents - line.credit_cents
        if balance or len(accounts) < 2:
            raise ValueError

    def inverse(self) -> "Journal":
        """Preserve each original allocation. Posting must link and deduplicate."""
        return Journal(
            tuple(
                Entry(line.account_id, line.credit_cents, line.debit_cents)
                for line in self.entries
            )
        )
