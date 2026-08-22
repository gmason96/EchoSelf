from .archive import Artifact, DeletionRequest, MemorialRecord, Story
from .base import Base
from .commerce import (
    CustodySubscription,
    FunnelEvent,
    Order,
    Refund,
    WebhookEvent,
)
from .pipeline import Call, ConsentEvent, Recording, Redaction, Transcript
from .scheduling import Interview, InterviewTransition, Reminder
from .tenancy import AuditLog, Family, MagicLink, Person, ShareGrant, Staff

__all__ = [
    "Artifact", "AuditLog", "Base", "Call", "ConsentEvent", "CustodySubscription",
    "DeletionRequest", "Family", "FunnelEvent", "Interview", "InterviewTransition",
    "MagicLink", "MemorialRecord", "Order", "Person", "Recording", "Redaction",
    "Refund", "Reminder", "ShareGrant", "Staff", "Story", "Transcript", "WebhookEvent",
]

# Tables that are tenant-scoped (carry family_id + RLS). Kept as an explicit
# list so the RLS migration and the deletion sweep can never silently miss a
# new table: a unit test asserts this list == tables-with-family_id.
TENANT_TABLES: tuple[str, ...] = (
    "people", "magic_links", "share_grants", "orders", "refunds",
    "custody_subscriptions", "interviews", "interview_transitions", "reminders",
    "calls", "consent_events", "recordings", "transcripts", "redactions",
    "stories", "artifacts", "memorial_records", "deletion_requests", "audit_log",
)

# Child-first order for the deletion sweep (FK-safe). Must contain exactly
# the TENANT_TABLES — asserted by test_tenant_tables_list_is_complete.
SWEEP_ORDER: tuple[str, ...] = (
    "audit_log", "memorial_records", "artifacts", "stories", "redactions",
    "transcripts", "recordings", "consent_events", "calls", "reminders",
    "interview_transitions", "interviews", "share_grants",
    "custody_subscriptions", "refunds", "orders", "magic_links",
    "deletion_requests", "people",
)
