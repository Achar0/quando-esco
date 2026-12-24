from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
import re

from quando_esco.grammar import GRAMMARS, Grammar

HOME = "@home"

_BARE_COLON_RE = re.compile(r"\b(?P<hour>\d{1,2}):(?P<minute>\d{2})\b")
_WHOLE_TIME_RE = re.compile(r"^(?P<hour>\d{1,2})(?:[:.,](?P<minute>\d{2}))?$")
_PUNCT = " ?!.,;:"
LONGEST_WAIT = 7 * 24 * 60      # minutes: "in 99999999 minutes" isn't a trip
NIGHT_ENDS = 4      # said in the evening, an hour up to this one is after midnight


@dataclass(frozen=True)
class Ask:
    dest: str = ""                  # HOME for going home, "" when no place was said
    when: datetime | None = None
    arrive: bool = True             # False: `when` is the time to leave
    origin: str = ""
    day: date | None = None         # only when a day was said
    part: str = ""                  # "am" or "pm", when a part of the day was said


class BadTime(Exception):
    """Raised when the text contains an impossible clock time."""


def _norm(text: str) -> str:
    return " ".join(text.lower().split())


def _strip_match(text: str, match: re.Match[str]) -> str:
    return (text[: match.start()] + " " + text[match.end() :]).strip()


def _parse_number(raw: str, words: dict[str, int]) -> int:
    key = _norm(raw)
    if key in words:
        return words[key]
    return int(key)


def _wall_time(target_date: date, hour: int, minute: int, offset_minutes: int, tz) -> datetime:
    # Add/subtract offset on wall time so DST days keep the spoken wall clock hour.
    naive = datetime.combine(target_date, time(hour, minute)) + timedelta(minutes=offset_minutes)
    return naive.replace(tzinfo=tz)


def _resolve_clock(
    hour: int,
    minute: int,
    offset_minutes: int,
    now: datetime,
    target_date: date | None,
    weekday: int | None,
    part: str,
    explicit_ampm: bool,
    exact: bool = False,
) -> tuple[datetime, date | None]:
    if explicit_ampm and (hour < 1 or hour > 12):
        raise BadTime(f"{hour}:{minute:02d}")
    if (hour, minute) == (24, 0):      # "alle 24" is midnight
        hour, exact = 0, True
    if hour > 23 or minute > 59 or abs(offset_minutes) >= 60:
        raise BadTime(f"{hour}:{minute:02d}")

    said = hour
    if part == "am" and hour == 12:
        hour = 0
    elif part == "pm" and 1 <= hour <= 11:
        hour += 12

    tz = now.tzinfo
    if target_date is not None:
        if exact and hour == 0:       # midnight closes the day it's said with
            return _wall_time(target_date + timedelta(days=1), 0, minute, offset_minutes, tz), target_date
        when = _wall_time(target_date, hour, minute, offset_minutes, tz)
        if when < now and target_date == now.date() and said <= NIGHT_ENDS:      # "tonight at 1" is still to come
            when = _wall_time(target_date + timedelta(days=1), said, minute, offset_minutes, tz)
        return when, target_date

    if weekday is not None:
        delta = (weekday - now.weekday()) % 7
        d = now.date() + timedelta(days=delta)
        if exact and hour == 0:
            return _wall_time(d + timedelta(days=1), 0, minute, offset_minutes, tz), d
        candidate = _wall_time(d, hour, minute, offset_minutes, tz)
        if delta == 0 and candidate <= now:
            d = d + timedelta(days=7)
            candidate = _wall_time(d, hour, minute, offset_minutes, tz)
        return candidate, d

    # No explicit day: pick today if still ahead; a bare 1..11 already past tries p.m. today first.
    candidate = _wall_time(now.date(), hour, minute, offset_minutes, tz)
    if candidate > now:
        return candidate, None

    if not part and not exact and 1 <= hour <= 11:
        pm_candidate = _wall_time(now.date(), hour + 12, minute, offset_minutes, tz)
        if pm_candidate > now:
            return pm_candidate, None

    return _wall_time(now.date() + timedelta(days=1), hour, minute, offset_minutes, tz), None


def _drop_connectors(text: str, grammar: Grammar) -> str:
    s = " ".join(text.split()).strip(_PUNCT)
    # Drop at most two leading connectors/greetings (e.g. "ok, e ...") without looping unboundedly.
    for _ in range(2):
        nxt = grammar.connectors.sub("", s).strip(_PUNCT)
        if nxt == s:
            break
        s = nxt
    return s


def _clean_place(text: str, grammar: Grammar) -> str:
    s = _drop_connectors(text, grammar)
    s = grammar.filler.sub("", s).strip(_PUNCT)
    if grammar.zone is not None:
        s = grammar.zone.sub("", s).strip(_PUNCT)
    s = grammar.prep.sub("", s).strip(_PUNCT)
    if grammar.zone is not None:
        s = grammar.zone.sub("", s).strip(_PUNCT)
    return s


def _to_home(place: str, grammar: Grammar) -> str:
    return HOME if place and grammar.home.fullmatch(place) else place


def parse(
    text: str,
    now: datetime,
    grammar: Grammar,
    day: date | None = None,
    part: str = "",
) -> Ask | None:
    """day, part: what was already said before, for a sentence that gives none."""
    if not any(ch.isalnum() for ch in text):
        return None

    s = " ".join(text.split()).strip(_PUNCT)
    when: datetime | None = None
    arrive = True

    # 1. Relative elapsed times always mean "leave in ..." and cross DST in real UTC time.
    if m := grammar.relative.search(s):
        if m.group("half"):
            wait = 30
        elif m.group("one_hour"):
            wait = 60
        else:
            wait = int(m.group("mins")) if m.group("mins") else 60 * int(m.group("hours"))
        if wait > LONGEST_WAIT:
            raise BadTime(m.group())
        delta = timedelta(minutes=wait)
        if now.tzinfo is not None:
            when = (now.astimezone(timezone.utc) + delta).astimezone(now.tzinfo)
        else:
            when = now + delta
        arrive = False
        s = _strip_match(s, m)

    # 2. Explicit departure verb ("parto", "leaving").
    if m := grammar.leave.search(s):
        arrive = False
        s = _strip_match(s, m)

    # 3. Day and part-of-day expressions.
    said_day: date | None = None
    weekday: int | None = None
    said_part = ""

    if m := grammar.day.search(s):
        if raw_day := m.group("day"):
            key = _norm(raw_day)
            said_day = now.date() + timedelta(days=grammar.day_offsets[key])
            if key in grammar.parts:
                said_part = grammar.parts[key]
        elif raw_wd := m.group("weekday"):
            weekday = grammar.weekdays[_norm(raw_wd)]
        if raw_part := m.group("part"):
            said_part = grammar.parts[_norm(raw_part)]
        s = _strip_match(s, m)

    if m := grammar.part.search(s):
        said_part = grammar.parts[_norm(m.group("part"))]
        s = _strip_match(s, m)

    # Prior day/part apply only when this sentence did not name its own day/part.
    eff_day = said_day if (said_day is not None or weekday is not None) else day
    eff_part = said_part or ("" if (said_day is not None or weekday is not None) else part)

    # 4. Clock times (only if no relative time was matched).
    resolved_day = said_day
    if when is None:
        if m := grammar.named_time.search(s):
            hour = grammar.named_hours[_norm(m.group("name"))]
            when, resolved_day = _resolve_clock(hour, 0, 0, now, eff_day, weekday, "", False, exact=True)
            s = _strip_match(s, m)
        else:
            for pattern in grammar.clock_times:
                if m := pattern.search(s):
                    gd = m.groupdict()
                    hour = _parse_number(gd["hour"], grammar.hour_words)
                    minute = int(gd["minute"]) if gd.get("minute") is not None else 0
                    offset = 0
                    if gd.get("add"):
                        offset = _parse_number(gd["add"], grammar.minute_words)
                    elif gd.get("sub"):
                        offset = -_parse_number(gd["sub"], grammar.minute_words)
                    ampm = (gd.get("ampm") or "").lower()
                    if ampm:
                        said_part = ampm
                        eff_part = ampm
                    when, resolved_day = _resolve_clock(
                        hour, minute, offset, now, eff_day, weekday, eff_part, bool(ampm)
                    )
                    s = _strip_match(s, m)
                    break

        if when is None:
            if m := _BARE_COLON_RE.search(s):
                hour, minute = int(m.group("hour")), int(m.group("minute"))
                when, resolved_day = _resolve_clock(hour, minute, 0, now, eff_day, weekday, eff_part, False)
                s = _strip_match(s, m)
            else:
                # Whole text that is only a number 0-23 or clock time after dropping leading connectors.
                rem = _drop_connectors(s, grammar)
                if m := _WHOLE_TIME_RE.match(rem):
                    hour = int(m.group("hour"))
                    raw_min = m.group("minute")
                    if raw_min is not None or hour <= 23:
                        minute = int(raw_min) if raw_min is not None else 0
                        when, resolved_day = _resolve_clock(hour, minute, 0, now, eff_day, weekday, eff_part, False)
                        s = ""

    # Compute the date for a weekday said without a clock time.
    if weekday is not None and resolved_day is None:
        delta = (weekday - now.weekday()) % 7
        resolved_day = now.date() + timedelta(days=delta)

    out_day = resolved_day if (said_day is not None or weekday is not None) else None

    # 5. Extract origin and destination, keeping original letter case.
    s = _drop_connectors(s, grammar)
    s = grammar.filler.sub("", s).strip(_PUNCT)

    origin = ""
    dest = ""
    if s:
        if m := grammar.from_to.match(s):
            origin = _clean_place(m.group("origin"), grammar)
            dest = _clean_place(m.group("dest"), grammar)
        elif grammar.dest_from is not None and (m := grammar.dest_from.match(s)):
            dest = _clean_place(m.group("dest"), grammar)
            origin = _clean_place(m.group("origin"), grammar)
        elif m := grammar.only_from.match(s):
            origin = _clean_place(m.group("origin"), grammar)
        else:
            dest = _clean_place(s, grammar)

    return Ask(
        dest=_to_home(dest, grammar),
        when=when,
        arrive=arrive,
        origin=_to_home(origin, grammar),
        day=out_day,
        part=said_part,
    )


def _leftover(ask: Ask) -> int:
    return (0 if ask.dest == HOME else len(ask.dest)) + (0 if ask.origin == HOME else len(ask.origin))


def read(
    text: str,
    now: datetime,
    chosen: str,
    day: date | None = None,
    part: str = "",
) -> Ask | None:
    """The chosen language first; another one when it explains more of the sentence."""
    best = parse(text, now, GRAMMARS[chosen], day=day, part=part)
    if best is None:
        return None
    best_score = _leftover(best)
    for lang, grammar in GRAMMARS.items():
        if lang == chosen:
            continue
        other = parse(text, now, grammar, day=day, part=part)
        if other is not None and _leftover(other) < best_score:
            best = other
            best_score = _leftover(other)
    return best
