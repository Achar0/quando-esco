"""Decides what to answer. Knows nothing about Telegram: it returns texts and buttons."""
import dataclasses
import math
import threading
from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import datetime, timedelta

from . import asking, texts
from .live import add_delays, arrival, problem, rank
from .model import Leg, Place, Trip, Unavailable
from .routes import station_code

LIVE_AHEAD = timedelta(hours=2)        # further ahead today's delays say nothing
POSITION_LASTS = timedelta(minutes=30)
STAY_LASTS = timedelta(hours=12)       # "torno a casa" starts from where you went, for this long
MODES = ("SUBWAY", "SUBURBAN", "REGIONAL_RAIL", "TRAM", "BUS")
COMMANDS = [("partenze", "I prossimi mezzi vicino a casa"), ("ritardi", "Come vanno i tuoi treni"),
            ("casa", "Minuti a piedi da casa alla fermata"), ("basta", "Smetti di seguire un viaggio"),
            ("aiuto", "Cosa puoi chiedermi")]


@dataclass
class Question:
    number: int            # buttons carry it: a tap on an older answer is recognised
    word: str              # the destination as it was written
    a: Place
    b: Place
    when: datetime | None
    arrive: bool
    trips: list
    chosen: int = 0


class App:
    def __init__(self, store, routes, trains, home, radius, stations, now):
        self.store, self.routes, self.trains, self.now = store, routes, trains, now
        self.home, self.radius, self.stations = home, radius, stations
        self.lock = threading.RLock()          # the watcher asks for alternatives from its own thread
        self.question = None
        self.waiting = None                    # (ask, "origin" or "dest", word, places): "which one?"
        self.spot = None                       # (Place, until)
        self.count = int(now().timestamp()) % 100_000   # numbers of before a restart aren't used again

    # ---------- what comes in ----------
    def text(self, text):
        with self.lock:
            if text.startswith("/"):
                return self.command(text)
            try:
                ask = asking.parse(text, self.now())
            except asking.BadTime:
                return [(texts.NO_HOUR, [])]
            return self.solve(ask) if ask else [(texts.NO_PLACE, [])]

    def position(self, lat, lon):
        with self.lock:
            place = Place("La tua posizione", round(lat, 3), round(lon, 3))   # about 100 m: enough to find a stop
            self.spot = (place, self.now() + POSITION_LASTS)
            return [(texts.GOT_POSITION, [])]

    def tap(self, data):
        with self.lock:
            kind, _, rest = data.partition(":")
            number, _, value = rest.partition(":")
            index = int(value) if value.isdigit() else 0
            if kind == "pick":
                return self.picked(number, index)
            q = self.question
            if not q or number != str(q.number):
                return [(texts.OLD, [])]
            if kind == "more":
                return self.more(q)
            if kind == "show" and index < len(q.trips):
                q.chosen = index
                return [self.card(q)]
            if kind == "follow":
                return self.follow(q)
            if kind == "last":
                return self.last(q)
            if kind == "other":
                return self.other(q)
            return [(texts.OLD, [])]

    def command(self, text):
        name, _, rest = text[1:].partition(" ")
        name = name.partition("@")[0].lower()
        if name == "partenze":
            return self.departures()
        if name == "ritardi":
            since = self.now().date() - timedelta(days=30)
            return [(texts.delays([r for s in self.stations for r in self.store.summary(s, since)], 30), [])]
        if name == "casa":
            if rest.strip().isdigit() and int(rest) <= 60:
                self.store.set("walk", int(rest))
                return [(texts.walk_set(int(rest)), [])]
            return [(texts.walk_ask(self.walk), [])]
        if name == "basta":
            was = self.store.get("follow")
            self.store.set("follow", None)
            return [(texts.STOPPED if was else texts.NOT_FOLLOWING, [])]
        return [(texts.HELP, [])]

    # ---------- from words to places ----------
    @property
    def walk(self):
        return self.store.get("walk", 0)

    def solve(self, ask, origin=None, dest=None):
        """Turns the two places into points, stopping to ask when a name is unclear."""
        try:
            if ask.origin and not origin:
                origin, question = self.place(ask, "origin", ask.origin)
                if question:
                    return question
            if not dest:
                dest, question = self.place(ask, "dest", ask.dest, origin)
                if question:
                    return question
            there = None
            if not origin:
                origin, there = self.start(dest)
            if not origin:
                return [(texts.NO_ORIGIN, [])]
            if distance(origin, dest) < 100:
                return [(texts.SAME_PLACE, [])]
            return self.search(ask, origin, dest, there)
        except Unavailable as e:
            return [(texts.DOWN.format(texts.esc(str(e))), [])]

    def place(self, ask, role, word, origin=None):
        """(place, None), or (None, what to ask)."""
        if word.lower() == "casa":
            return self.home, None
        known = self.store.recall(word)
        if known:
            return known, None
        found = self.routes.find(word)
        if not found:
            return None, [(texts.not_found(word), [])]
        if self.routes.is_clear(word, found):
            return found[0], None
        return None, self.choose(ask, role, word, found, origin)

    def choose(self, ask, role, word, found, origin=None):
        self.count += 1
        self.waiting = (self.count, ask, role, word, found, origin)
        return [(texts.which(word), [[(texts.place_label(p), f"pick:{self.count}:{i}")] for i, p in enumerate(found)])]

    def picked(self, number, index):
        if not self.waiting or number != str(self.waiting[0]) or index >= len(self.waiting[4]):
            return [(texts.OLD, [])]
        (_, ask, role, word, found, origin), self.waiting = self.waiting, None
        self.store.remember(word, found[index])
        return self.solve(ask, found[index] if role == "origin" else origin, found[index] if role == "dest" else None)

    def start(self, dest):
        """Where a question without an origin starts from, and when you get there if it's the last place you asked for."""
        if self.spot and self.now() < self.spot[1]:
            return self.spot[0], None
        if dest != self.home:
            return self.home, None
        stay = self.store.get("stay")
        if stay and self.now() - datetime.fromisoformat(stay["at"]) < STAY_LASTS:
            return Place(**stay["place"]), datetime.fromisoformat(stay["at"])
        return None, None

    # ---------- from places to trips ----------
    def search(self, ask, a, b, there=None):
        """there: when you get to `a`, if that's only where you said you were going."""
        now = self.now()
        when, arrive = ask.when, ask.arrive and ask.when is not None
        title = texts.from_last(a, there, now) if there else ""
        if there and there > now and not when:
            when = there         # you can't leave before you arrive
        trips = self.trips(a, b, when or now, arrive)
        if not trips and ask.when and ask.arrive and ask.when > now:
            trips = self.trips(a, b, now, False)
            title = f"Per le {texts.clock(ask.when)} non ci arrivi: ecco il prima possibile."
        if not trips:
            return [(texts.no_trip(a, b), [])]
        if b != self.home:
            self.store.set("stay", {"place": dataclasses.asdict(b), "at": arrival(trips[0]).isoformat()})
        self.count += 1
        self.question = Question(self.count, ask.dest, a, b, when, arrive, trips)
        return [self.card(self.question, title)]

    def trips(self, a, b, when, arrive):
        """Best first, with the walk between the front door and the home stop, and with delays if it's soon."""
        now, walk = self.now(), timedelta(minutes=self.walk)
        from_home, to_home = walk * (a == self.home), walk * (b == self.home)
        found = self.routes.plan(a, b, when - to_home if arrive else when + from_home, arrive)
        found = [self.with_walk(t, from_home, to_home) for t in found]
        found = [t for t in found if t.leave >= now - timedelta(minutes=1)]
        found = [add_delays(t, self.trains) if t.leave - now < LIVE_AHEAD else t for t in found]
        return rank(found, when if arrive else None, arrive)

    def with_walk(self, t, before, after):
        legs = t.legs
        if before:
            legs = (Leg("WALK", "", legs[0].start - before, legs[0].start, "casa", legs[0].origin),) + legs
        if after:
            legs = legs + (Leg("WALK", "", legs[-1].end, legs[-1].end + after, legs[-1].dest, "casa"),)
        return Trip(legs)

    def card(self, q, title=""):
        now, t = self.now(), q.trips[q.chosen]
        usual = {leg.train: self.store.usual(leg.train, station_code(leg.origin_id)) for leg in t.rides if leg.train}
        text = texts.trip(t, q.a, q.b, now, q.when if q.arrive else None, t.leave - now < LIVE_AHEAD, usual, title)
        first = [("Avvisami", f"follow:{q.number}")]
        if len(q.trips) > 1:
            first.insert(0, ("Altri percorsi", f"more:{q.number}"))
        second = [("Ultimo per tornare", f"last:{q.number}")] if q.b != self.home else []
        if q.b != self.home and q.word:
            second.append(("Altro posto", f"other:{q.number}"))
        return text, [row for row in (first, second) if row]

    # ---------- buttons ----------
    def more(self, q):
        rest = [(i, t) for i, t in enumerate(q.trips) if i != q.chosen][:4]
        return [(texts.others([t for _, t in rest]), [[(str(n), f"show:{q.number}:{i}") for n, (i, _) in enumerate(rest, 1)]])]

    def last(self, q):
        try:
            t = self.routes.last(q.b, q.a, max(q.when or self.now(), self.now()))
        except Unavailable as e:
            return [(texts.DOWN.format(texts.esc(str(e))), [])]
        if not t:
            return [(texts.NO_LAST, [])]
        t = self.with_walk(t, timedelta(), timedelta(minutes=self.walk) * (q.a == self.home))
        return [(texts.trip(t, q.b, q.a, self.now(), title="Ultimo mezzo per tornare, senza contare i bus notturni."), [])]

    def other(self, q):
        self.store.forget(q.word)
        try:
            found = self.routes.find(q.word)
        except Unavailable as e:
            return [(texts.DOWN.format(texts.esc(str(e))), [])]
        if len(found) < 2:
            return [(texts.ONLY_PLACE, [])]
        ask = asking.Ask(q.word, q.when, q.arrive)
        return self.choose(ask, "dest", q.word, found, q.a)

    def follow(self, q):
        t, now = q.trips[q.chosen], self.now()
        self.store.set("follow", {
            "a": dataclasses.asdict(q.a), "b": dataclasses.asdict(q.b), "trip": pack(t),
            "when": q.when.isoformat() if q.when and q.arrive else None,
            "reminded": t.leave - now <= timedelta(minutes=10),
            "told": {str(leg.train): leg.delay for leg in t.rides if leg.train}, "problem": problem(t)})
        return [(texts.following(t, now), [])]

    def offer(self, a, b, when):
        """The watcher's alternative when a followed trip breaks. A new question, so its buttons work."""
        with self.lock:
            now = self.now()
            good = [t for t in self.trips(a, b, now, False) if not problem(t)]
            if when:
                good = rank(good, when, True)
            if not good:
                return [(texts.instead(False), [])]
            self.count += 1
            self.question = Question(self.count, "", a, b, when, when is not None, good)
            return [self.card(self.question, texts.instead(True))]

    # ---------- departures ----------
    def departures(self):
        now = self.now()
        try:
            found = self.routes.departures(self.home.stop_id, self.radius, 80)
        except Unavailable as e:
            return [(texts.DOWN.format(texts.esc(str(e))), [])]
        delays, partial = {}, False
        for station in self.stations:
            try:
                delays |= {b.number: b.delay for b in self.trains.board(station)}
            except Unavailable:
                partial = True
        groups = defaultdict(list)
        for d in found:
            d = replace(d, delay=delays.get(d.train)) if d.train else d
            if d.when + timedelta(minutes=max(d.delay or 0, 0)) >= now:
                groups[(d.mode, d.line, d.headsign)].append(d)
        order = sorted(groups, key=lambda k: (MODES.index(k[0]) if k[0] in MODES else len(MODES), k[1], k[2]))
        rows = [(texts.line(mode, name), headsign, groups[(mode, name, headsign)][:3]) for mode, name, headsign in order]
        return [(texts.departures(rows[:14], now, partial), [])]


# ---------- a trip in the database ----------
def pack(t):
    return [{**dataclasses.asdict(leg), "start": leg.start.isoformat(), "end": leg.end.isoformat()} for leg in t.legs]


def unpack(legs):
    return Trip(tuple(Leg(**{**leg, "start": datetime.fromisoformat(leg["start"]), "end": datetime.fromisoformat(leg["end"])})
                      for leg in legs))


def distance(a, b):
    """Metres. Flat-earth is fine inside a region."""
    x = math.radians(b.lon - a.lon) * math.cos(math.radians((a.lat + b.lat) / 2))
    return 6_371_000 * math.hypot(x, math.radians(b.lat - a.lat))
