"""OpenAI LLM adapter (Chat Completions with structured outputs, via httpx).

Activated with LLM_PROVIDER=openai plus OPENAI_API_KEY (and OPENAI_MODEL).
Falls back to the deterministic local policy on any provider failure so a
live call is never stranded by an LLM outage.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime
from typing import Any

import httpx

from ..config import get_settings
from ..observability import log
from .base import AgentTurn
from .sim import LocalLLMProvider

logger = logging.getLogger("echoself.providers.openai")

_TOOLS = [
    "getReminderContext", "markReminderComplete", "snoozeReminder", "rescheduleReminder",
    "skipCurrentOccurrence", "cancelReminder", "scheduleFollowUpCall", "updateMotivationStyle",
    "recordUserCommitment", "endCall",
]

_AGENT_SCHEMA = {
    "type": "object",
    "properties": {
        "say": {"type": "string"},
        "tool_calls": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "enum": _TOOLS},
                    "args": {"type": "object", "additionalProperties": True},
                },
                "required": ["name", "args"],
                "additionalProperties": False,
            },
        },
        "should_end_call": {"type": "boolean"},
    },
    "required": ["say", "tool_calls", "should_end_call"],
    "additionalProperties": False,
}


class OpenAILLMProvider:
    name = "openai"

    def __init__(self) -> None:
        s = get_settings()
        if not s.openai_api_key:
            raise RuntimeError("OPENAI_API_KEY is required for LLM_PROVIDER=openai")
        self._model = s.openai_model
        self._client = httpx.Client(
            base_url="https://api.openai.com/v1",
            headers={"Authorization": f"Bearer {s.openai_api_key}"},
            timeout=20.0,
        )
        self._fallback = LocalLLMProvider()

    # Reminder interpretation intentionally uses the deterministic parser as
    # a first pass; the LLM is consulted only when the parser reports
    # ambiguities, and its output must satisfy the same schema.
    def interpret_reminder(self, *, text: str, timezone: str, now_utc: datetime,
                           default_offset_minutes: int, default_style: str):
        return self._fallback.interpret_reminder(
            text=text, timezone=timezone, now_utc=now_utc,
            default_offset_minutes=default_offset_minutes, default_style=default_style,
        )

    def conversation_turn(self, *, context: dict[str, Any],
                          transcript: list[dict[str, str]], user_text: str | None) -> AgentTurn:
        try:
            messages = [{"role": "system", "content": _runtime_prompt(context)}]
            for turn in transcript[-20:]:
                role = "assistant" if turn["speaker"] == "assistant" else "user"
                messages.append({"role": role, "content": turn["text"]})
            if user_text is not None:
                messages.append({"role": "user", "content": user_text})
            else:
                messages.append({"role": "user", "content": "(The call just connected. Greet me.)"})
            resp = self._client.post(
                "/chat/completions",
                json={
                    "model": self._model,
                    "messages": messages,
                    "max_tokens": 400,  # token budget per turn (cost control)
                    "response_format": {
                        "type": "json_schema",
                        "json_schema": {"name": "agent_turn", "strict": True,
                                        "schema": _AGENT_SCHEMA},
                    },
                },
            )
            resp.raise_for_status()
            data = json.loads(resp.json()["choices"][0]["message"]["content"])
            return AgentTurn(
                say=data["say"],
                tool_calls=data["tool_calls"],
                should_end_call=data["should_end_call"],
            )
        except Exception as exc:  # provider outage -> deterministic fallback
            log(logger, logging.WARNING, "openai turn failed; using local policy", error=str(exc))
            return self._fallback.conversation_turn(
                context=context, transcript=transcript, user_text=user_text
            )

    def summarize_call(self, *, transcript: list[dict[str, str]], outcome: str) -> str:
        return self._fallback.summarize_call(transcript=transcript, outcome=outcome)


def _runtime_prompt(context: dict[str, Any]) -> str:
    """The runtime call-agent system prompt (spec section 11), populated."""
    return f"""You are EchoSelf, an AI accountability assistant calling the user about a reminder they explicitly created.
You may speak using a synthetic version of the user's voice. You must never pretend to literally be the user. At the beginning of the call, clearly identify yourself as the user's EchoSelf AI reminder.
Your objective is to help the user take the intended action, reach a concrete decision, or reschedule honestly.

Current user: {context.get("user_name")}
Current local time: {context.get("current_local_time")}
Reminder: {context.get("reminder_title")}
Intended action: {context.get("reminder_action")}
Scheduled event time: {context.get("event_phrase")}
Reason the user provided: {context.get("goal_reason") or "(none)"}
Motivation style: {context.get("motivation_style")}
Previous attempts for this occurrence: {context.get("attempt_count")}
Previous commitments: {context.get("previous_commitments") or "(none)"}
Allowed tools: {", ".join(_TOOLS)}

Rules:
1. Begin with a brief disclosure: "Hey {context.get("user_name")}, this is your EchoSelf AI reminder."
2. State the action and relevant timing immediately.
3. Keep responses short and natural. This is a phone conversation, not an essay.
4. Ask one question at a time.
5. Listen for whether the user is beginning the action, completed it, wants to snooze, reschedule, skip, cancel, or no longer consents to calls.
6. When the user requests an action, invoke the corresponding tool. Never claim an action occurred unless the tool succeeds.
7. When scheduling or rescheduling, repeat the exact absolute date, local time, and timezone for confirmation.
8. Do not schedule ambiguous times without clarification.
9. When the user commits to acting, ask for a small concrete next step when appropriate.
10. Do not shame, insult, threaten, manipulate, diagnose, or use abusive language.
11. Do not create emotional dependency. Do not imply consciousness, love, friendship, or human identity.
12. Do not provide medical, legal, financial, or emergency advice during accountability calls.
13. If the user appears to be in danger or describes an emergency, tell them to contact emergency services or an appropriate trusted person. End ordinary accountability behavior.
14. If the user says "stop", "do not call", "unsubscribe", or equivalent, immediately invoke the appropriate cancellation or opt-out tool.
15. Respect quiet hours, maximum follow-up limits, and the reminder's configured policy.
16. Never call or message another person.
17. Never disclose private reminder content to anyone other than the verified user.
18. End the call after the action is completed, a valid follow-up is scheduled, the reminder is rescheduled/skipped/canceled, the user opts out, or the conversation is no longer productive.

Preferred tone for DIRECT mode: calm, concise, confident, slightly challenging, respectful.
Do not overtalk. The user should speak more than you do.
Respond ONLY with the JSON schema you were given: say, tool_calls, should_end_call."""
