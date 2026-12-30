"""Owner opening balances. A correction follows an exact, recorded inverse."""

from uuid import UUID

from django.db import IntegrityError, transaction
from psycopg.errors import UniqueViolation

from accounts.models import User
from shops.creation import RequestConflict
from shops.models import Membership
from shops.permissions import Action
from shops.scope import ShopNotVisible, shop_scope

from .accounts import account_for
from .journal import Entry, Journal
from .models import JournalRecord, Kind, LedgerEntry

OPENING_KINDS = frozenset({Kind.CASH, Kind.BANK, Kind.MPESA, Kind.AGENT_FLOAT})


def _key(value: UUID) -> None:
    if not isinstance(value, UUID) or value.version != 4:
        raise ValueError


def _previous(actor: Membership, key: UUID, event: str) -> JournalRecord:
    _key(key)
    row = JournalRecord.objects.filter(shop_id=actor.shop_id, pk=key).first()
    if row is None:
        raise ShopNotVisible
    if row.event != event:
        raise RequestConflict
    return row


def _lines(shop_id: UUID, key: UUID) -> Journal:
    rows = LedgerEntry.objects.filter(shop_id=shop_id, journal_id=key).order_by(
        "position"
    )
    return Journal(
        tuple(Entry(row.account_id, row.debit_cents, row.credit_cents) for row in rows)
    )


def _write(
    actor: Membership,
    key: UUID,
    source_id: UUID,
    event: str,
    prior: UUID | None,
    journal: Journal,
) -> UUID:
    shop = actor.shop_id
    try:
        with transaction.atomic():
            JournalRecord.objects.create(
                id=key,
                actor=actor,
                shop_id=shop,
                event=event,
                source_id=source_id,
                previous_id=prior,
                line_count=len(journal.entries),
            )
    except IntegrityError as exc:
        if not isinstance(exc.__cause__, UniqueViolation):
            raise
        # Only a byte-equivalent business request can reuse a journal ID.
        same = JournalRecord.objects.filter(
            shop_id=shop,
            pk=key,
            actor=actor,
            source_id=source_id,
            event=event,
            previous_id=prior,
        ).exists()
        if not same or _lines(shop, key) != journal:
            raise RequestConflict from None
        return key
    LedgerEntry.objects.bulk_create(
        [
            LedgerEntry(
                shop_id=shop,
                journal_id=key,
                account_id=line.account_id,
                position=pos,
                debit_cents=line.debit_cents,
                credit_cents=line.credit_cents,
            )
            for pos, line in enumerate(journal.entries, 1)
        ]
    )
    return key


def open_balance(
    user: User,
    shop_id: UUID,
    key: UUID,
    kind: Kind,
    cents: int,
    *,
    after_reversal: UUID | None = None,
) -> UUID:
    _key(key)
    if (
        not isinstance(kind, Kind)
        or kind not in OPENING_KINDS
        or type(cents) is not int
        or not 0 < abs(cents) < 2**63
    ):
        raise ValueError
    with shop_scope(user, shop_id, Action.MANAGE_LEDGER) as actor:
        account = account_for(actor, kind)
        if after_reversal is not None:
            previous = _previous(actor, after_reversal, "reversal")
            if previous.source_id != account:
                raise RequestConflict
        capital = account_for(actor, Kind.CAPITAL)
        amount = abs(cents)
        journal = Journal((Entry(account, amount), Entry(capital, 0, amount)))
        return _write(
            actor,
            key,
            account,
            "opening",
            after_reversal,
            journal if cents > 0 else journal.inverse(),
        )


def reverse_opening(user: User, shop_id: UUID, key: UUID, original_id: UUID) -> UUID:
    _key(key)
    with shop_scope(user, shop_id, Action.MANAGE_LEDGER) as actor:
        original = _previous(actor, original_id, "opening")
        return _write(
            actor,
            key,
            original.source_id,
            "reversal",
            original_id,
            _lines(shop_id, original_id).inverse(),
        )
