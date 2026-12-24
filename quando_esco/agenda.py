"""Read .ics calendars into Lesson objects, optionally in an isolated subprocess."""

from datetime import datetime, timedelta, timezone, tzinfo
import html
import json
import os
from pathlib import Path
import re
import resource
import subprocess
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from quando_esco.model import ROME, Lesson, local

MAX_BYTES = 5_000_000
AHEAD = timedelta(days=370)
MOST = 3000
TIME_LIMIT = 40  # seconds
MEMORY_LIMIT = 160_000_000  # bytes. 5000 events take about 100 MB; a file made to explode takes gigabytes

_MAX_LESSON = timedelta(hours=14)
_EXPLODING_FREQ = frozenset({"SECONDLY", "MINUTELY", "HOURLY"})

_HTML_BREAK_RE = re.compile(r"<(?:br\s*/?|/(?:p|div|li|tr|h[1-6]))\s*>", re.I)
_HTML_TAG_RE = re.compile(r"<[^>]+>")

_URL_RE = re.compile(r"https?://|www\.|\b\S+\.(?:zoom\.us|teams\.microsoft\.com|webex\.com|meet\.google\.com)\b", re.I)
_ONLINE_RE = re.compile(r"\b(?:online|zoom|teams|webex|meet|virtuale)\b", re.I)

# Match room keywords ("Aula: B.1.2", "AULA PRIMO PIANO B.0.2", "Room: 101", "Aula Magna").
_ROOM_RE = re.compile(
    r"\b(?P<kw>aul[ae]|classroom|room)\b(?P<sep>\s*[:\-]\s*|\s+)(?P<val>[^/\n;|]+)",
    re.I,
)
# Dotted room codes like "B.0.2", "3.1.4", "21.S.2", "6.02", "BL.27.1.2" (must contain a digit).
_DOT_CODE_RE = re.compile(r"\b(?=[A-Za-z0-9.]*\d)[A-Za-z0-9]+(?:\.[A-Za-z0-9]+)+\b")
_ROOM_PREFIX_RE = re.compile(r"^(?:aul[ae]|classroom|room)\s*[:\-]?\s*", re.I)


class NotACalendar(Exception):
    """Raised when input bytes are not a readable .ics calendar."""


def _collapse(text: str) -> str:
    return " ".join(text.split())


def _html_to_text(raw: str) -> str:
    text = _HTML_BREAK_RE.sub("\n", raw)
    text = _HTML_TAG_RE.sub(" ", text)
    text = html.unescape(text).replace("\xa0", " ")
    return text


def _is_online(text: str) -> bool:
    return bool(_URL_RE.search(text) or _ONLINE_RE.search(text))


def _valid_zone(name: str | None) -> ZoneInfo | None:
    if not name:
        return None
    try:
        return ZoneInfo(name.strip())
    except (ZoneInfoNotFoundError, ValueError, KeyError, OSError):
        return None


def _is_utc(tzi: tzinfo | None) -> bool:
    if tzi is None:
        return False
    if tzi is timezone.utc:
        return True
    return getattr(tzi, "key", None) in {"UTC", "Etc/UTC", "GMT", "Etc/GMT"}


def _to_local(dt: datetime, fallback: ZoneInfo) -> datetime:
    if dt.tzinfo is None:
        return local(dt.replace(tzinfo=fallback), fallback)
    if _is_utc(dt.tzinfo):
        return local(dt, fallback)
    return local(dt, dt.tzinfo)


def _extract_rooms(text: str) -> list[str]:
    rooms: list[str] = []
    seen: set[str] = set()
    for line in text.splitlines():
        for m in _ROOM_RE.finditer(line):
            kw = m.group("kw").lower()
            sep = m.group("sep")
            val = _collapse(m.group("val")).strip(" .,:;-")
            if not val or _is_online(val):
                continue

            codes = _DOT_CODE_RE.findall(val)
            if codes:
                candidates = codes
            else:
                # "room" alone requires ":" or a digit so prose like "the room was nice" is ignored.
                if kw == "room" and ":" not in sep and not any(ch.isdigit() for ch in val):
                    continue
                # "in aula si parla di ..." is prose too: a name of a room is short.
                if not sep.strip() and len(val.split()) > 3 and not any(ch.isdigit() for ch in val):
                    continue
                if kw == "aula" and val.lower().startswith("magna") and (
                    len(val) == 5 or not val[5].isalnum()
                ):
                    candidates = ["Aula Magna"]
                else:
                    candidates = [val]

            for cand in candidates:
                cand = cand.strip(" .,:;-")
                if not cand or _is_online(cand):
                    continue
                key = cand.lower()
                if key not in seen:
                    seen.add(key)
                    rooms.append(cand)
    return rooms


def _format_room(rooms: list[str]) -> str:
    if not rooms:
        return ""
    joined = ", ".join(rooms)
    return joined[:40].strip(" ,")


def _location_is_only_room(loc: str, room: str) -> bool:
    if not room:
        return False
    stripped = _ROOM_PREFIX_RE.sub("", loc).strip(" .,:;-")
    if stripped.lower() == room.lower():
        return True
    # Also treat multi-room locations like "AULA: 8.0.2 / AULA: 20.0.4" as only rooms.
    leftover = _ROOM_RE.sub("", loc)
    return not any(ch.isalnum() for ch in leftover)


def building(room: str) -> str:
    """Extract the building identifier from a room code."""
    first = room.split(",", 1)[0].strip()
    if not first:
        return ""
    if "." not in first:
        return first
    parts = first.split(".")
    # Campus-prefixed codes like "BL.27.1.2" keep "BL.27" (campus + building).
    if len(parts) >= 4 and parts[0].isalpha() and parts[1].isdigit():
        return f"{parts[0]}.{parts[1]}".upper()
    return parts[0].upper()


def _has_exploding_rrule(component) -> bool:
    rrule = component.get("RRULE")
    if not rrule:
        return False
    rules = rrule if isinstance(rrule, list) else [rrule]
    for rule in rules:
        try:
            freqs = rule.get("FREQ")
        except AttributeError:
            continue
        if not freqs:
            continue
        if isinstance(freqs, str):
            freqs = [freqs]
        if any(str(f).upper() in _EXPLODING_FREQ for f in freqs):
            return True
    return False


def _precheck(data: bytes) -> None:
    if not data or len(data) > MAX_BYTES or b"BEGIN:VCALENDAR" not in data.upper():
        raise NotACalendar("not a valid calendar")


def lessons(data: bytes, now: datetime, tz: str) -> list[Lesson]:
    """Parse .ics bytes into upcoming Lesson objects in [now, now + AHEAD]."""
    _precheck(data)

    # Imported lazily so the bot's main process never loads the calendar libraries.
    import icalendar
    import recurring_ical_events

    try:
        cal = icalendar.Calendar.from_ical(data)
    except Exception as exc:
        raise NotACalendar("could not parse calendar") from exc

    if getattr(cal, "name", "") != "VCALENDAR":
        raise NotACalendar("not a VCALENDAR")

    raw_x_tz = cal.get("X-WR-TIMEZONE")
    x_zone = _valid_zone(str(raw_x_tz)) if raw_x_tz is not None else None
    if raw_x_tz is not None and x_zone is None:
        # Remove invalid X-WR-TIMEZONE so recurring_ical_events does not choke on it.
        del cal["X-WR-TIMEZONE"]
    fallback_zone = x_zone or _valid_zone(tz) or ROME

    # Drop VEVENTs with sub-daily RRULEs before expansion so they cannot explode.
    cal.subcomponents = [
        comp
        for comp in cal.subcomponents
        if not (getattr(comp, "name", "") == "VEVENT" and _has_exploding_rrule(comp))
    ]

    now_aware = now if now.tzinfo is not None else now.replace(tzinfo=fallback_zone)
    window_start = now_aware.astimezone(fallback_zone) - timedelta(days=1)
    window_end = now_aware.astimezone(fallback_zone) + AHEAD + timedelta(days=1)

    try:
        events = recurring_ical_events.of(cal, skip_bad_series=True).between(window_start, window_end)
    except Exception as exc:
        raise NotACalendar("could not expand calendar events") from exc

    cutoff = now_aware + AHEAD
    dedup: dict[tuple[str, datetime, datetime], Lesson] = {}

    for ev in events:
        try:
            status = str(ev.get("STATUS", "")).strip().upper()
            if status == "CANCELLED":
                continue

            raw_start = ev.decoded("DTSTART", None)
            if not isinstance(raw_start, datetime):
                # Drop all-day (date-only) or dateless events.
                continue

            raw_end = ev.decoded("DTEND", None)
            if raw_end is None:
                duration = ev.decoded("DURATION", None)
                if isinstance(duration, timedelta):
                    raw_end = raw_start + duration
            if not isinstance(raw_end, datetime):
                continue

            start = _to_local(raw_start, fallback_zone)
            end = _to_local(raw_end, fallback_zone)

            length = end - start
            if length <= timedelta(0) or length > _MAX_LESSON:
                continue
            if end <= now_aware or start > cutoff:
                continue

            desc_text = _html_to_text(str(ev.get("DESCRIPTION", "") or ""))
            loc_text = _collapse(_html_to_text(str(ev.get("LOCATION", "") or "")))

            rooms = _extract_rooms(desc_text)
            if not rooms and loc_text:
                rooms = _extract_rooms(loc_text)
            room = _format_room(rooms)

            place = ""
            if loc_text and not _is_online(loc_text) and not _location_is_only_room(loc_text, room):
                place = loc_text[:120].strip()

            if not room and not place:
                continue

            spot = place if place else building(room)
            title = _collapse(str(ev.get("SUMMARY", "") or ""))[:80].strip()

            lesson = Lesson(title=title, start=start, end=end, room=room, spot=spot)
            key = (lesson.title, lesson.start, lesson.end)
            prev = dedup.get(key)
            if prev is None or (not prev.room and lesson.room):
                dedup[key] = lesson
        except Exception:
            # One malformed event must not lose the rest of the calendar.
            continue

    result = sorted(dedup.values(), key=lambda item: (item.start, item.end, item.title))
    return result[:MOST]


def read(data: bytes, now: datetime, tz: str) -> list[Lesson]:
    """Read .ics bytes in an isolated subprocess with a hard time limit."""
    _precheck(data)
    root = Path(__file__).resolve().parent.parent
    try:
        proc = subprocess.run(
            [sys.executable, "-m", "quando_esco.agenda", now.isoformat(), tz],
            input=data,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=TIME_LIMIT,
            cwd=str(root),
            env={"PATH": os.environ.get("PATH", ""), "PYTHONDONTWRITEBYTECODE": "1"},  # not the bot's token
        )
    except (subprocess.TimeoutExpired, OSError) as exc:
        raise NotACalendar("calendar reader failed") from exc

    if proc.returncode != 0:
        raise NotACalendar("calendar reader failed")

    try:
        raw = json.loads(proc.stdout.decode("utf-8"))
        return [
            Lesson(
                title=item["title"],
                start=datetime.fromisoformat(item["start"]),
                end=datetime.fromisoformat(item["end"]),
                room=item["room"],
                spot=item["spot"],
            )
            for item in raw
        ]
    except (UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        raise NotACalendar("invalid calendar reader output") from exc


def _main() -> None:
    if len(sys.argv) != 3:
        raise SystemExit(2)
    resource.setrlimit(resource.RLIMIT_DATA, (MEMORY_LIMIT, MEMORY_LIMIT))
    try:
        now = datetime.fromisoformat(sys.argv[1])
        tz = sys.argv[2]
        data = sys.stdin.buffer.read(MAX_BYTES + 1)
        items = lessons(data, now, tz)
    except Exception:
        raise SystemExit(1)

    payload = [
        {
            "title": item.title,
            "start": item.start.isoformat(),
            "end": item.end.isoformat(),
            "room": item.room,
            "spot": item.spot,
        }
        for item in items
    ]
    sys.stdout.write(json.dumps(payload))


if __name__ == "__main__":
    _main()
