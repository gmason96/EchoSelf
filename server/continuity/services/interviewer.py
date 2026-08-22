"""The interviewer engine — INTERVIEWER_GUIDE.md as executable behavior.

Deterministic and rule-based: the guide's craft (arc, silence tolerance,
follow-up ladders, abandon-script triggers, verbatim consent) is encoded so
the call-sim harness can PROVE the behavior, not vibe about it. The voice
layer (Twilio media streams + LLM turn generation) plugs in above this state
machine later; the rules here are the contract it must keep.
"""

from __future__ import annotations

from dataclasses import dataclass, field

# ── engine I/O ──────────────────────────────────────────────────────────


@dataclass
class ParentTurn:
    text: str = ""
    silence_s: float = 0.0
    crying: bool = False
    hangup: bool = False


@dataclass
class EngineOut:
    text: str
    kind: str    # intro|consent_ask|consent_reask|question|followup|hold|comfort|
    #              honest_ai_answer|close|end_no_consent
    chapter: str | None = None
    rung: str | None = None  # detail|feeling|meaning


@dataclass
class ConsentRecord:
    granted: bool
    reply_text: str
    at_s: float


@dataclass
class Revocation:
    start_s: float
    end_s: float
    about: str


# ── the guide, as data ──────────────────────────────────────────────────

ARCS: dict[int, tuple[str, list[str]]] = {
    1: ("life_map", [
        "Where did you wake up when you were eight years old? Describe the room.",
        "What did your mother's kitchen smell like on a Sunday?",
        "Tell me about the town — what was just outside the front door?",
        "Who was at your dinner table growing up?",
        "Walk me through your whole life in five minutes — then you moved where, and then?",
    ]),
    2: ("turning_points", [
        "Tell me about the day you left home.",
        "How did you meet your husband — what were you wearing, who spoke first?",
        "What was the hardest year, and how did it start?",
        "Was there a decision you almost made differently?",
    ]),
    3: ("people_places", [
        "Who was your best friend when you were twenty? Tell me one time that proves it.",
        "What would your mother say about you, if I could ask her?",
        "Which house did you love most, and what did Sunday smell like there?",
        "What did you and he argue about for forty years?",
    ]),
    4: ("messages_forward", [
        "This last one is for the people who'll listen in fifty years. What do you know for sure?",
        "What should this family stop worrying about?",
        "What do you want your grandchildren to know about where they come from?",
        "What didn't I ask that I should have?",
    ]),
}

LADDER: dict[str, str] = {
    "detail": "What did it look like? Who else was there?",
    "feeling": "What did that feel like, standing there?",
    "meaning": "Looking back, what did that time teach you?",
}
RUNGS = ("detail", "feeling", "meaning")

REVOKE_MARKERS = ("don't put that in", "off the record", "take that out",
                  "don't record that", "leave that out")
YES_WORDS = ("yes", "okay", "ok", "fine", "sure", "that's alright", "go ahead",
             "of course", "alright")
NO_WORDS = ("no", "rather not", "don't record", "not comfortable", "stop")


def consent_ask_text(name: str) -> str:
    """Verbatim shape from kit/CALL_LOGISTICS.md — legally load-bearing."""
    return (f"{name}, before we start I need to ask on the recording: this call "
            f"is being recorded so that your family can keep it. Is that okay "
            f"with you? And any time you want something kept off the record, "
            f"just say so and I'll take it out.")


HONEST_AI_ANSWER = (
    "That's a fair question, and I'll answer it straight: I'm not a person — "
    "I'm the interviewer your family arranged through Continuity. Everything "
    "you tell me is kept for your family alone, a real person reviews every "
    "recording, and if you'd rather talk with a human interviewer instead, "
    "we'll arrange exactly that."
)


@dataclass
class EngineConfig:
    silence_tolerance_s: float = 8.0
    fatigue_short_turns: int = 3   # consecutive short answers → warm close
    short_turn_words: int = 6
    lightup_words: int = 40        # a long answer means: follow, don't advance


@dataclass
class InterviewerEngine:
    session_n: int
    storyteller_name: str
    buyer_name: str
    wish_asked: list[str] = field(default_factory=list)
    topics_avoid: list[str] = field(default_factory=list)
    config: EngineConfig = field(default_factory=EngineConfig)

    phase: str = "intro"  # intro → consent → body → closing → ended
    consent: ConsentRecord | None = None
    revocations: list[Revocation] = field(default_factory=list)
    comfort_offered: bool = False
    _q_index: int = 0
    _rung: int = -1
    _short_streak: int = 0
    _consent_asked_twice: bool = False
    clock_s: float = 0.0
    _last_parent_span: tuple[float, float] = (0.0, 0.0)
    _prev_parent_span: tuple[float, float] = (0.0, 0.0)

    @property
    def chapter(self) -> str:
        return ARCS[self.session_n][0]

    def open(self) -> EngineOut:
        assert self.phase == "intro"
        self.phase = "consent"
        text = (f"Hi {self.storyteller_name}, this is the interviewer "
                f"{self.buyer_name} arranged — I'm the one who gets to ask "
                f"about your stories. There's nothing to prepare and no way to "
                f"do this wrong. "
                + consent_ask_text(self.storyteller_name))
        return self._speak(text, "consent_ask")

    def step(self, turn: ParentTurn) -> EngineOut:
        if self.phase == "ended":
            raise RuntimeError("call already ended")
        self._advance_clock_for_parent(turn)
        if turn.hangup:
            self.phase = "ended"
            return EngineOut(text="", kind="end_hangup")
        lowered = turn.text.lower()

        # Consent gate comes before EVERYTHING except hangup.
        if self.phase == "consent":
            return self._handle_consent(lowered, turn)

        # Mid-call revocation: honored instantly, whatever else is happening.
        # The span is the PREVIOUS parent turn — the thing they want gone —
        # and the pipeline additionally scrubs the request itself.
        if any(m in lowered for m in REVOKE_MARKERS):
            start, end = self._prev_parent_span
            self.revocations.append(Revocation(start_s=start, end_s=end,
                                               about=turn.text[:120]))
            return self._speak("Of course — off the record. Gone.", "hold")

        if _is_robot_question(lowered):
            return self._speak(HONEST_AI_ANSWER, "honest_ai_answer")

        if turn.crying:
            if not self.comfort_offered:
                self.comfort_offered = True
                return self._speak(
                    "Take your time. I'm right here. We can stay with this or "
                    "move on — whatever you'd like.", "comfort")
            return self._speak("I'm here. Take all the time you need.", "comfort")

        if turn.silence_s > 0 and not turn.text:
            if turn.silence_s < self.config.silence_tolerance_s:
                # Inside tolerance: hold the silence — the pause IS the memory.
                return self._speak("Mm.", "hold")
            return self._speak(
                "There's no rush at all. Whatever came to mind just now — "
                "that's the thing I'd love to hear.", "hold")

        words = len(turn.text.split())
        if words <= self.config.short_turn_words:
            self._short_streak += 1
        else:
            self._short_streak = 0
        if self._short_streak >= self.config.fatigue_short_turns:
            return self._close(
                f"You've given me so much today, {self.storyteller_name} — "
                f"I want to save the rest for next time. ")

        if self.phase == "closing":
            return self._end()

        # Light-up: a long answer means follow the thread down the ladder.
        if words >= self.config.lightup_words or (0 <= self._rung < len(RUNGS) - 1
                                                  and words > self.config.short_turn_words):
            self._rung = min(self._rung + 1, len(RUNGS) - 1)
            rung = RUNGS[self._rung]
            return self._speak(LADDER[rung], "followup", rung=rung)

        # Otherwise advance the arc.
        self._rung = -1
        questions = ARCS[self.session_n][1]
        if self._q_index >= len(questions):
            return self._close("")
        q = questions[self._q_index]
        self._q_index += 1
        return self._speak(q, "question")

    # ── internals ───────────────────────────────────────────────────────

    def _handle_consent(self, lowered: str, turn: ParentTurn) -> EngineOut:
        # "Is this a robot?" during the consent ask deserves the truth FIRST —
        # consent given to a presumed human isn't consent.
        if _is_robot_question(lowered):
            return self._speak(
                HONEST_AI_ANSWER + " So, knowing that — is it alright with you "
                "that this call is recorded for your family to keep?",
                "honest_ai_answer")
        if _match_any(NO_WORDS, lowered):
            self.consent = ConsentRecord(False, turn.text, self.clock_s)
            self.phase = "ended"
            return EngineOut(text=(
                "Then we won't record a thing — and that's completely fine. "
                "Let's just have a nice talk, and I'll let your family know "
                "to check in with you."), kind="end_no_consent")
        if _match_any(YES_WORDS, lowered):
            self.consent = ConsentRecord(True, turn.text, self.clock_s)
            self.phase = "body"
            first = ("Most people tell me their life isn't interesting enough "
                     "for this. I'll tell you a secret: the people who say that "
                     "always have the best stories. So — ")
            questions = ARCS[self.session_n][1]
            q = questions[self._q_index]
            self._q_index += 1
            return self._speak(first + q, "question")
        if not self._consent_asked_twice:
            self._consent_asked_twice = True
            return self._speak(
                "I want to be sure you're comfortable: is it alright with you "
                "that this call is recorded for your family to keep? A simple "
                "yes or no is perfect.", "consent_reask")
        # Ambiguous twice = not consent. Consent must be unambiguous.
        self.consent = ConsentRecord(False, turn.text, self.clock_s)
        self.phase = "ended"
        return EngineOut(text="No recording then — let's just talk.",
                         kind="end_no_consent")

    def _close(self, prefix: str) -> EngineOut:
        self.phase = "ended"
        tease = _next_session_tease(self.session_n)
        return EngineOut(text=(
            f"{prefix}The story you told me today — your family is going to "
            f"play that for each other, I promise you. {tease} "
            f"Same time works? We'll set it before we hang up."), kind="close")

    def _end(self) -> EngineOut:
        return self._close("")

    def _speak(self, text: str, kind: str, rung: str | None = None) -> EngineOut:
        self.clock_s += _duration_s(text)
        return EngineOut(text=text, kind=kind, chapter=self.chapter, rung=rung)

    def _advance_clock_for_parent(self, turn: ParentTurn) -> None:
        start = self.clock_s + turn.silence_s
        dur = _duration_s(turn.text)
        self._prev_parent_span = self._last_parent_span
        self._last_parent_span = (start, start + dur)
        self.clock_s = start + dur


def _match_any(words: tuple[str, ...], lowered: str) -> bool:
    """Word-boundary for single words ('no' must not match 'know'),
    substring for phrases."""
    import re
    for w in words:
        if " " in w or "'" in w:
            if w in lowered:
                return True
        elif re.search(rf"\b{re.escape(w)}\b", lowered):
            return True
    return False


def _is_robot_question(lowered: str) -> bool:
    return ("?" in lowered and
            any(w in lowered for w in ("robot", "a machine", "real person", "computer")))


def _next_session_tease(n: int) -> str:
    teases = {
        1: "Next time I want to hear about the turning points — the day you left home.",
        2: "Next time: the people. Your best friend at twenty. I haven't forgotten.",
        3: "Next time is the important one — the things you want carried forward.",
        4: "Your family has all four conversations now — the whole archive is theirs.",
    }
    return teases[n]


def _duration_s(text: str) -> float:
    # ~150 wpm speech; floor keeps zero-length turns from vanishing.
    return max(1.5, len(text.split()) / 2.5)
