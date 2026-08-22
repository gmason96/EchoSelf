"""Outbound messages (email/SMS). Real sends are a HARD STOP in this
environment: the real adapter refuses to exist without credentials, and the
fake records every message so tests can assert on exact copy."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from ..config import settings
from ..obs import log


@dataclass
class OutboundMessage:
    channel: str  # email | sms
    to: str
    template: str
    subject: str
    body: str


class NotifyProvider(Protocol):
    def send(self, msg: OutboundMessage) -> None: ...


@dataclass
class FakeNotify:
    """Records messages; never leaves the process."""
    sent: list[OutboundMessage] = field(default_factory=list)

    def send(self, msg: OutboundMessage) -> None:
        self.sent.append(msg)
        log.info("notify.fake", channel=msg.channel, to=msg.to[:6] + "…", template=msg.template)


class TwilioSesNotify:
    """Production adapter. Instantiation without credentials is a hard error —
    misconfiguration must never silently drop messages."""

    def __init__(self) -> None:
        s = settings()
        if not (s.twilio_account_sid and s.twilio_auth_token):
            raise RuntimeError("real notify requires credentials (hard-stopped here)")

    def send(self, msg: OutboundMessage) -> None:  # pragma: no cover - external
        raise NotImplementedError("wire SES/Twilio REST in deployed env")
