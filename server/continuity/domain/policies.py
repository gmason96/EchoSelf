"""Published promises as executable code.

The landing page's words are the spec; DATA_PROMISE.md maps each promise to
the code here (and its tests). Change the page → change this file → change
the tests, or CI's promise map check fails.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

PACKAGE_SESSIONS = 4
PRICE_CENTS = 14900
DELETION_UNDO_DAYS = 7  # "gone means gone, within seven days"


@dataclass(frozen=True)
class RefundDecision:
    amount_cents: int
    basis: str  # "pre_session_2_full" | "per_session" | "none"


def refund_decision(order_amount_cents: int, completed_sessions: int,
                    already_refunded_cents: int = 0) -> RefundDecision:
    """“Full refund any time before the second call … after that, any unused
    sessions are refunded in full on request.” Per-session amounts round UP
    in the family's favor (kit/CALL_LOGISTICS.md: $37.25 → $38)."""
    if completed_sessions < 0 or order_amount_cents <= 0:
        raise ValueError("invalid refund inputs")
    if completed_sessions >= PACKAGE_SESSIONS:
        return RefundDecision(0, "none")
    if completed_sessions < 2:
        return RefundDecision(order_amount_cents - already_refunded_cents,
                              "pre_session_2_full")
    per_session = math.ceil(order_amount_cents / PACKAGE_SESSIONS / 100) * 100
    remaining = PACKAGE_SESSIONS - completed_sessions
    amount = min(per_session * remaining,
                 order_amount_cents - already_refunded_cents)
    return RefundDecision(max(amount, 0), "per_session")


# Export is never gated: no policy function exists that can deny an export to
# an authorized family member. This absence is intentional and DATA_PROMISE.md
# points at it. Custody-subscription status may gate NEW capture, never access.
EXPORT_ALWAYS_ALLOWED = True
