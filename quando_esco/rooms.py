"""Which rooms of the Politecnico di Milano are booked, and for what: its public page, one campus and one day at a time.

It's the only place where a lesson moved or cancelled after the calendar was saved can be seen. It knows nothing of
holidays, when every room looks free, nor of doors: a room that isn't booked may be locked.
The page also has the names of the teachers: nothing of it is saved."""
import html
import re
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta

from . import web
from .model import ROME, Place, Unavailable
from .tools import distance, plain

URL = ("https://onlineservices.polimi.it/spazi/spazi/controller/OccupazioniGiornoEsatto.do?csic={campus}&categoria=D&tipologia=tutte"
       "&giorno_day={day.day}&giorno_month={day.month}&giorno_year={day.year}&jaf_giorno_date_format=dd%2FMM%2Fyyyy&evn_visualizza=")
CAMPUSES = {"MIA": Place("Città Studi", 45.4785, 9.2285), "MIB": Place("Bovisa", 45.5035, 9.1590)}
NEAR = 2000                            # metres
WAIT = 8                               # seconds
FRESH = timedelta(minutes=15)
QUARTER = timedelta(minutes=15)        # one column of the page
SHUTS = time(21)                       # the page ends here too, but for the days with an event in the evening
HARDLY_ANY = 0.05                      # rooms booked at least once: with less than this it's a holiday

_ROW = re.compile(r'<tr class="normalRow">(.*?)</tr>', re.S)
_ROOM = re.compile(r'class="data">\s*\S+\s+([\d/]+)\s*</td>.*?class="dove">\s*<a title\s*="([^"]*)"[^>]*>(.*?)</a>\s*</td>(.*)', re.S)
_CELL = re.compile(r'<td class="(slot|empty)[^"]*"(?:\s+colspan="(\d+)")?[^>]*>(?:\s*<a title="([^"]*)")?')
_BUILDING = re.compile(r"\bEdificio\s+([\w.]+)")
_HEAD = re.compile(r'class="innerOrario" colspan="(\d+)">\s*(?:(\d\d):(\d\d))?')


@dataclass(frozen=True)
class Booking:
    start: datetime
    end: datetime
    what: str              # "Vedi dettagli: ANALISI MATEMATICA 1 099001 - ROSSI MARIO", or only that it's taken


@dataclass(frozen=True)
class Room:
    name: str
    building: str
    bookings: list = field(default_factory=list)

    def taken(self, start, end):
        return [b for b in self.bookings if b.start < end and start < b.end]


@dataclass(frozen=True)
class Page:
    rooms: dict            # {name: Room}, in the order of the page
    opens: datetime
    closes: datetime
    read_at: datetime

    @property
    def empty(self):
        return sum(bool(r.bookings) for r in self.rooms.values()) < len(self.rooms) * HARDLY_ANY

    def find(self, name):
        """"2.2.5" is also "2.2.5 - VIRTUAL LAB"."""
        found = [r for r in self.rooms.values() if plain(name) and plain(name) in (plain(r.name), plain(r.name.split(" - ")[0]))]
        return found[0] if len(found) == 1 else None

    def find_all(self, names):
        """For a lesson in "3.1.4, 3.1.5". Empty if one of them isn't here."""
        found = [self.find(name) for name in names.split(",")]
        return found if all(found) else []

    def free(self, start, end):
        """[(Room, until when)]: not booked from start to end."""
        if start < self.opens or end > self.closes:
            return []
        return [(r, min((b.start for b in r.bookings if b.start >= end), default=self.closes))
                for r in sorted(self.rooms.values(), key=in_order) if not r.taken(start, end)]

    def held(self, title, start, end):
        """The room of the course with that title. None if it isn't exactly one: big courses are held for more groups at once."""
        words = set(plain(title).split())
        found = [r for r in self.rooms.values() if any(words <= set(plain(b.what).split()) for b in r.taken(start, end))]
        return found[0] if words and len(found) == 1 else None


def in_order(room):
    """3.1.2 before 3.1.11."""
    return [(not x.isdecimal(), int(x) if x.isdecimal() else 0, x) for x in re.findall(r"\d{1,9}|\D+", room.name)]


def campus_near(place):
    code = min(CAMPUSES, key=lambda c: distance(CAMPUSES[c], place)) if place else None
    return code if code and distance(CAMPUSES[code], place) < NEAR else None


class Rooms:
    name = "Politecnico di Milano"

    def __init__(self, now, get_text=web.get_text):
        self.now, self.get_text, self.pages = now, get_text, {}

    def page(self, campus, day):
        now, key = self.now(), (campus, day)
        page = self.pages.get(key)
        if not page or now - page.read_at >= FRESH:
            text = self.get_text(URL.format(campus=campus, day=day), self.name, timeout=WAIT)
            try:
                page = self.read(text, day)
            except (ValueError, OverflowError):            # a number that can't be an hour
                raise Unavailable(self.name) from None
            self.pages = {k: p for k, p in self.pages.items() if now - p.read_at < FRESH} | {key: page}
        return page

    def read(self, text, day):
        rooms, room = {}, None
        opens, width = self.first_column(text, day), 0
        for row in _ROW.findall(text):
            head = _ROOM.search(row)
            if head:
                if head[1] != f"{day:%d/%m/%Y}":           # the page of today, instead of the one that was asked for
                    raise Unavailable(self.name)
                name, where = (re.sub(r"\s+", " ", html.unescape(x)).strip() for x in (head[3], head[2]))
                building = _BUILDING.search(where)
                room = rooms[name] = Room(name, building[1] if building else "")
                row = head[4]
            if not room:
                continue
            at = 0                                         # a row without a name goes on with the room above
            for kind, span, what in _CELL.findall(row):
                n = int(span or 1)
                if kind == "slot":
                    room.bookings.append(Booking(opens + at * QUARTER, opens + (at + n) * QUARTER, html.unescape(what)))
                at += n
            width = max(width, at)
        if not rooms or not width:
            raise Unavailable(self.name)
        return Page(rooms, opens, min(opens + width * QUARTER, datetime.combine(day, SHUTS, ROME)), self.now())

    def first_column(self, text, day):
        """Each hour is written in the middle of its columns: 8:30–9:30 for "09:00"."""
        before = 0
        for span, hour, minute in _HEAD.findall(text):
            if hour:
                start = int(hour) * 60 + int(minute) - 15 * (before + int(span) / 2)
                return datetime.combine(day, time(), ROME) + timedelta(minutes=start)
            before += int(span)
        raise Unavailable(self.name)
