from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone, tzinfo
from typing import NamedTuple
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

ROME = ZoneInfo("Europe/Rome")
AGREE = 4


class Reading(NamedTuple):
    source: str
    delay: int | None = None
    cancelled: bool = False


@dataclass(frozen=True)
class City:
    name: str
    lat: float
    lon: float
    tz: str = "Europe/Rome"
    area: str = ""


def _resolve_tz(tz: str | tzinfo) -> tzinfo:
    if isinstance(tz, tzinfo):
        return tz
    if not isinstance(tz, str) or not tz:
        return ROME
    try:
        return ZoneInfo(tz)
    except (ZoneInfoNotFoundError, ValueError, KeyError, OSError):      # OSError: a name too long, or a folder
        return ROME


def local(t: datetime, tz: str | tzinfo) -> datetime:
    """Attach the fixed UTC offset valid in tz at instant t so subtraction stays exact across DST."""
    in_tz = t.astimezone(_resolve_tz(tz))
    offset = in_tz.utcoffset() or timedelta(0)
    return in_tz.replace(tzinfo=timezone(offset))


def believable(minutes: int | None) -> int | None:
    """A delay of more than a day is a mistake of the service: better to know nothing."""
    return minutes if minutes is not None and abs(minutes) <= 24 * 60 else None


def combine(readings: Sequence[Reading]) -> tuple[int | None, int | None, bool, bool]:
    """Combine ordered source readings into (delay, low, cancelled, maybe_cancelled)."""
    active = [r for r in readings if r.delay is not None or r.cancelled]
    cancelled = bool(active) and all(r.cancelled for r in active)
    maybe_cancelled = not cancelled and any(r.cancelled for r in active)

    numbers = [r.delay for r in readings if r.delay is not None]
    if not numbers:
        return None, None, cancelled, maybe_cancelled

    # Early (negative) delays compare as 0 when judging agreement.
    clamped = [max(0, n) for n in numbers]
    if max(clamped) - min(clamped) <= AGREE:
        return numbers[0], None, cancelled, maybe_cancelled
    return max(numbers), min(numbers), cancelled, maybe_cancelled


@dataclass(frozen=True)
class Place:
    name: str
    lat: float
    lon: float
    area: str = ""
    stop_id: str = ""


@dataclass(frozen=True)
class Leg:
    mode: str
    line: str
    start: datetime
    end: datetime
    origin: str
    dest: str
    headsign: str = ""
    origin_id: str = ""
    dest_id: str = ""
    train: int | None = None
    delay: int | None = None
    cancelled: bool = False
    at: tuple[float, float] | None = None   # where it starts, to look for another way from there
    trip_id: str = ""
    track: str = ""
    readings: tuple[Reading, ...] = ()
    low: int | None = None
    maybe_cancelled: bool = False
    unlisted: bool = False
    seen: tuple[str, ...] = ()
    alerts: tuple[str, ...] = ()


@dataclass(frozen=True)
class Trip:
    legs: tuple[Leg, ...]

    @property
    def leave(self) -> datetime:
        return self.legs[0].start

    @property
    def arrive(self) -> datetime:
        return self.legs[-1].end

    @property
    def rides(self) -> tuple[Leg, ...]:
        return tuple(leg for leg in self.legs if leg.mode != "WALK")


@dataclass(frozen=True)
class Departure:
    line: str
    mode: str
    headsign: str
    when: datetime
    stop_id: str = ""
    train: int | None = None
    delay: int | None = None
    cancelled: bool = False
    readings: tuple[Reading, ...] = ()
    low: int | None = None
    maybe_cancelled: bool = False
    track: str = ""


@dataclass(frozen=True)
class Lesson:
    """A lesson or an exam. The hours are the ones of the place where it is."""
    title: str
    start: datetime
    end: datetime
    room: str = ""      # "3.1.4", as it was written. Empty: the calendar only gives a place
    spot: str = ""      # what the bot has to find on the map: the building "3", or an address


@dataclass(frozen=True)
class Reply:
    """One answer of the bot. After a tap it can change the tapped message instead of adding a new one."""
    text: str = ""                  # HTML. Empty: only the buttons change (with `edit`) or nothing but the toast
    buttons: tuple | list = ()      # rows of (label, data)
    edit: bool = False              # change the tapped message
    menu: bool = False              # also show the fixed buttons and the commands, in the current language
    toast: str = ""                 # a short note over the chat, after a tap. Plain text


class Unavailable(Exception):
    """Raised when an external service cannot answer; str(e) is the service name."""
