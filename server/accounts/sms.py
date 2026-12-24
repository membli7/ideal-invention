"""Development and test delivery only. Never print or log a login message."""

from collections import deque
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
        self.messages: deque[Message] = deque(maxlen=100)

    def send(self, phone: str, code: str) -> None:
        self.messages.append(Message(phone, code))
