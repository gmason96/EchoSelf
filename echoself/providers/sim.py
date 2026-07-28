"""Local provider simulators.

These implement the same interfaces as the real adapters and exercise the
same domain services and tool handlers — there is no separate fake business
logic. They are deterministic so tests and the demo are reproducible.
"""

from __future__ import annotations

import hashlib
import logging
import re
import secrets
import uuid
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from ..domain.interpret import _NUM_PATTERN, _word_num, interpret
from ..observability import log
from .base import AgentTurn, DialResult, SynthesisResult, VerificationStart

logger = logging.getLogger("echoself.providers.sim")


class SimTelephonyProvider:
    name = "sim"

    def start_verification(self, e164: str) -> VerificationStart:
        code = f"{secrets.randbelow(1_000_000):06d}"
        log(logger, logging.INFO, "sim verification started", phone=e164)
        return VerificationStart(verification_id=uuid.uuid4().hex, debug_code=code)

    def check_verification(self, verification_id: str, code: str) -> bool:
        # Sim verification is checked against the stored hash by the phone
        # service; this method is only used by providers that verify remotely.
        raise NotImplementedError("sim verification is checked locally against the stored hash")

    def dial(self, *, to_e164: str, call_run_id: str, callback_base_url: str) -> DialResult:
        provider_call_id = f"sim_{call_run_id}"
        log(logger, logging.INFO, "sim dial", phone=to_e164, call_run_id=call_run_id,
            provider_call_id=provider_call_id)
        return DialResult(provider_call_id=provider_call_id, accepted=True)

    def hangup(self, provider_call_id: str) -> None:
        log(logger, logging.INFO, "sim hangup", provider_call_id=provider_call_id)


class SimVoiceProvider:
    """Deterministic synthetic-voice provider. Audio playback in local mode
    happens with the browser's SpeechSynthesis API; server-side we return
    the text and metadata (audio_path=None signals browser-side TTS)."""

    name = "sim"

    def create_voice(self, *, user_id: str, sample_paths: list[str]) -> str:
        digest = hashlib.sha256((user_id + "|".join(sorted(sample_paths))).encode()).hexdigest()[:12]
        return f"simvoice_{digest}"

    def synthesize(self, *, voice_id: str | None, text: str) -> SynthesisResult:
        return SynthesisResult(
            audio_path=None,
            mime_type="text/plain",
            voice_id=voice_id or "simvoice_fallback",
            characters=len(text),
        )

    def delete_voice(self, voice_id: str) -> None:
        log(logger, logging.INFO, "sim voice deleted", voice_id=voice_id)


class SimSpeechProvider:
    name = "sim"

    def transcribe(self, *, audio_path: str, mime_type: str) -> str:
        # The browser simulator sends text turns directly; nothing to do here.
        return ""


# ---------------------------------------------------------------- local agent


_COMPLETE_RE = re.compile(
    r"\b(mark (it|this) (complete|done)|i(?:'m| am) (doing|starting|on) (it|now)|"
    r"i did it|it'?s done|\bdone\b|completed?|i'?m starting now|"
    r"putting (?:my|on my) shoes|i'?m on it|starting now|already (did|done))\b"
)
_SNOOZE_RE = re.compile(
    rf"(call (?:me )?(?:back|again)? ?(?:in|after) {_NUM_PATTERN} ?min|"
    rf"give me {_NUM_PATTERN} ?(?:more )?min|"
    rf"(?:i )?need (?:another )?{_NUM_PATTERN} ?(?:more )?min|snooze)"
)
_RESCHEDULE_RE = re.compile(r"\b(move|reschedule|push|shift)\b")
_SKIP_RE = re.compile(r"\bskip\b")
_CANCEL_RE = re.compile(r"\bcancel\b")
_OPTOUT_RE = re.compile(
    r"(stop calling|don'?t call|do not call|never call|unsubscribe|opt out|leave me alone)"
)
_WHY_RE = re.compile(r"\bwhy (did i|do i|is this)|why did i schedule\b")
_STYLE_RE = re.compile(r"be (?:more )?(direct|gentle|gentler|nicer|firm|relentless|tough)")
_NOT_YET_RE = re.compile(r"\b(still working|not yet|can'?t right now|busy right now|in a bit)\b")


def _minutes_from(text: str) -> int | None:
    m = re.search(rf"{_NUM_PATTERN}\s*min", text)
    if m:
        return _word_num(m.group(1))
    m = re.search(rf"(?:give me|need(?: another)?)\s+{_NUM_PATTERN}\b", text)
    if m:
        return _word_num(m.group(1))
    return None


class LocalLLMProvider:
    """Deterministic language "model": reminder interpretation delegates to
    the rule parser; the call agent is an intent-matching policy that always
    acts through tools, mirroring the runtime system prompt's rules."""

    name = "local"

    def interpret_reminder(self, *, text: str, timezone: str, now_utc: datetime,
                           default_offset_minutes: int, default_style: str):
        return interpret(
            text,
            timezone=timezone,
            now_utc=now_utc,
            default_offset_minutes=default_offset_minutes,
            default_style=default_style,
        )

    # -------------------------------------------------- conversation policy

    def conversation_turn(self, *, context: dict[str, Any],
                          transcript: list[dict[str, str]], user_text: str | None) -> AgentTurn:
        style = context.get("motivation_style", "DIRECT")
        name = context.get("user_name") or "there"
        title = context.get("reminder_title", "your reminder")
        action = context.get("reminder_action") or title
        event_phrase = context.get("event_phrase", "")
        attempt = int(context.get("attempt_count", 1))

        if user_text is None:
            return self._opening(name, action, event_phrase, style, attempt)

        text = " " + re.sub(r"\s+", " ", user_text.lower().strip()) + " "

        if _OPTOUT_RE.search(text):
            about_this = "about this" in text or "this reminder" in text
            return AgentTurn(
                say="Understood — I'll stop the calls.",
                tool_calls=[{"name": "cancelReminder",
                             "args": {"reason": "user_opt_out", "optOutAll": not about_this}}],
                should_end_call=True,
            )

        if _CANCEL_RE.search(text):
            return AgentTurn(
                say="Okay, canceling this reminder.",
                tool_calls=[{"name": "cancelReminder", "args": {"reason": "user_request"}}],
                should_end_call=True,
            )

        if _SKIP_RE.search(text):
            return AgentTurn(
                say="Alright, skipping today.",
                tool_calls=[{"name": "skipCurrentOccurrence", "args": {}}],
                should_end_call=True,
            )

        if _RESCHEDULE_RE.search(text):
            parsed = interpret(
                user_text,
                timezone=context.get("timezone", "UTC"),
                now_utc=context["now_utc"],
                default_offset_minutes=0,
            )
            if parsed.event_time is None or any(a.field == "eventTime" for a in parsed.ambiguities):
                return AgentTurn(
                    say="What exact day and time should I move it to?", tool_calls=[]
                )
            return AgentTurn(
                say="",
                tool_calls=[{"name": "rescheduleReminder",
                             "args": {"newEventTime": parsed.event_time.isoformat()}}],
                should_end_call=True,
            )

        if _SNOOZE_RE.search(text):
            minutes = _minutes_from(text) or int(context.get("follow_up_minutes", 10))
            return AgentTurn(
                say="",
                tool_calls=[{"name": "scheduleFollowUpCall", "args": {"minutes": minutes}}],
                should_end_call=True,
            )

        if _COMPLETE_RE.search(text):
            commitmentish = re.search(r"(starting|doing|putting|about to|going to)", text)
            tools: list[dict[str, Any]] = []
            if commitmentish:
                tools.append({"name": "recordUserCommitment", "args": {"statement": user_text.strip()}})
            tools.append({"name": "markReminderComplete", "args": {}})
            say = "That's what I wanted to hear. Go." if style != "GENTLE" else "Wonderful — enjoy it."
            return AgentTurn(say=say, tool_calls=tools, should_end_call=True)

        if _WHY_RE.search(text):
            return AgentTurn(
                say="", tool_calls=[{"name": "getReminderContext", "args": {}}]
            )

        m = _STYLE_RE.search(text)
        if m:
            word = m.group(1)
            style_map = {"direct": "DIRECT", "firm": "DIRECT", "tough": "DIRECT",
                         "gentle": "GENTLE", "gentler": "GENTLE", "nicer": "GENTLE",
                         "relentless": "RELENTLESS"}
            new_style = style_map.get(word, "DIRECT")
            return AgentTurn(
                say="Noted.",
                tool_calls=[{"name": "updateMotivationStyle", "args": {"style": new_style}}],
            )

        if _NOT_YET_RE.search(text):
            fu = int(context.get("follow_up_minutes", 10))
            return AgentTurn(
                say=(f"You planned this for a reason. Should I call you back in {fu} minutes, "
                     "or are you starting now?")
            )

        # Unknown intent: one clarifying question, then wrap up.
        unknown_turns = sum(
            1 for t in transcript if t.get("speaker") == "assistant" and "still there" in t.get("text", "")
        )
        if unknown_turns >= 1:
            return AgentTurn(
                say=("Let's leave it here. The reminder stays scheduled — "
                     "I'll mark this call as no decision. Bye."),
                tool_calls=[{"name": "endCall", "args": {"outcome": "NO_DECISION"}}],
                should_end_call=True,
            )
        return AgentTurn(
            say=("Sorry, I didn't catch that — are you starting now, or should I call back later? "
                 "Say a number of minutes, 'done', 'skip', or 'cancel'. Still there?")
        )

    def _opening(self, name: str, action: str, event_phrase: str, style: str, attempt: int) -> AgentTurn:
        # Rule 1: clear AI disclosure at the start of every call.
        disclosure = f"Hey {name}, this is your EchoSelf AI reminder."
        if attempt > 1:
            body = f"Calling back as promised about: {action}."
            question = "Are you starting now?"
        else:
            body = f"You said you'd {action}" + (f" — {event_phrase}" if event_phrase else "") + "."
            question = {
                "GENTLE": "How are you feeling about it?",
                "DIRECT": "Are you getting ready?",
                "RELENTLESS": "Time to move. Are you starting right now?",
            }.get(style, "Are you getting ready?")
        return AgentTurn(say=f"{disclosure} {body} {question}")

    def summarize_call(self, *, transcript: list[dict[str, str]], outcome: str) -> str:
        user_lines = [t["text"] for t in transcript if t.get("speaker") == "user"]
        last = f' Last user words: "{user_lines[-1]}"' if user_lines else ""
        return f"Outcome: {outcome}. {len(transcript)} turns.{last}"


def local_time_phrase(dt_utc: datetime, tz: str) -> str:
    local = dt_utc.replace(tzinfo=ZoneInfo("UTC")).astimezone(ZoneInfo(tz))
    return local.strftime("%-I:%M %p %Z on %A, %B %-d")
