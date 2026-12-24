from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
import re


@dataclass(frozen=True)
class Ask:
    dest: str
    when: datetime | None = None
    arrive: bool = True
    origin: str = ""


class BadTime(Exception):
    """Raised when the text contains an impossible clock time."""


_WEEKDAYS = {
    "lunedi": 0,
    "lunedì": 0,
    "martedi": 1,
    "martedì": 1,
    "mercoledi": 2,
    "mercoledì": 2,
    "giovedi": 3,
    "giovedì": 3,
    "venerdi": 4,
    "venerdì": 4,
    "sabato": 5,
    "domenica": 6,
}

_REL_MIN_RE = re.compile(r"\b(?:tra|fra)\s+(\d+)\s*(?:minuti|minuto|min)\b", re.I)
_REL_HALF_RE = re.compile(r"\b(?:tra|fra)\s+mezz['’]?\s*ora\b", re.I)
_REL_ONE_HOUR_RE = re.compile(r"\b(?:tra|fra)\s+un['’]?\s*ora\b", re.I)
_REL_HOURS_RE = re.compile(r"\b(?:tra|fra)\s+(\d+)\s*(?:ore|ora)\b", re.I)

_LEAVE_RE = re.compile(r"\b(?:parto|partendo)\b", re.I)

_DAY_RE = re.compile(
    r"\b(domani|oggi|stasera|luned[iì]|marted[iì]|mercoled[iì]|gioved[iì]|venerd[iì]|sabato|domenica)\b",
    re.I,
)

_NAMED_TIME_RE = re.compile(
    r"\b(?:(?:alle|a|ore|per\s+le|entro\s+le)\s+)?(mezzanotte|mezzogiorno)\b",
    re.I,
)

_CUED_TIME_RE = re.compile(
    r"\b(?:alle\s+ore|alle|ore|per\s+le|entro\s+le|verso\s+le)\s+(\d{1,2})"
    r"(?:[:.,](\d{2}))?"
    r"(?:\s+e\s+(mezza|mezzo|un\s+quarto|tre\s+quarti|\d{2}))?"
    r"(?:\s+di\s+(mattina|pomeriggio|sera|notte))?\b",
    re.I,
)

_BARE_TIME_RE = re.compile(r"\b(\d{1,2}):(\d{2})\b")

_DA_A_RE = re.compile(
    r"^da\s+(.+?)\s+(?:a|ai|al|alla|all['’]|alle|agli|in|per|verso)\s+(.+)$",
    re.I,
)

_FILLER_RE = re.compile(
    r"^(?:devo\s+andare|voglio\s+andare|come\s+arrivo|come\s+vado|torno|tornare|andare|vado)\s+",
    re.I,
)
_ZONE_RE = re.compile(r"^(?:in\s+zona|zona)\s+", re.I)
_PREP_RE = re.compile(r"^(?:ai|al|alla|all['’]|alle|agli|a|in|per|verso)\s+", re.I)


def _strip_match(text: str, match: re.Match[str]) -> str:
    return (text[: match.start()] + " " + text[match.end() :]).strip()


def _resolve_clock(
    hour: int,
    minute: int,
    now: datetime,
    target_date: date | None,
    weekday: int | None,
    period: str | None,
) -> datetime:
    if hour > 23 or minute > 59:
        raise BadTime(f"{hour}:{minute:02d}")

    if period == "pm" and 1 <= hour <= 11:
        hour += 12

    tz = now.tzinfo
    if target_date is not None:
        return datetime.combine(target_date, time(hour, minute), tzinfo=tz)

    if weekday is not None:
        delta = (weekday - now.weekday()) % 7
        candidate = datetime.combine(now.date() + timedelta(days=delta), time(hour, minute), tzinfo=tz)
        if delta == 0 and candidate <= now:
            candidate = datetime.combine(now.date() + timedelta(days=7), time(hour, minute), tzinfo=tz)
        return candidate

    # No explicit day: pick today if still ahead; for bare 1..11 hours try PM today first.
    candidate = datetime.combine(now.date(), time(hour, minute), tzinfo=tz)
    if candidate > now:
        return candidate

    if period is None and 1 <= hour <= 11:
        pm_candidate = datetime.combine(now.date(), time(hour + 12, minute), tzinfo=tz)
        if pm_candidate > now:
            return pm_candidate

    return datetime.combine(now.date() + timedelta(days=1), time(hour, minute), tzinfo=tz)


def _clean_place(text: str) -> str:
    s = re.sub(r"\s+", " ", text).strip(" ?!.,;:")
    s = _FILLER_RE.sub("", s).strip()
    s = _ZONE_RE.sub("", s).strip()
    # Keep "da ..." intact for origin/destination splitting.
    if not re.match(r"^da\s+", s, re.I):
        s = _PREP_RE.sub("", s).strip()
    s = _ZONE_RE.sub("", s).strip()
    return s


def parse(text: str, now: datetime) -> Ask | None:
    s = re.sub(r"\s+", " ", text).strip(" ?!.,;:")
    s = re.sub(r"\ball['’]\s*una\b", "alle 1", s, flags=re.I)
    if not s:
        return None

    when: datetime | None = None
    arrive = True

    # 1. Relative times always mean "leave in ...".
    if m := _REL_MIN_RE.search(s):
        when = now + timedelta(minutes=int(m.group(1)))
        arrive = False
        s = _strip_match(s, m)
    elif m := _REL_HALF_RE.search(s):
        when = now + timedelta(minutes=30)
        arrive = False
        s = _strip_match(s, m)
    elif m := _REL_ONE_HOUR_RE.search(s):
        when = now + timedelta(hours=1)
        arrive = False
        s = _strip_match(s, m)
    elif m := _REL_HOURS_RE.search(s):
        when = now + timedelta(hours=int(m.group(1)))
        arrive = False
        s = _strip_match(s, m)

    # 2. Explicit departure verb ("parto", "partendo").
    if m := _LEAVE_RE.search(s):
        arrive = False
        s = _strip_match(s, m)

    # 3. Day expressions ("domani", "stasera", weekday).
    target_date: date | None = None
    weekday: int | None = None
    period: str | None = None

    if m := _DAY_RE.search(s):
        word = m.group(1).lower()
        if word == "domani":
            target_date = now.date() + timedelta(days=1)
        elif word == "oggi":
            target_date = now.date()
        elif word == "stasera":
            target_date = now.date()
            period = "pm"
        else:
            weekday = _WEEKDAYS[word]
        s = _strip_match(s, m)

    # 4. Clock times (only if no relative time was matched).
    if when is None:
        if m := _NAMED_TIME_RE.search(s):
            hour = 0 if m.group(1).lower() == "mezzanotte" else 12
            when = _resolve_clock(hour, 0, now, target_date, weekday, "exact")
            s = _strip_match(s, m)
        elif m := _CUED_TIME_RE.search(s):
            hour = int(m.group(1))
            minute = int(m.group(2)) if m.group(2) is not None else 0
            frac = (m.group(3) or "").lower()
            if frac in ("mezza", "mezzo"):
                minute = 30
            elif frac == "un quarto":
                minute = 15
            elif frac == "tre quarti":
                minute = 45
            elif frac:
                minute = int(frac)
            part = (m.group(4) or "").lower()
            if part in ("mattina", "notte"):
                period = "am"
            elif part in ("pomeriggio", "sera"):
                period = "pm"
            when = _resolve_clock(hour, minute, now, target_date, weekday, period)
            s = _strip_match(s, m)
        elif m := _BARE_TIME_RE.search(s):
            hour = int(m.group(1))
            minute = int(m.group(2))
            when = _resolve_clock(hour, minute, now, target_date, weekday, period)
            s = _strip_match(s, m)

    # 5. Extract origin and destination, keeping original letter casing.
    s = _clean_place(s)
    if not s:
        return None

    origin = ""
    dest = s
    if m := _DA_A_RE.match(s):
        origin = m.group(1).strip()
        dest = _clean_place(m.group(2))

    if not dest:
        return None
    if when is None and (target_date not in (None, now.date()) or weekday is not None or period):
        raise BadTime("a day without an hour")   # "Isola domani" isn't "Isola now"

    return Ask(dest=dest, when=when, arrive=arrive, origin=origin)
