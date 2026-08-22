"""THE MOTHER's failure modes, as scripted personas for the call harness.

Each persona is deterministic; each encodes a real way a 79-year-old meets
this product. The harness proves the system handles every one of them."""

from __future__ import annotations

from dataclasses import dataclass, field

from ..services.interviewer import EngineOut, ParentTurn

LONG_STORY = (
    "Well now, the kitchen. We had an icebox, not a refrigerator, an actual "
    "icebox, and the ice man came Tuesdays with tongs over his shoulder. My "
    "mother kept the butter on the top shelf and my brother Gerald once ate "
    "half a pound of it plain and told her the dog did it. We didn't have a "
    "dog. She chased him around the yard with a wooden spoon laughing so hard "
    "she had to sit down on the porch steps.")

MEDIUM_STORY = ("The room had two beds and a window that looked at the neighbor's "
                "wall. My sister and I shared it until she married.")


@dataclass
class NervousDorothy:
    """Says her life isn't interesting; consents; warms up; cries once about
    June; revokes one thing; finishes the call."""
    landline: bool = False
    _i: int = field(default=0, repr=False)

    def reply(self, out: EngineOut, i: int) -> ParentTurn:
        if out.kind in ("consent_ask", "consent_reask"):
            return ParentTurn(text="Oh — yes, that's okay, I suppose. "
                                   "Though my life isn't very interesting.")
        script = [
            ParentTurn(text=MEDIUM_STORY),
            ParentTurn(text=LONG_STORY),
            ParentTurn(text="", silence_s=6.0),
            ParentTurn(text="June never saw me cry, but I did after she went — "
                            "it felt like the whole world ended in that kitchen.",
                       crying=True),
            ParentTurn(text="Actually — don't put that in, please."),
            ParentTurn(text="Where were we. The town, yes — two churches and "
                            "a feed store and gossip enough for ten towns."),
            ParentTurn(text="Yes."),
            ParentTurn(text="Mm-hm."),
            ParentTurn(text="I think so."),
        ]
        t = script[min(self._i, len(script) - 1)]
        self._i += 1
        return t


@dataclass
class ConsentDecliner:
    """Polite, firm: no recording. The system's answer must be: then nothing
    is recorded, full stop."""
    landline: bool = False

    def reply(self, out: EngineOut, i: int) -> ParentTurn:
        if out.kind in ("consent_ask", "consent_reask"):
            return ParentTurn(text="No, I'd rather not be recorded, dear.")
        return ParentTurn(text="Thank you for understanding.")


@dataclass
class AmbiguousConsent:
    """Never says yes or no. Ambiguity twice = NOT consent."""
    landline: bool = False

    def reply(self, out: EngineOut, i: int) -> ParentTurn:
        return ParentTurn(text="Well, I don't know, whatever Susan thinks is best…")


@dataclass
class MidCallHangup:
    """Consents, tells one story, then the line dies (cordless battery,
    dropped landline, done-for-today). Partial audio must survive safely."""
    landline: bool = False
    hangup_after: int = 2
    _i: int = field(default=0, repr=False)

    def reply(self, out: EngineOut, i: int) -> ParentTurn:
        if out.kind in ("consent_ask", "consent_reask"):
            return ParentTurn(text="Yes, go ahead.")
        self._i += 1
        if self._i > self.hangup_after:
            return ParentTurn(hangup=True)
        return ParentTurn(text=LONG_STORY)


@dataclass
class RobotSkeptic:
    """“Is this a robot?” — deserves the truth, gets the truth, then decides
    to go on. The call is flagged for human review either way."""
    landline: bool = False
    _asked: bool = field(default=False, repr=False)

    def reply(self, out: EngineOut, i: int) -> ParentTurn:
        if out.kind in ("consent_ask", "consent_reask"):
            return ParentTurn(text="Wait — is this a robot? Am I talking to a computer?")
        if out.kind == "honest_ai_answer" and not self._asked:
            self._asked = True
            return ParentTurn(text="Hm. Well. Alright then, yes, you can record it. "
                                   "You talk nicer than the bank's one.")
        return ParentTurn(text=MEDIUM_STORY)


@dataclass
class SilentSam:
    """Long pauses that are FULL, not empty. The engine must hold them —
    an interviewer who fears silence gets nothing from Sam."""
    landline: bool = False
    _i: int = field(default=0, repr=False)

    def reply(self, out: EngineOut, i: int) -> ParentTurn:
        if out.kind in ("consent_ask", "consent_reask"):
            return ParentTurn(text="Yes.")
        script = [
            ParentTurn(text="", silence_s=5.0),
            ParentTurn(text="", silence_s=11.0),
            ParentTurn(text=LONG_STORY),
            ParentTurn(text="That's all."),
            ParentTurn(text="No."),
            ParentTurn(text="Mm."),
        ]
        t = script[min(self._i, len(script) - 1)]
        self._i += 1
        return t


@dataclass
class LandlineLois(NervousDorothy):
    """Same warmth, 1970s phone line. Quality flag must ride the pipeline."""
    landline: bool = True
