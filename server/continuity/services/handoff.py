"""The warm handoff, productized from kit/SCHEDULING_TEMPLATES.md.

The #1 completion lever: the parent hears about this from their own child
before we ever appear. We DRAFT in the buyer's voice; the buyer sends it
themselves (their thread, their number, their relationship). We never send
this message — that would defeat its entire purpose."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Interview, Person


def draft_for(db: Session, family_id) -> dict[str, str]:
    buyer = db.execute(select(Person).where(
        Person.family_id == family_id, Person.role == "buyer")).scalar_one()
    st = db.execute(select(Person).where(
        Person.family_id == family_id, Person.role == "storyteller")).scalar_one()
    name = st.preferred_name or st.display_name.split()[0]
    wish = (st.wish_asked or "").split(";")[0].strip().rstrip(".").lower()
    wish_line = f" — {wish}, all of it" if wish else ""
    text = (
        f"{name} — your present is a person. I've arranged for someone to call "
        f"you a few times and get your stories down{wish_line} — so we have "
        f"them in your own voice, forever. It's just a phone call, nothing to "
        f"prepare. Please pick up when they call — this is the thing I want most."
    )
    reluctant = ("If they hesitate, say this and nothing more: "
                 "“Do the first one for me. If you hate it, that's the end "
                 "of it.” One call as a favor works; a debate about four "
                 "calls doesn't.")
    email = (
        f"Subject: Your present is a person\n\n"
        f"{name},\n\n{text}\n\nLove,\n{buyer.display_name.split()[0]}"
    )
    return {"sms": text, "email": email, "coaching": reluctant,
            "storyteller_name": name}


def interviews_for(db: Session, family_id) -> list[Interview]:
    return list(db.execute(select(Interview).where(
        Interview.family_id == family_id).order_by(Interview.n)).scalars())
