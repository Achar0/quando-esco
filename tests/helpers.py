"""Fake services and trips built by hand, shared by the app and watcher tests."""
from dataclasses import replace
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from quando_esco.model import City, Leg, Place, Trip
from quando_esco.trains import Trains

ROME = ZoneInfo("Europe/Rome")
HOME = Place("@home", 45.4642, 9.19, "", "it-Lombardia-ATM_DUOMO M1")
ISOLA = Place("ISOLA", 45.4876, 9.1913, "Milano", "it-Lombardia-ATM_ISOLA")
BOVISA = Place("Bovisa", 45.5027, 9.1593, "Milano")
CADORNA = "it-Lombardia-Trenord_S01066"
FLORENCE = City("Firenze", 43.7696, 11.2558, "Europe/Rome", "Toscana, Italia")
HONG_KONG = City("Hong Kong", 22.2793, 114.1628, "Asia/Hong_Kong", "Cina")


def at(hour, minute=0, day=24):
    return datetime(2026, 12, day, hour, minute, tzinfo=ROME)


def walk(start, end, a="x", b="y"):
    return Leg("WALK", "", start, end, a, b)


def metro(start, end, line="1", a="DUOMO M1", b="CADORNA FN M1"):
    return Leg("SUBWAY", line, start, end, a, b, at=(45.4642, 9.19))


def train(start, end, number=883, line="S3", delay=None, cancelled=False):
    return Leg("SUBURBAN", line, start, end, "Milano Cadorna", "Milano Bovisa Politecnico", origin_id=CADORNA,
               dest_id="it-Lombardia-Trenord_S01642", train=number, delay=delay, cancelled=cancelled, at=(45.468, 9.175))


def usual_trip(hour=20, minute=0, number=883):
    """Leave, 5 min metro, 6 min to change, 7 min train, 4 min walk."""
    t = at(hour, minute)
    m = lambda n: t + timedelta(minutes=n)
    return Trip((walk(t, m(2)), metro(m(2), m(7)), walk(m(7), m(9)), train(m(13), m(20), number), walk(m(20), m(24))))


def shifted(t, by):
    return Trip(tuple(replace(leg, start=leg.start + by, end=leg.end + by) for leg in t.legs))


class Clock:
    def __init__(self, t):
        self.t = t

    def __call__(self):
        return self.t


class FakeRoutes:
    name = "Transitous"

    def __init__(self):
        self.every_day = True
        self.towns, self.town, self.live = {}, None, {}      # live: {trip_id: what `check` answers}
        self.trips, self.places, self.clear, self.asked, self.last_trip, self.soon, self.down = [], {}, True, [], None, [], None

    def _check(self):
        if self.down:
            raise self.down

    def find(self, text, near=None, language="it"):
        self._check()
        self.asked.append(("find", text, near))
        return self.places.get(text.lower(), [])

    def is_clear(self, text, places):
        return self.clear

    def plan(self, a, b, when, arrive, rail_only=False):
        """The same trips every day, like a timetable. every_day = False: only on their own day, like one that ends there."""
        self._check()
        self.asked.append(("plan", a.name, b.name, when, arrive))
        days = lambda t: timedelta(days=(when.astimezone(ROME).date() - t.leave.date()).days if self.every_day else 0)
        return [shifted(t, days(t)) for t in self.trips]

    def cities(self, text, language="it"):
        self._check()
        self.asked.append(("cities", text))
        return self.towns.get(text.lower(), [])

    def city_at(self, lat, lon, language="it"):
        self._check()
        self.asked.append(("city_at", lat, lon))
        return self.town

    def check(self, leg):
        return _give(self.live.get(leg.trip_id))

    def last(self, a, b, now):
        self._check()
        self.asked.append(("last", a.name, b.name, now))
        return self.last_trip

    def departures(self, stop_id, radius, count, near=None):
        self._check()
        self.asked.append(("departures", stop_id or near))
        return list(self.soon)


class FakeTrains(Trains):
    """What is done with the answers is the real thing, only the answers are made up.
    delays: {number: Train or an exception}. boards: {station: [Board] or an exception}."""

    def __init__(self, now=lambda: at(18)):
        super().__init__(get=None, get_text=None, now=now)
        self.trains, self.boards = {}, {}

    def train(self, number, station, planned):
        return _give(self.trains.get(number))

    def board(self, station):
        return _give(self.boards.get(station, []))


def _give(value):
    if isinstance(value, Exception):
        raise value
    return value
