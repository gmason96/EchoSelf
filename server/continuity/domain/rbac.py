"""Role matrix. One table, no scattered ifs."""

from __future__ import annotations

BUYER = "buyer"
STORYTELLER = "storyteller"
FAMILY = "family"
STAFF = "staff"

# action -> roles allowed (staff implied everywhere except noted)
MATRIX: dict[str, frozenset[str]] = {
    "archive.read": frozenset({BUYER, FAMILY, STORYTELLER}),   # family via grant scope
    "recording.listen": frozenset({BUYER, FAMILY, STORYTELLER}),
    "schedule.manage": frozenset({BUYER}),
    "handoff.manage": frozenset({BUYER}),
    "share.manage": frozenset({BUYER}),
    "export.create": frozenset({BUYER}),          # + custodian in memorial state
    "deletion.request": frozenset({BUYER}),       # custodian-only once memorial
    "bereavement.declare": frozenset({BUYER, FAMILY}),
    "refund.request": frozenset({BUYER}),
    "refund.issue": frozenset(),                   # staff only
    "qa.review": frozenset(),                      # staff only
    "audit.read": frozenset({BUYER}),              # family sees who listened
}


def allowed(action: str, role: str) -> bool:
    if role == STAFF:
        return True
    return role in MATRIX.get(action, frozenset())
