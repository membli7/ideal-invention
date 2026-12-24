"""Development and test delivery only. Never print or log a login message."""

from dataclasses import dataclass
from typing import Protocol


class SmsDeliveryError(Exception):
    """Adapters must translate delivery failures without sensitive details."""


class SmsProvider(Protocol):
    def send(self, phone: str, code: str) -> None: ...


@dataclass(frozen=True, repr=False)
class Message:
    phone: str
    code: str


class MemorySmsProvider:
    def __init__(self) -> None:
        self.messages: list[Message] = []

    def send(self, phone: str, code: str) -> None:
        self.messages.append(Message(phone, code))
