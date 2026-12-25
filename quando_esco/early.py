"""The two days of the year on which ATM, in Milan, stops early.

On 25 December and 1 May metro, trams and buses run from about 7:00 to 19:30, with no night buses in the nights before and after.
The timetables that are published get it right for some lines only: the others would send somebody out for a ride that isn't there."""
import re
from datetime import date, datetime, time, timedelta

DAYS = {(12, 25), (5, 1)}
OVER = time(20, 0)                     # with some room: the last rides leave their first stop at about 19:30
MORNING, NIGHT = time(6, 30), time(2, 0)
NEXT_MORNING = time(5, 0)

_ATM = "it-Lombardia-ATM_"             # in the name of each of its rides
_NIGHT_BUS = re.compile(r"NM?\d+")
_MILAN, _AROUND = (45.464, 9.19), (0.13, 0.19)      # about 15 km


def day(t: datetime) -> tuple[int, int] | None:
    """(month, day) of the short day an hour belongs to, with the night after it. None on all the others."""
    d: date = t.date() - timedelta(days=t.time() < NEXT_MORNING and _short(t.date() - timedelta(days=1)))
    return (d.month, d.day) if _short(d) else None


def near(lat: float, lon: float) -> bool:
    return abs(lat - _MILAN[0]) < _AROUND[0] and abs(lon - _MILAN[1]) < _AROUND[1]


def over(t: datetime) -> datetime | None:
    """When ATM stops on that day, if it is a short one and it hasn't stopped yet."""
    end = datetime.combine(t.date(), OVER, tzinfo=t.tzinfo)
    return end if _short(t.date()) and t < end else None


def gone(trip_id: object, line: str, start: datetime) -> bool:
    """A ride that is in the timetable and not in the street."""
    if not isinstance(trip_id, str) or _ATM not in trip_id:
        return False
    at = start.time()
    if _short(start.date()):
        return at >= OVER or at < MORNING and (at >= NIGHT or bool(_NIGHT_BUS.fullmatch(line)))
    return at < NEXT_MORNING and _short(start.date() - timedelta(days=1))


def _short(d: date) -> bool:
    return (d.month, d.day) in DAYS
