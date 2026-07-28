"""Natural-language reminder interpretation.

This is the deterministic local interpreter. It doubles as the fallback and
the test oracle; the OpenAI adapter (providers/openai_llm.py) must return
the same schema. Rules:

- Resolve relative dates against the user's *current local time*.
- Use the user's saved IANA timezone (DST handled by zoneinfo).
- Distinguish the event time from the call time (call offset).
- Return ambiguities instead of silently guessing; when a reasonable
  default exists it is proposed AND flagged so the confirmation UI makes
  the user decide.
- Reject past dates unless the phrase is inherently relative/immediate.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

_NUM_WORDS = {
    "a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11,
    "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "twenty": 20,
    "thirty": 30, "forty": 40, "forty-five": 45, "sixty": 60, "ninety": 90,
}

_WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
_WEEKDAY_ABBR = {d[:3]: i for i, d in enumerate(_WEEKDAYS)}

_DAYPART_DEFAULTS = {"morning": 9, "afternoon": 15, "evening": 19, "tonight": 20, "night": 20}


@dataclass
class Ambiguity:
    field: str
    message: str
    proposal: str | None = None


@dataclass
class InterpretedReminder:
    title: str = "Reminder"
    action: str = ""
    event_time: datetime | None = None  # aware, user tz
    first_call_time: datetime | None = None  # aware, user tz
    timezone: str = "UTC"
    recurrence_rule: str | None = None
    motivation_style: str | None = None
    max_follow_ups: int = 1
    follow_up_minutes: int = 10
    call_offset_minutes: int = 0
    ambiguities: list[Ambiguity] = field(default_factory=list)
    confirmation_text: str = ""


def _word_num(token: str) -> int | None:
    token = token.strip().lower()
    if token.isdigit():
        return int(token)
    return _NUM_WORDS.get(token)


_NUM_PATTERN = r"(\d+|a|an|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|" \
    r"thirteen|fourteen|fifteen|twenty|thirty|forty|forty-five|sixty|ninety)"


def _fmt_local(dt: datetime) -> str:
    return dt.strftime("%B %-d, %Y at %-I:%M %p %Z")


def interpret(
    text: str,
    *,
    timezone: str,
    now_utc: datetime,
    default_offset_minutes: int = 5,
    default_style: str = "DIRECT",
) -> InterpretedReminder:
    """Parse a natural-language reminder request.

    ``now_utc`` is naive-UTC (project convention); returned datetimes are
    timezone-aware in the user's zone.
    """
    tz = ZoneInfo(timezone)
    now_local = now_utc.replace(tzinfo=ZoneInfo("UTC")).astimezone(tz)
    raw = re.sub(r"\b([ap])\.m\.?", r"\1m", text.strip(), flags=re.IGNORECASE)
    lowered = " " + re.sub(r"\s+", " ", raw.lower()) + " "
    # Word-form clock hours ("at three") -> digits, so one clock regex handles both.
    _hour_words = {w: n for w, n in _NUM_WORDS.items() if 1 <= n <= 12 and w not in ("a", "an")}
    lowered = re.sub(
        r"\bat (" + "|".join(_hour_words) + r")\b",
        lambda m: "at " + str(_hour_words[m.group(1)]),
        lowered,
    )
    lowered_orig = lowered
    result = InterpretedReminder(timezone=timezone, motivation_style=None)

    # ---------------- follow-up policy ("call me again in fifteen minutes")
    m = re.search(
        rf"(?:call\s+(?:me\s+)?again|call\s+back|follow\s*up)\s+(?:in|after)\s+{_NUM_PATTERN}\s*min",
        lowered,
    )
    followup_clause = None
    if m:
        result.follow_up_minutes = _word_num(m.group(1)) or 10
        result.max_follow_ups = max(result.max_follow_ups, 1)
        followup_clause = m.group(0)
        lowered = lowered.replace(followup_clause, " ")
    if re.search(r"if i(?:'m| am)? (?:snooze|not ready|don'?t)", lowered):
        result.max_follow_ups = max(result.max_follow_ups, 1)

    # ---------------- call offset ("call me five minutes before/beforehand")
    offset_minutes: int | None = None
    m = re.search(
        rf"call\s+me\s+{_NUM_PATTERN}\s*min\w*\s+(?:before|beforehand|earlier|prior)",
        lowered,
    )
    if not m:
        m = re.search(rf"{_NUM_PATTERN}\s*min\w*\s+(?:before|beforehand)", lowered)
    if m:
        offset_minutes = _word_num(m.group(1))
        lowered = lowered.replace(m.group(0), " ")

    # ---------------- motivation style
    if re.search(r"\bgentle\b|\bgently\b|\bbe nice\b", lowered):
        result.motivation_style = "GENTLE"
    elif re.search(r"\brelentless\b|\bdon'?t let me off\b|\bkeep calling\b", lowered):
        result.motivation_style = "RELENTLESS"
    elif re.search(r"\bdirect\b|\bfirm\b|\bstrict\b", lowered):
        result.motivation_style = "DIRECT"

    # ---------------- recurrence
    recurrence, rec_weekday = _parse_recurrence(lowered)
    result.recurrence_rule = recurrence

    # ---------------- time expressions
    time_ctx = _parse_times(lowered, now_local, tz, result.ambiguities, rec_weekday, lowered_orig)
    event_local = time_ctx.get("event")
    explicit_call_local = time_ctx.get("call")

    if event_local is None and explicit_call_local is None:
        if recurrence:
            result.ambiguities.append(
                Ambiguity("eventTime", "I couldn't find a time of day for this recurring reminder.")
            )
        else:
            result.ambiguities.append(
                Ambiguity("eventTime", "I couldn't determine when this should happen.")
            )

    # Reconcile event vs call time.
    if event_local is not None and explicit_call_local is not None:
        offset_minutes = int((event_local - explicit_call_local).total_seconds() // 60)
        if offset_minutes < 0:
            offset_minutes = 0
            explicit_call_local = event_local
    elif event_local is None and explicit_call_local is not None:
        if offset_minutes:
            # "call me five minutes before" + only one time -> that time is the event
            event_local = explicit_call_local
            explicit_call_local = None
        else:
            event_local = explicit_call_local  # call time == action time

    if offset_minutes is None:
        offset_minutes = 0 if explicit_call_local is not None else (
            default_offset_minutes if time_ctx.get("event_is_activity") else 0
        )
    call_local = explicit_call_local or (
        event_local - timedelta(minutes=offset_minutes) if event_local else None
    )

    # Past-date rejection (relative phrases are inherently future).
    if event_local is not None and not time_ctx.get("relative"):
        if event_local <= now_local and not recurrence:
            result.ambiguities.append(
                Ambiguity(
                    "eventTime",
                    f"{_fmt_local(event_local)} is in the past. "
                    "Did you mean the next occurrence of that time?",
                    proposal=_fmt_local(event_local + timedelta(days=1)),
                )
            )

    result.event_time = event_local
    result.first_call_time = call_local
    result.call_offset_minutes = offset_minutes or 0

    # ---------------- title & action
    title, action = _extract_title_action(raw)
    result.title, result.action = title, action

    # ---------------- confirmation text
    if event_local and call_local:
        conf = f"{title} on {_fmt_local(event_local)}."
        conf += f" EchoSelf will call at {_fmt_local(call_local)}."
        if result.recurrence_rule:
            conf += f" Repeats: {_describe_recurrence(result.recurrence_rule)}."
        if result.follow_up_minutes and result.max_follow_ups:
            conf += (
                f" Follow-up: up to {result.max_follow_ups} call(s), "
                f"{result.follow_up_minutes} minutes apart, if requested."
            )
        result.confirmation_text = conf
    else:
        result.confirmation_text = "I need a bit more information before scheduling this."

    return result


# ---------------------------------------------------------------- helpers


def _parse_recurrence(lowered: str) -> tuple[str | None, int | None]:
    if re.search(r"every\s+week\s*day|every\s+weekday|weekdays", lowered):
        return "FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR", None
    m = re.search(r"every\s+other\s+(\w+day)", lowered)
    if m and m.group(1) in _WEEKDAYS:
        day = m.group(1)[:2].upper()
        return f"FREQ=WEEKLY;INTERVAL=2;BYDAY={day}", _WEEKDAYS.index(m.group(1))
    m = re.search(r"every\s+(\w+day)", lowered)
    if m and m.group(1) in _WEEKDAYS:
        day = m.group(1)[:2].upper()
        return f"FREQ=WEEKLY;BYDAY={day}", _WEEKDAYS.index(m.group(1))
    if re.search(r"every\s+day|daily", lowered):
        return "FREQ=DAILY", None
    if re.search(r"every\s+morning|every\s+evening|every\s+night", lowered):
        return "FREQ=DAILY", None
    return None, None


def _describe_recurrence(rule: str) -> str:
    mapping = {
        "FREQ=DAILY": "every day",
        "FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR": "every weekday",
    }
    if rule in mapping:
        return mapping[rule]
    m = re.match(r"FREQ=WEEKLY(;INTERVAL=(\d+))?;BYDAY=(\w\w)", rule)
    if m:
        day = next((d for d in _WEEKDAYS if d[:2].upper() == m.group(3)), m.group(3))
        return f"every other {day}" if m.group(2) == "2" else f"every {day}"
    return rule


def _next_weekday(base: datetime, weekday: int, *, force_next_week: bool) -> datetime:
    days_ahead = (weekday - base.weekday()) % 7
    if days_ahead == 0:
        days_ahead = 7
    if force_next_week and days_ahead <= (6 - base.weekday()):
        # "next friday" said on a Tuesday means the friday of *next* week
        days_ahead += 7
    return base + timedelta(days=days_ahead)


def _parse_times(
    lowered: str,
    now_local: datetime,
    tz: ZoneInfo,
    ambiguities: list[Ambiguity],
    rec_weekday: int | None,
    lowered_orig: str | None = None,
) -> dict:
    """Returns {'event': dt|None, 'call': dt|None, 'relative': bool, 'event_is_activity': bool}."""
    out: dict = {"event": None, "call": None, "relative": False, "event_is_activity": False}

    def at_time(base_day: datetime, hour: int, minute: int) -> datetime:
        return base_day.replace(hour=hour, minute=minute, second=0, microsecond=0)

    # --- relative: "in N minutes/hours/days"
    m = re.search(rf"\bin\s+{_NUM_PATTERN}\s*(minute|min|hour|hr|day)s?\b", lowered)
    if m:
        n = _word_num(m.group(1)) or 0
        unit = m.group(2)
        delta = {"minute": timedelta(minutes=n), "min": timedelta(minutes=n),
                 "hour": timedelta(hours=n), "hr": timedelta(hours=n),
                 "day": timedelta(days=n)}[unit]
        target = (now_local + delta).replace(second=0, microsecond=0)
        out["relative"] = True
        if re.search(r"call\s+me\s+in\b|\bin\s+" + _NUM_PATTERN, lowered):
            out["event"] = target
        return out

    # --- day anchor
    day = now_local
    day_explicit = False
    daypart_hour: int | None = None
    if re.search(r"\btomorrow\b", lowered):
        day = now_local + timedelta(days=1)
        day_explicit = True
    m = re.search(r"\b(next)\s+(" + "|".join(_WEEKDAYS) + r")\b", lowered)
    if m:
        day = _next_weekday(now_local, _WEEKDAYS.index(m.group(2)), force_next_week=True)
        day_explicit = True
    else:
        m = re.search(r"\b(?:on\s+)?(" + "|".join(_WEEKDAYS) + r")\b", lowered)
        if m and "every" not in lowered.split(m.group(1))[0][-12:]:
            day = _next_weekday(now_local, _WEEKDAYS.index(m.group(1)), force_next_week=False)
            day_explicit = True
    if rec_weekday is not None and not day_explicit:
        day = _next_weekday(now_local, rec_weekday, force_next_week=False)
        day_explicit = True

    for part, hour in _DAYPART_DEFAULTS.items():
        if re.search(rf"\b{part}\b", lowered):
            if part in ("tonight", "night") or re.search(rf"\bthis\s+{part}\b", lowered):
                day_explicit = True
            daypart_hour = hour
            break

    # --- explicit clock times, tagged by role (call vs event)
    clock_re = re.compile(r"\b(?:at\s+)?(\d{1,2})(?::(\d{2}))?\s*(am|pm|o'?clock)?\b")
    call_zone = re.search(
        r"call\s+me\s+(?:back\s+)?(?:\w+\s+){0,2}?at\s+(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", lowered
    )
    times_found: list[tuple[int, int, str | None, int]] = []  # (hour, minute, ampm, pos)
    for tm in clock_re.finditer(lowered):
        h = int(tm.group(1))
        if h > 24:
            continue
        mnt = int(tm.group(2) or 0)
        if mnt > 59:
            continue
        # Skip bare numbers that are durations ("ten minutes")
        tail = lowered[tm.end():tm.end() + 10]
        if re.match(r"\s*min|\s*hour|\s*day", tail):
            continue
        if not tm.group(2) and not tm.group(3) and not re.search(
            r"\bat\s+" + re.escape(tm.group(1)) + r"\b", lowered
        ):
            continue  # bare number without "at" is not a time
        times_found.append((h, mnt, tm.group(3), tm.start()))

    def resolve(h: int, mnt: int, ampm: str | None, anchor_day: datetime) -> datetime:
        if ampm and "p" in ampm and h < 12:
            h += 12
        elif ampm and "a" in ampm and h == 12:
            h = 0
        elif not ampm or "o" in (ampm or ""):
            if h <= 12:
                # Disambiguate via daypart words or "next upcoming" rule.
                if daypart_hour is not None and daypart_hour >= 12 and h < 12:
                    h += 12
                elif h < 8 and not day_explicit:
                    # "at three" -> next upcoming 3:00; flag ambiguity
                    display = h % 12 or 12
                    pm = h + 12
                    if at_time(anchor_day, pm, mnt) > now_local:
                        h = pm
                    ambiguities.append(
                        Ambiguity(
                            "eventTime",
                            f"“At {display}” could be morning or afternoon. "
                            f"I assumed {h % 12 or 12}:{mnt:02d} "
                            f"{'PM' if h >= 12 else 'AM'}. Please confirm.",
                        )
                    )
                elif h < 8 and day_explicit and daypart_hour is None:
                    ambiguities.append(
                        Ambiguity(
                            "eventTime",
                            f"“At {h}” could be {h}:{mnt:02d} AM or {h}:{mnt:02d} PM. "
                            "I assumed PM. Please confirm.",
                        )
                    )
                    h += 12
        return at_time(anchor_day, h % 24, mnt)

    # midnight / noon
    if re.search(r"\bat\s+midnight\b", lowered):
        base = day if day_explicit else now_local + timedelta(days=1)
        out["event"] = at_time(base, 0, 0)
        return out
    if re.search(r"\bat\s+noon\b", lowered):
        target = at_time(day, 12, 0)
        if not day_explicit and target <= now_local:
            target += timedelta(days=1)
        out["event"] = target
        return out

    call_raw: tuple[int, int, str | None] | None = None
    event_raw: tuple[int, int, str | None] | None = None
    for h, mnt, ampm, pos in times_found:
        is_call = bool(call_zone) and call_zone.start() <= pos < call_zone.end() + 1
        if is_call and call_raw is None:
            call_raw = (h, mnt, ampm)
        elif event_raw is None:
            event_raw = (h, mnt, ampm)

    event_time = resolve(*event_raw, day) if event_raw else None
    call_time = None
    if call_raw:
        h, mnt, ampm = call_raw
        if event_time is not None and not ampm and h <= 12:
            # Meridiem-ambiguous call time next to a known event time: pick the
            # candidate at or before the event and closest to it (no ambiguity flag —
            # "call me at 2:55 for the 3pm run" is unambiguous in context).
            candidates = [at_time(day, h % 24, mnt), at_time(day, (h + 12) % 24, mnt)]
            valid = [c for c in candidates if c <= event_time]
            call_time = max(valid) if valid else min(candidates)
        else:
            call_time = resolve(h, mnt, ampm, day)

    if event_time is None and call_time is None and daypart_hour is not None:
        event_time = at_time(day, daypart_hour, 0)
        part = next(p for p in _DAYPART_DEFAULTS if re.search(rf"\b{p}\b", lowered))
        if part not in ("tonight",):
            ambiguities.append(
                Ambiguity(
                    "eventTime",
                    f"“{part.capitalize()}” is approximate — I proposed "
                    f"{event_time.strftime('%-I:%M %p')}. Adjust if needed.",
                    proposal=event_time.isoformat(),
                )
            )

    # "at 8 tonight" style adjustments: roll to today evening even if day not explicit
    if event_time is not None and not day_explicit and event_time <= now_local:
        event_time += timedelta(days=1)
    if call_time is not None and not day_explicit and call_time <= now_local and event_time is None:
        call_time += timedelta(days=1)

    out["event"] = event_time
    out["call"] = call_time
    out["event_is_activity"] = bool(re.search(r"\bmy\b|\brun\b|\bgym\b|\bmeeting\b", lowered))

    # "five minutes before my meeting" with no meeting time
    search_text = lowered_orig or lowered
    m = re.search(r"before\s+(?:my|the)\s+(\w+)", search_text)
    if m and event_time is None and call_time is None:
        ambiguities.append(
            Ambiguity("eventTime", f"What time is your {m.group(1)}? I need it to schedule the call.")
        )
    return out


_SCHED_NOISE = re.compile(
    r"(call me[^.,;]*|remind me\s*(to)?|every (week\s*day|weekday|day|other \w+|\w+day)|"
    r"tomorrow|today|tonight|this (morning|afternoon|evening)|next \w+day|"
    r"\bat \d{1,2}(:\d{2})?\s*(a\.?m\.?|p\.?m\.?)?|\bat (midnight|noon|three|eight)|"
    r"\bin \w+ (minutes?|hours?|days?)|if i[^.,;]*|and\b|\.|,|;)",
    re.IGNORECASE,
)


def _extract_title_action(raw: str) -> tuple[str, str]:
    text = raw.strip()
    action = ""
    for pattern in (
        r"remind me to ([^.;]+)",
        r"make sure i ([^.;]+)",
        r"i want to ([^.;]+?)(?:\s+(?:tomorrow|today|tonight|at|in|every|next)\b.*)?$",
        r"i need to ([^.;]+)",
        r"to ([^.;]+)",
    ):
        m = re.search(pattern, text, re.IGNORECASE)
        if m:
            action = m.group(1).strip()
            break
    if not action:
        action = _SCHED_NOISE.sub(" ", text)
    action = re.sub(r"\s+", " ", action).strip(" .,;")
    action = _SCHED_NOISE.sub(" ", action).strip() if len(action.split()) > 8 else action
    action = re.sub(r"\s+", " ", action).strip(" .,;") or "your reminder"
    title = action[:1].upper() + action[1:]
    if len(title) > 60:
        title = title[:57] + "…"
    return title, action
