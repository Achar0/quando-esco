"""Fake services and trips built by hand, shared by the app and watcher tests."""
import html
from dataclasses import replace
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from quando_esco.model import City, Leg, Place, Trip
from quando_esco.rooms import Rooms
from quando_esco.strikes import Strikes
from quando_esco.trains import Trains
from quando_esco.weather import Weather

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
        self.area = ("Lombardia", "Milano")
        self.unknown = set()                                 # days whose timetable isn't out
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

    def area_at(self, lat, lon):
        self._check()
        self.asked.append(("area_at", lat, lon))
        return self.area

    def check(self, leg):
        return _give(self.live.get(leg.trip_id))

    def runs(self, stop_id, day):
        self._check()
        self.asked.append(("runs", stop_id, day))
        return day not in self.unknown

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


def announced(who, hours="24 ORE", first=28, last=None, sector="Trasporto pubblico locale", region="Lombardia", province="Milano", **more):
    """A row of the Ministry's list. Days are of December 2026."""
    row = {"inizio": f"{first}/12/2026", "fine": f"{last or first}/12/2026", "settore": sector, "categoria": who, "modalita": hours,
           "rilevanza": "Locale", "note": "", "stato": "In Programma", "regione": region, "provincia": province}
    return row | more


def listed(*rows):
    """The Ministry's page with these rows."""
    return "\n".join("<tr " + " ".join(f'data-{k}="{html.escape(v)}"' for k, v in row.items()) + "><td></td></tr>" for row in rows)


ATM = announced("PERSONALE SOCC. GRUPPO ATM DI MILANO", "24 ORE VARIE MODALITA'")
TRAINS = announced("PERSONALE IMPRESE CHE SVOLGONO ATTIVITA' FERROVIARIA",
                   "SETTORE FERROVIARIO, TRASPORTO MERCI SU ROTAIA 24 ORE: DALLE 21.00 DEL 27/12 ALLE 20.59 DEL 28/12; *TPL: INTERA PRESTAZIONE DEL 28/12",
                   27, 28, "Plurisettoriale", " Italia", "Tutte", rilevanza="Nazionale")


def strikes(now, *rows):
    """The real thing with a made-up list, already read."""
    found = Strikes(now, lambda url, service: listed(*rows))
    found.read()
    return found


def weather(now, *wet, chance=70, mm=1.5, snow=False):
    """The real thing with a made-up forecast, the same everywhere: dry, but for the hours that end at these times."""
    first = now().replace(minute=0) - timedelta(hours=1)
    hours = [first + timedelta(hours=n) for n in range(80)]
    water = [mm if t in wet else 0.0 for t in hours]
    answer = {"hourly": {"time": [int(t.timestamp()) for t in hours], "precipitation_probability": [chance if t in wet else 5 for t in hours],
                         "precipitation": water, "snowfall": [x * 0.7 if snow else 0.0 for x in water]}}
    return Weather(now, lambda url, service, timeout: answer)


def bookings(day, rooms, hours=13):
    """The Politecnico's page. rooms: {"3.1.4": ["11:15-13:15 ANALISI 1", ...]}, from 8:00 on. The building is the first number."""
    out = ['<td class="innerOrario" colspan="2"></td><td class="innerOrario" colspan="4">09:00</td><td class="innerOrario" colspan="4">10:00</td>']
    quarter = lambda t: (int(t[:2]) - 8) * 4 + int(t[3:]) // 15
    for name, slots in rooms.items():
        cells, at_cell = "", 0
        for slot in sorted(slots):
            times, what = slot.split(" ", 1)
            start, end = map(quarter, times.split("-"))
            cells += '<td class="empty"></td>' * (start - at_cell) + f'<td class="slot" colspan="{end - start}" ><a title="Vedi dettagli: {what}" href="x">{what} </a></td>'
            at_cell = end
        out.append(f'<tr class="normalRow"><td rowspan="1" class="data"> Lun {day:%d/%m/%Y} </td><td rowspan="1" class="dove"> <a title ="Milano Città Studi - '
                   f'Via Inventata 1 - Edificio {name.split(".")[0]} - Piano Terra" href="x"> {name} </a> </td>{cells}{"<td class='empty'></td>".replace("'", chr(34)) * (hours * 4 - at_cell)}</tr>')
    return "\n".join(out)


def rooms(now, day, taken):
    """The real thing with a made-up page."""
    return Rooms(now, lambda url, service, timeout: bookings(day, taken))


def _give(value):
    if isinstance(value, Exception):
        raise value
    return value
