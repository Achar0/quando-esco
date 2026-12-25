"""The conversation: what was asked, what is still missing, what a button does.

Knows nothing about Telegram: it gets words, positions and taps, and returns replies."""
import dataclasses
import html
import re
import threading
import unicodedata
from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from . import agenda, asking, strikes
from .asking import Ask
from .lang import FIRST, LANGS
from .lessons import Lessons
from .live import add_delays, arrival, combine, problem, rank
from .model import City, Leg, Place, Reading, Reply, Trip, Unavailable
from .routes import station_code
from .texts import HERE, HOME, ROAD, Say, clock, esc
from .tools import distance, in_rows, is_home, numbers, plain
from .weather import outdoors

LIVE_AHEAD = timedelta(hours=2)        # further ahead today's delays say nothing
POSITION_LASTS = timedelta(minutes=30)
STAY_LASTS = timedelta(hours=12)       # "torno a casa" starts from where you went, for this long
DRAFT_LASTS = timedelta(minutes=10)    # how long an unfinished question waits for its missing piece
TALK_LASTS = timedelta(hours=6)        # how long "at 10" still means the last trip
KEEP = 20                              # answers whose buttons still work
MILAN = City("Milano", 45.4642, 9.19)
HOME_NEAR = 40_000                     # metres from the city: a home this close counts there
ANOTHER_CITY = 60_000                  # a position further than this is somewhere else
AROUND = 80_000                        # places worth suggesting
A_DAY = timedelta(days=1)
LOOK_AGAIN = timedelta(hours=1)        # for a timetable that wasn't out
TOO_EARLY = timedelta(hours=4)         # there this long before: it's a trip of another day, or of the evening before
LINES = 14                             # a longer list doesn't fit a phone
LONGEST = 200                          # characters: a longer message isn't a question about a trip
MODES = ("SUBWAY", "SUBURBAN", "REGIONAL_RAIL", "TRAM", "BUS")
WALKS = ((0, 2, 3, 5), (7, 10, 15))    # minutes offered as buttons
REMINDS = ((5, 10, 15), (20, 30))
NAME_LIMIT = 30
AREAS = 200                            # points whose province is remembered


# Commands work in every language at any time: {"partenze": "departures", "departures": "departures", ...}
COMMANDS = {name: what for w in LANGS.values() for what, name in ({k: v[0] for k, v in w.COMMANDS.items()} | w.SHORTCUTS).items()}
# The same without the slash, and the fixed buttons. "casa" alone means going home, and "domani" the same trip tomorrow
WORDS = {name: what for name, what in COMMANDS.items() if what not in ("home", "today", "tomorrow")}
WORDS |= {plain(label): what for w in LANGS.values() for label, what in ((w.MENU_DEPARTURES, "departures"), (w.MENU_PLACES, "places"))}
WORDS |= {plain(text): "city" for w in LANGS.values() for text in w.CHANGE_CITY}
WORDS |= {plain(text): "rooms" for w in LANGS.values() for text in w.ROOM_WORDS}
HELLO = {plain(word) for w in LANGS.values() for word in w.HELLO}
THANKS = {plain(word) for w in LANGS.values() for word in w.THANKS}
STRIKES = {plain(word) for w in LANGS.values() for word in w.STRIKE_WORDS}


@dataclass
class Question:
    """An answered question. Its number is on the buttons, so a tap knows which answer it belongs to."""
    number: int
    word: str              # the destination as it was written, "" if it came from a button
    a: Place
    b: Place
    when: datetime | None
    arrive: bool
    trips: list
    at: datetime           # when it was asked
    title: str = ""
    chosen: int = 0
    checked: datetime | None = None    # when the delays were read again
    fixed: bool = False    # this exact trip: don't look for others


@dataclass
class Draft:
    """A question with something still missing."""
    ask: Ask
    at: datetime
    a: Place | None = None
    b: Place | None = None
    wants: str = ""        # what the bot asked for: "to", "from", "hour" or "pick"
    number: int = 0        # of the buttons that can complete it
    side: str = ""         # "pick": which of the two places, the word and the choices
    word: str = ""
    found: tuple | list = ()
    back: int = 0          # the answer to go back to
    exam: str = ""         # it isn't a trip but an exam to write down: its name
    room: str = ""


@dataclass
class Wanted:
    """The bot asked for a city, or for where home or a building is: the next message is the answer."""
    what: str              # "city", "home" or "spot"
    at: datetime
    draft: Draft | None = None     # the question to go back to
    word: str = ""                 # "spot": which building


class App:
    """home: the one of the set-up, with the minutes on foot. None if there isn't one.
    others: more sources of delays. city: where the set-up home is, used until another one is chosen.
    strikes, weather, rooms: the list of the strikes, the forecast, the rooms of the university. None to do without."""

    def __init__(self, store, routes, trains, home, radius, stations, now, others=(), city=MILAN, read_calendar=agenda.read, strikes=None,
                 weather=None, rooms=None):
        self.store, self.routes, self.trains, self.clock = store, routes, trains, now
        self.given, self.radius, self.stations, self.first_city = home, radius, stations, city
        self.others, self.strikes, self.weather, self.rooms = others, strikes, weather, rooms
        self.days = {}                                 # {day: (does the home stop have rides?, when it was asked)}
        self.sources = [trains, *others]               # a new trip comes with Transitous's delays inside
        self.sources_again = [trains, routes, *others]
        self.lock = threading.RLock()          # the watcher asks for alternatives from its own thread
        self.count = int(now().timestamp())    # after a restart no button of before has the same number as a new one
        self.questions, self.shelves = {}, {}  # number: Question, and number: places offered as buttons
        self.question = None                   # the last one
        self.draft = self.failed = None        # failed: a service didn't answer, "try again" uses it
        self.naming = None                     # the place waiting for a name
        self.wanted = None
        self.spot = None                       # (Place, until)
        self.lessons = Lessons(self, read_calendar)

    # ---------- where we are ----------
    def cities(self):
        """The last ones chosen, newest first."""
        return [City(**c) for c in self.store.get("cities") or []]

    @property
    def city(self):
        return next(iter(self.cities()), self.first_city)

    def now(self):
        """The city's own time: "at 8" in Hong Kong is 8:00 there."""
        return self.clock().astimezone(ZoneInfo(self.city.tz))

    @property
    def home(self):
        """The home of this city. None if it isn't known yet."""
        city, homes = self.city, self.store.get("homes") or {}
        if city.name in homes:
            return Place(**homes[city.name] | {"name": HOME, "area": ""})
        near = [self.given] if self.given else []
        near += [Place(**h | {"name": HOME, "area": ""}) for h in homes.values()]
        return next((h for h in near if distance(h, city) < HOME_NEAR), None)

    def home_near(self, place):
        """The home from which one goes there, whatever city is chosen now."""
        homes = [self.given] if self.given else []
        homes += [Place(**h | {"name": HOME, "area": ""}) for h in (self.store.get("homes") or {}).values()]
        near = min(homes, key=lambda h: distance(h, place), default=None)
        return near if near and distance(near, place) < AROUND else None

    def find(self, word):
        return self.routes.find(word, (self.city.lat, self.city.lon), self.language)

    def known(self, word):
        """A name given by the owner, or the place chosen for this word: that one only counts in its own city."""
        place = self.store.recall(self.here(word)) or self.store.recall(word)
        named = any(plain(word) == plain(name) for name in self.store.get("saved") or [])
        return place if place and (named or distance(place, self.city) < AROUND) else None

    def here(self, word):
        return f"{self.city.name}/{word}"

    # ---------- settings ----------
    @property
    def language(self):
        return self.store.get("lang") or FIRST

    @property
    def say(self):
        return Say(self.language)

    @property
    def walk(self):
        return self.store.get("walk") or 0

    @property
    def remind(self):
        return self.store.get("remind") or 10

    # ---------- for Telegram ----------
    def menu(self):
        """The fixed buttons: rows of (label, asks for the position)."""
        w = self.say.w
        return [[(w.MENU_HOME, False), (w.MENU_DEPARTURES, False)], [(w.MENU_HERE, True), (w.MENU_PLACES, False)]]

    def hint(self):
        return self.say.w.HINT

    def commands(self):
        return list(self.say.w.COMMANDS.values())

    def sorry(self):
        return self.say.w.SORRY

    def greet(self):
        """At the start, once: owners from before there were languages haven't chosen one."""
        return [] if self.store.get("lang") else self.hello()

    # ---------- what comes in ----------
    def text(self, text):
        with self.lock:
            text = "".join(c for c in text if c.isspace() or unicodedata.category(c)[0] != "C")      # nothing invisible
            text = re.sub(r"^[^\w/]+", "", text)      # the fixed buttons begin with a picture
            what, rest = command(text)
            if what:
                self.draft = self.naming = self.wanted = None
                return self.run(what, rest)
            w = self.say.w
            if len(text) > LONGEST:
                return [Reply(w.WHERE_TO, self.suggest())]
            if plain(text) in HELLO:
                return [Reply(w.HI, self.suggest())]
            if plain(text) in THANKS:
                return [Reply(w.YOU_ARE_WELCOME)]
            exam = self.lessons.exam(text)
            if exam:
                return exam
            if self.naming:
                done = self.name(text)
                if done:
                    return done
            if self.wants() and plain(text):
                done = {"city": self.find_city, "home": self.find_home, "spot": self.lessons.find_spot}[self.wants()](text)
                if done:
                    return done
            return self.understand(text)

    def position(self, lat, lon):
        with self.lock:
            place = Place(HERE, round(lat, 3), round(lon, 3))      # about 100 m: enough to find a stop
            if self.wants() == "home":
                return self.set_home(place)
            if self.wants() == "spot":      # a building isn't private: the exact point
                return self.lessons.put_spot(self.wanted.word, Place(HERE, round(lat, 5), round(lon, 5)))
            self.spot = (place, self.now() + POSITION_LASTS)
            if self.wants() == "city":
                city = self.city_at(place)
                return self.move(city) if city else [Reply(self.say.w.NOWHERE)]
            d = self.waiting()
            if d and d.wants == "from":
                d.a = place
                return self.solve(d)
            city = self.city_at(place) if distance(place, self.city) > ANOTHER_CITY else None
            if city and city.name != self.city.name:
                return [self.somewhere_else(city)]
            return [Reply(self.say.w.GOT_POSITION, self.suggest(home=True))]

    def file(self, data):
        """data: what the owner sent, None if it's too big. Reading it takes a few seconds: the watcher goes on meanwhile."""
        return self.lessons.file(data)

    def run(self, what, rest):
        w = self.say.w
        if what in ("today", "tomorrow", "week", "lessons", "pause", "rooms"):
            return self.lessons.run(what, rest)
        if what == "departures":
            return self.departures_at(rest)
        if what == "places":
            return [self.places()]
        if what == "trip":
            return [self.followed()]
        if what == "delays":
            since = self.now().date() - timedelta(days=30)
            return [Reply(self.say.delays([r for s in self.stations for r in self.store.summary(s, since)], 30))]
        if what == "strikes":
            return [self.strikes_card()]
        if what == "settings":
            return [self.settings()]
        if what == "language":
            return [self.ask_language()]
        if what == "city":
            return self.find_city(rest) if plain(rest) else [self.ask_city()]
        if what == "home":
            if self.given and rest.isdecimal() and int(rest) <= 60:
                self.store.set("walk", int(rest))
                return [Reply(w.WALK_SET.format(n=int(rest)))]
            return [self.home_card()]
        if what == "stop":
            was = self.store.get("follow")
            self.store.set("follow", None)
            return [Reply(w.STOPPED if was else w.NOT_FOLLOWING)]
        return self.hello() if what == "hello" else [Reply(w.HELP, menu=True)]

    def tap(self, data):
        with self.lock:
            kind, _, rest = data.partition(":")
            number, _, value = rest.partition(":")
            number = int(number) if number.isdecimal() else number
            index = int(value) if value.isdecimal() else 0
            handler = getattr(self, f"tap_{kind}", None) or getattr(self.lessons, f"tap_{kind}", None)
            if handler:
                return handler(number, value, index)
            q = self.questions.get(number)
            handler = q and getattr(self, f"on_{kind}", None)
            return handler(q, index) if handler else self.old()

    def old(self):
        return [Reply(toast=self.say.w.OLD)]

    # ---------- hello ----------
    def hello(self):
        if self.store.get("lang"):
            return [Reply(self.say.w.HELP, menu=True)]
        return [Reply("\n".join(w.ASK_LANGUAGE for w in LANGS.values()), languages())]

    def tap_lang(self, code, *_):
        if code not in LANGS:
            return self.old()
        first = not self.store.get("lang")
        self.store.set("lang", code)
        w = self.say.w
        if not first:
            return [self.settings(edit=True), Reply(w.SPEAKS, menu=True)]
        replies = [Reply(f"✓ {w.NAME}", edit=True), Reply(w.HELP, menu=True)]
        if not self.given and not self.cities():
            replies.append(self.ask_city())
        elif self.given and self.store.get("walk") is None:
            replies.append(Reply(w.ASK_WALK, numbers("first", WALKS)))
        return replies

    # ---------- the city ----------
    def wants(self):
        """"city", "home", "spot" or "": what the next message should be, unless the question is too old."""
        if self.wanted and self.now() - self.wanted.at > DRAFT_LASTS:
            self.wanted = None
        return self.wanted.what if self.wanted else ""

    def wanting(self, what, word=""):
        return Wanted(what, self.now(), word=word)

    def ask_city(self, edit=False):
        w = self.say.w
        self.wanted = Wanted("city", self.now())
        others = [c for c in [*self.cities(), self.first_city] if c.name != self.city.name]
        others = list({c.name: c for c in others}.values())[:4]
        number = self.keep(self.shelves, others)
        rows = in_rows([(c.name[:40], f"city:{number}:{i}") for i, c in enumerate(others)], 2)
        return Reply(w.ASK_CITY.format(city=esc(self.city.name)), rows + [self.stay_button()], edit)

    def stay_button(self):
        return [(self.say.w.B_STAY_HERE.format(city=self.city.name)[:60], "staying:")]

    def find_city(self, text):
        """None if this was a new question instead."""
        w = self.say.w
        try:
            ask = asking.read(text, self.now(), self.language)
        except asking.BadTime:
            ask = None
        if ask and ask.dest and (ask.when or ask.origin):
            self.wanted = None
            return None
        self.wanted = Wanted("city", self.now())
        try:
            found = self.routes.cities(text, self.language)
        except Unavailable as e:
            return [Reply(self.say.down(e))]
        if not found:
            return [Reply(w.NO_CITY.format(word=esc(text[:80])), [self.stay_button()])]
        if len(found) == 1:
            return self.move(found[0])
        number = self.keep(self.shelves, found)
        rows = [[(f"{c.name} · {c.area}".strip(" ·")[:60], f"city:{number}:{i}")] for i, c in enumerate(found)]
        return [Reply(w.WHICH_CITY.format(word=esc(text[:80])), rows)]

    def tap_city(self, *data):
        city = self.offered(*data, City)
        return self.move(city, edit=True) if city else self.old()

    def tap_staying(self, *_):
        self.wanted = None
        return [Reply(self.say.w.STAYING.format(city=esc(self.city.name)), (), edit=True)]

    def move(self, city, edit=False):
        """From now on names, clock and home are the ones of this city."""
        others = [c for c in self.cities() if c.name != city.name]
        self.store.set("cities", [dataclasses.asdict(c) for c in [city, *others][:6]])
        self.store.set("stay", None)
        self.wanted = self.draft = self.question = None
        w, rows = self.say.w, self.suggest(home=True)
        try:
            found = self.routes.departures("", 800, 100, (city.lat, city.lon))
            text = self.say.now_in(city, found, lambda d: any(source.covers(d) for source in self.others))
        except Unavailable:
            text = w.NOW_IN.format(city=esc(city.name))      # nothing is promised about delays
        if not self.home:
            text += "\n\n" + w.NO_HOME_HERE
            rows = [[(w.B_SET_HOME, "home:set")], *rows]
        return [Reply(text, rows, edit)]

    def city_at(self, place):
        """None in the middle of the sea, or if the service doesn't answer: the position is still good."""
        try:
            return self.routes.city_at(place.lat, place.lon, self.language)
        except Unavailable:
            return None

    def somewhere_else(self, city):
        w, number = self.say.w, self.keep(self.shelves, [city])
        text = w.FAR_AWAY.format(here=esc(city.name), city=esc(self.city.name))
        return Reply(text, [[(w.B_GO_TO_CITY.format(city=city.name)[:60], f"city:{number}:0")], self.stay_button()])

    # ---------- where home is ----------
    def home_card(self, edit=False, toast=""):
        w, city, home = self.say.w, self.city, self.home
        own = (self.store.get("homes") or {}).get(city.name)
        text = w.HOME_UNKNOWN if not home else w.HOME_GIVEN.format(walk=self.walk) if home == self.given else self.home_name(home)
        rows = [[(w.B_CHANGE_HOME if home else w.B_SET_HOME, "home:set")] + ([(w.B_FORGET_HOME, "home:forget")] if own else [])]
        if home and home == self.given:
            rows.append([(w.B_WALK, "set:walk")])
        return Reply(w.HOME_IS.format(city=esc(city.name), home=text), rows + [[(w.B_BACK, "set:")]], edit, toast=toast)

    def home_name(self, home):
        """The name is only kept with the ones set in the chat."""
        names = [h["name"] for h in (self.store.get("homes") or {}).values() if (h["lat"], h["lon"]) == (home.lat, home.lon)]
        return self.say.name(names[0]) if names and names[0] != HERE else self.say.w.HOME_POINT

    def ask_home(self, draft=None, edit=False):
        w = self.say.w
        self.wanted = Wanted("home", self.now(), draft)
        return Reply(w.ASK_HOME.format(city=esc(self.city.name)), [[(w.B_CANCEL, "home:no")]], edit)

    def tap_home(self, what, *_):
        if what == "set":
            return [self.ask_home(self.waiting(), edit=True)]
        if what == "forget":
            homes = self.store.get("homes") or {}
            homes.pop(self.city.name, None)
            self.store.set("homes", homes)
            return [self.home_card(edit=True, toast=self.say.w.DONE)]
        self.wanted = None
        return [Reply(self.say.w.NOT_SAVED, (), edit=True)]

    def find_home(self, text):
        """None if this was a new question instead."""
        try:
            found = [p for p in self.find(text) if distance(p, self.city) < HOME_NEAR]
            if found and self.routes.is_clear(text, found):
                return self.set_home(found[0])
        except Unavailable as e:
            return [Reply(self.say.down(e))]
        if found:
            number = self.keep(self.shelves, found)
            rows = [[(self.say.place_label(p), f"house:{number}:{i}")] for i, p in enumerate(found)]
            return [Reply(self.say.which(text), rows)]
        try:
            ask = asking.read(text, self.now(), self.language)
        except asking.BadTime:
            ask = None
        if ask and ask.dest and (ask.when or ask.day or ask.origin):
            self.wanted = None
            return None
        return [Reply(self.say.not_found(text, self.city), [[(self.say.w.B_CANCEL, "home:no")]])]

    def tap_house(self, *data):
        place = self.offered(*data)
        return self.set_home(place, edit=True) if place else self.old()

    def set_home(self, place, edit=False):
        w, city = self.say.w, self.city
        if distance(place, city) > HOME_NEAR:
            return [Reply(w.HOME_FAR.format(city=esc(city.name)), [[(w.B_CANCEL, "home:no")]])]
        self.store.set("homes", (self.store.get("homes") or {}) | {city.name: dataclasses.asdict(place)})
        draft, self.wanted = self.wanted and self.wanted.draft, None
        text = w.HOME_SET.format(city=esc(city.name), home=self.home_name(place))
        return [Reply(text, () if draft else self.suggest(home=True), edit), *(self.solve(draft) if draft else [])]

    # ---------- from words to a question ----------
    def waiting(self):
        """The unfinished question, unless it's too old to still be about that."""
        if self.draft and self.now() - self.draft.at > DRAFT_LASTS:
            self.draft = None
        return self.draft

    def new_draft(self, ask, **more):
        return Draft(ask, self.now(), **more)

    def understand(self, text):
        now, w, d, q = self.now(), self.say.w, self.waiting(), self.question
        if q and now - q.at > TALK_LASTS:
            q = None
        try:
            ask = asking.read(text, now, self.language)
            if ask and not (ask.dest or ask.origin or ask.day):        # only an hour: of which day?
                day, part = None, ""
                if d and d.ask.day:
                    day, part = d.ask.day, d.ask.part
                elif not d and q and q.when and (q.when - timedelta(hours=4)).date() > now.date():
                    day = q.when.date()
                if day:
                    ask = asking.read(text, now, self.language, day, part)
        except asking.BadTime as e:
            return [Reply(self.say.bad_time(e))]
        if not ask or not (ask.dest or ask.origin or ask.when or ask.day):
            return [Reply(w.WHERE_TO, self.suggest())]
        return self.solve(self.join(ask, d, q))

    def join(self, ask, d, q):
        """What was just said, together with what was said before."""
        now = self.now()
        if d and d.exam and not d.ask.day and ask.dest and ask.when and not ask.day:
            d = None         # an exam was left without a day, and this is a whole question about a trip
        if d:
            if d.wants == "from" and ask.dest and not (ask.origin or ask.when or ask.day):
                return replace(d, ask=replace(d.ask, origin=ask.dest), a=None)
            if not ask.dest or not (d.b or d.ask.dest):
                return replace(d, ask=merged(d.ask, ask), a=None if ask.origin else d.a, b=None if ask.dest else d.b)
        elif q and not ask.dest:
            return Draft(merged(Ask(q.word, q.when, q.arrive), ask), now, None if ask.origin else q.a, q.b)
        return Draft(ask, now)

    def solve(self, d, edit=False):
        """Looks for what is still missing and asks for it, one thing at a time. When nothing is, it answers."""
        now, w = self.now(), self.say.w
        self.draft, d.at, d.wants = d, now, ""
        try:
            if d.exam:
                return self.lessons.solve(d, edit)
            if not d.b and not d.ask.dest:
                d.wants = "to"
                text = w.WHERE_TO_AT.format(time=clock(d.ask.when)) if d.ask.when else w.WHERE_TO
                return [Reply(text, self.suggest(), edit)]
            for side, word in (("a", d.ask.origin), ("b", d.ask.dest)):
                if word and not getattr(d, side):
                    question = self.place(d, side, word, edit)
                    if question:
                        return question
            if d.ask.when and d.ask.when < now - timedelta(minutes=1):
                d.ask = replace(d.ask, when=None, day=now.date(), part="")
                return [self.hours(d, edit, w.PAST)]
            if d.ask.day and not d.ask.when:
                return [self.hours(d, edit)]
            there = None
            if not d.a:
                d.a, there = self.start(d.b)
            if not d.a:
                d.wants = "from"
                rows = [] if self.home else [[(w.B_SET_HOME, "home:set")]]
                return [Reply(w.WHERE_FROM, rows + self.suggest("from", skip=d.b), edit)]
            if distance(d.a, d.b) < 100:
                self.draft = None
                return [Reply(w.SAME_PLACE, (), edit)]
            return self.search(d, there, edit)
        except Unavailable as e:
            self.failed = d
            return [Reply(self.say.down(e), [[(w.B_RETRY, "again:")]], edit)]

    def tap_again(self, *_):
        d, self.failed = self.failed, None
        return self.solve(d, edit=True) if d else self.old()

    def place(self, d, side, word, edit):
        """Fills in one of the two places, or returns what to ask."""
        if word == asking.HOME:
            if not self.home:
                return [self.ask_home(d, edit)]
            setattr(d, side, self.home)
            return None
        known = self.known(word)
        found = [known] if known else self.find(word)
        if not found:           # the rest of the question is kept: only this word has to be written again
            d.ask = replace(d.ask, **{"origin" if side == "a" else "dest": ""})
            d.wants = "from" if side == "a" else "to"
            return [Reply(self.say.not_found(word, self.city), (), edit)]
        if known or self.routes.is_clear(word, found):
            setattr(d, side, found[0])
            return None
        return [self.choose(d, side, word, found, edit)]

    def choose(self, d, side, word, found, edit=False):
        self.draft = d
        d.number, d.wants, d.side, d.word, d.found = self.next(), "pick", side, word, found
        return Reply(self.say.which(word), [[(self.say.place_label(p), f"pick:{d.number}:{i}")] for i, p in enumerate(found)], edit)

    def tap_pick(self, number, value, index):
        d = self.draft
        if not d or d.wants != "pick" or number != d.number or index >= len(d.found):
            return self.old()
        self.store.remember(self.here(d.word), d.found[index])
        setattr(d, d.side, d.found[index])
        return self.solve(d, edit=True)

    def start(self, dest):
        """Where a question without an origin starts from, and when you get there if it's the last place you asked for."""
        if self.spot and self.now() < self.spot[1]:
            return self.spot[0], None
        if not is_home(dest):
            return self.home, None
        stay = self.store.get("stay")
        if stay and self.now() - datetime.fromisoformat(stay["at"]) < STAY_LASTS:
            return Place(**stay["place"]), datetime.fromisoformat(stay["at"])
        return None, None

    # ---------- the hour ----------
    def hours(self, d, edit=False, text=""):
        """Asks for the hour. Tapping one is quicker, but it can be written too."""
        now, w = self.now(), self.say.w
        self.draft, d.number, d.wants, d.at = d, self.next(), "hour", now
        day = d.ask.day or now.date()
        today = day == now.date()
        choices = {"am": range(7, 13), "pm": range(17, 24)}.get(d.ask.part, range(24) if today else (8, 9, 10, 12, 14, 18, 20, 21))
        choices = [h for h in choices if not today or h > now.hour][:12]
        rows = in_rows([(f"{h}:00", f"hour:{d.number}:{h}") for h in choices], 4)
        last = [(w.B_NOW, f"now:{d.number}"), (w.B_TOMORROW, f"day:{d.number}:1")] if today else []
        if day == now.date() + timedelta(days=1):
            last.append((w.B_TODAY, f"day:{d.number}:0"))
        if d.back in self.questions:
            last.append((w.B_BACK, f"back:{d.back}"))
        question = self.say.what_time(d.b, datetime.combine(day, time(12), now.tzinfo), now)
        return Reply(f"{text}\n\n{question}" if text else question, rows + ([last] if last else []), edit)

    def asked_hour(self, number):
        return self.draft if self.draft and self.draft.wants == "hour" and self.draft.number == number else None

    def tap_hour(self, number, value, index):
        d = self.asked_hour(number)
        if not d or not value or index > 23:
            return self.old()
        now = self.now()
        d.ask = replace(d.ask, when=datetime.combine(d.ask.day or now.date(), time(index), now.tzinfo), arrive=True)
        return self.solve(d, edit=True)

    def tap_now(self, number, *_):
        d = self.asked_hour(number)
        if not d:
            return self.old()
        d.ask = replace(d.ask, when=None, day=None, part="", arrive=True)
        return self.solve(d, edit=True)

    def tap_day(self, number, value, index):
        d = self.asked_hour(number)
        if not d:
            return self.old()
        d.ask = replace(d.ask, when=None, day=self.now().date() + timedelta(days=min(index, 1)), part="")
        return [self.hours(d, edit=True)]

    # ---------- from places to trips ----------
    def search(self, d, there, edit):
        """there: when you get to `a`, if that's only where you said you were going."""
        now, ask = self.now(), d.ask
        when, title = ask.when, self.say.from_last(d.a, there, now) if there else ""
        if there and there > now and not when:
            when = there         # you can't leave before you arrive
        trips, late = self.look(d.a, d.b, when, ask.arrive and ask.when is not None)
        if not trips:
            d.ask = replace(ask, when=None, day=(when or now).date(), part="")
            return [self.hours(d, edit, self.say.no_trip(d.a, d.b, when, now, late, self.gap(when or now, d.a, d.b)))]
        self.draft = None
        if not is_home(d.b):
            self.store.set("stay", {"place": dataclasses.asdict(d.b), "at": arrival(trips[0]).isoformat()})
            self.recall(d.b)
        self.question = self.ask(ask.dest, d.a, d.b, when, ask.arrive and ask.when is not None, trips, late or title)
        return [self.card(self.question, edit)]

    def look(self, a, b, when, arrive):
        """(trips, a line to put first when they aren't what was asked for, or in their place when there are none)."""
        now = self.now()
        trips = self.trips(a, b, when, True) if arrive else []
        if trips:
            return trips, ""
        start = now if arrive else max(when or now, now)
        found = self.trips(a, b, start, False, later=True)
        if arrive and any(arrival(t) <= when for t in found):      # it isn't late: at that hour, or on that day, nothing is known to run
            return [], ""
        trips = [t for t in found if t.leave - start < A_DAY]
        if found and not trips:
            return [], self.say.first_ride(min(t.leave for t in found), now)
        return trips, self.say.w.TOO_LATE.format(time=clock(when)) if arrive and trips else ""

    def trips(self, a, b, when, arrive, later=False):
        """Best first, with the walk between the front door and the home stop, and with delays if it's soon.
        later: also the ones more than a day after that. They aren't an answer: the timetable of that day may be missing."""
        now, walk = self.now(), timedelta(minutes=self.walk)
        from_home, to_home = walk * (a == self.given), walk * (b == self.given)
        found = self.routes.plan(a, b, when - to_home if arrive else when + from_home, arrive)
        found = [with_walk(t, from_home, to_home) for t in found]
        found = [t for t in found if t.leave >= now - timedelta(minutes=1) and not (arrive and when - t.arrive > TOO_EARLY)]
        if not later:
            found = [t for t in found if t.leave - when < A_DAY]
        return rank([self.live(t) for t in found], when if arrive else None, arrive)

    def live(self, t, again=False):
        """again: for a trip found a while ago, whose delays from Transitous are old too."""
        return add_delays(t, self.sources_again if again else self.sources) if self.is_soon(t) else t

    def is_soon(self, t):
        return t.leave - self.now() < LIVE_AHEAD

    def next(self):
        self.count += 1
        return self.count

    def keep(self, where, value):
        number = self.next()
        where[number] = value
        for old in list(where)[:-KEEP]:
            del where[old]
        return number

    def ask(self, word, a, b, when, arrive, trips, title="", fixed=False):
        q = Question(0, word, a, b, when, arrive, trips, self.now(), title, fixed=fixed)
        q.number = self.keep(self.questions, q)
        return q

    # ---------- the answer and its buttons ----------
    def card(self, q, edit=False, more=False, toast=""):
        t, w, n = q.trips[q.chosen], self.say.w, q.number
        usual = {leg.train: self.store.usual(leg.train, station_code(leg.origin_id)) for leg in t.rides if leg.train}
        followed = self.is_followed(t)
        text = self.say.trip(t, q.a, q.b, self.now(), q.when if q.arrive else None, self.is_soon(t), usual, q.title,
                             self.remind if followed else 0, q.checked, self.strikes_on(t), self.rain_on(t, q.b),
                             self.gap(t.leave, q.a, q.b))
        hour, refresh = (w.B_HOUR, f"hours:{n}"), (w.B_REFRESH, f"refresh:{n}")
        if more:
            keep = [(w.B_SAVE, f"save:{n}")] if not any(p == q.b for _, p in self.saved()) else []
            if q.word and all(plain(q.word) != plain(name) for name, _ in self.saved()):
                keep.append((w.B_WRONG, f"other:{n}"))
            rows = [[hour, refresh], keep, [(w.B_BACK, f"back:{n}")]]
        else:
            first = [(w.B_STOP, f"stop:{n}") if followed else (w.B_FOLLOW, f"follow:{n}")]
            if len(q.trips) > 1:
                first.append((w.B_OTHERS, f"others:{n}"))
            second = [(w.B_LAST, f"last:{n}"), (w.B_MORE, f"more:{n}")]
            if q.fixed:
                second = [refresh]
            elif is_home(q.b):
                second = [hour, refresh]
            rows = [first, second]
        return Reply(text, [row for row in rows if row], edit, toast=toast)

    def on_back(self, q, _):
        if self.draft and self.draft.back == q.number:
            self.draft = None
        return [self.card(q, edit=True)]

    def on_more(self, q, _):
        return [self.card(q, edit=True, more=True)]

    def on_others(self, q, _):
        rest = [(i, t) for i, t in enumerate(q.trips) if i != q.chosen][:6]
        rows = [[(self.say.short_trip(t), f"show:{q.number}:{i}")] for i, t in rest]
        return [Reply(self.say.others(q.a, q.b), rows + [[(self.say.w.B_BACK, f"back:{q.number}")]], edit=True)]

    def on_show(self, q, index):
        if index >= len(q.trips):
            return self.old()
        q.chosen = index
        return [self.card(q, edit=True)]

    def on_hours(self, q, _):
        now = self.now()
        day = max((q.when or now).date(), now.date())
        return [self.hours(Draft(Ask(q.word, day=day), now, q.a, q.b, back=q.number), edit=True)]

    def on_refresh(self, q, _):
        """Looks again: new delays, and new trips if the ones shown have gone."""
        shown, w = q.trips[q.chosen], self.say.w
        try:
            trips, late = ([self.live(shown, again=True)], "") if q.fixed else self.look(q.a, q.b, q.when, q.arrive)
        except Unavailable as e:
            return [Reply(toast=html.unescape(self.say.down(e)))]
        if not trips:
            return [Reply(toast=html.unescape(self.say.no_trip(q.a, q.b, q.when, self.now(), late, self.gap(q.when or self.now(), q.a, q.b))))]
        q.trips, q.checked, q.title = trips, self.now(), late or q.title
        q.chosen = next((i for i, t in enumerate(trips) if rides(t) == rides(shown)), 0)
        return [self.card(q, edit=True, toast=w.DONE)]

    def on_last(self, q, _):
        w, when = self.say.w, max(q.when or self.now(), self.now())
        try:
            t = self.routes.last(q.b, q.a, when)
        except Unavailable as e:
            return [Reply(self.say.down(e), [[(w.B_RETRY, f"last:{q.number}")]])]
        if not t:
            return [Reply(self.say.no_last(q.b, q.a, when))]
        t = self.live(with_walk(t, timedelta(), timedelta(minutes=self.walk) * (q.a == self.given)))
        return [self.card(self.ask("", q.b, q.a, None, False, [t], w.LAST, fixed=True))]     # it can be followed too

    def on_other(self, q, _):
        """The name was right but the place wasn't."""
        try:
            found = self.find(q.word)
        except Unavailable as e:
            return [Reply(toast=html.unescape(self.say.down(e)))]
        if len(found) < 2:
            return [Reply(self.say.w.ONLY_PLACE)]
        for word in (q.word, self.here(q.word)):
            self.store.forget(word)
        return [self.choose(Draft(Ask(q.word, q.when, q.arrive), self.now(), q.a), "b", q.word, found, edit=True)]

    # ---------- following a trip ----------
    def is_followed(self, t):
        f = self.store.get("follow")
        return bool(f) and rides(unpack(f["trip"])) == rides(t)

    def on_follow(self, q, _):
        t = q.trips[q.chosen]
        self.follow(t, q.a, q.b, q.when if q.arrive else None, t.leave - self.now() <= timedelta(minutes=self.remind),
                    {ride(leg): leg.delay for leg in t.rides}, problem(t))
        return [self.card(q, edit=True, toast=self.say.w.FOLLOWING)]

    def follow(self, t, a, b, when, reminded, told, trouble="", title="", lesson=""):
        """told: the delays the owner has already seen. title, lesson: when it isn't the owner who asked, but a day with lessons."""
        self.store.set("follow", {
            "a": dataclasses.asdict(a), "b": dataclasses.asdict(b), "trip": pack(t), "when": when.isoformat() if when else None,
            "reminded": reminded, "told": told, "problem": trouble, "title": title, "lesson": lesson})

    def tap_stop(self, number, *_):
        """Works on old messages too: a reminder must always be easy to silence."""
        self.store.set("follow", None)
        q, toast = self.questions.get(number), self.say.w.STOPPED
        return [self.card(q, edit=True, toast=toast) if q else Reply(edit=True, toast=toast)]

    def followed(self, edit=False):
        f, w = self.store.get("follow"), self.say.w
        if not f:
            return Reply(w.NOT_FOLLOWING, (), edit)
        now, t = self.now(), self.live(unpack(f["trip"]), again=True)
        wanted = datetime.fromisoformat(f["when"]) if f["when"] else None
        text = self.say.trip(t, Place(**f["a"]), Place(**f["b"]), now, wanted, self.is_soon(t), title=f.get("title", ""),
                             followed=self.remind, checked=now, strikes=self.strikes_on(t), rain=self.rain_for(f, t))
        return Reply(text, [[(w.B_REFRESH, "trip:"), (w.B_STOP, "stop:0")]], edit, toast=w.DONE if edit else "")

    def tap_trip(self, *_):
        return [self.followed(edit=True)]

    def offer(self, a, b, when):
        """The watcher's alternative when a followed trip breaks. A new question, so its buttons work."""
        with self.lock:
            try:
                good = [t for t in self.trips(a, b, self.now(), False) if not problem(t)]
            except Unavailable as e:
                self.failed = Draft(Ask("", when, when is not None), self.now(), a, b)
                return [Reply(self.say.down(e), [[(self.say.w.B_RETRY, "again:")]])]
            if when:
                good = rank(good, when, True)
            if not good:
                return [Reply(self.say.w.NO_INSTEAD)]
            self.question = self.ask("", a, b, when, when is not None, good, self.say.w.INSTEAD)
            return [self.card(self.question)]

    def gap(self, when, *places):
        """A line for the days without a timetable around home: what is found then, with trains only, isn't the way one would go."""
        home, now = self.given, self.now()
        if not home or not home.stop_id or not any(distance(home, p) < HOME_NEAR for p in places if p):
            return []
        runs, asked = self.days.get(when.date(), (False, None))
        if not runs and (not asked or now - asked > LOOK_AGAIN):
            try:
                runs = self.routes.runs(home.stop_id, when.date())
            except Unavailable:
                return []
            self.days[when.date()] = runs, now
        return [] if runs else [self.say.no_timetable(when, now)]

    # ---------- strikes ----------
    def area(self, lat, lon):
        """(region, province) of a point in Italy, ("", "") abroad, None if nobody knows. Asked once for each square kilometre."""
        key, areas = f"{lat:.2f},{lon:.2f}", self.store.get("areas") or {}
        if key not in areas:
            try:
                found = self.routes.area_at(round(lat, 2), round(lon, 2))
            except Unavailable:
                found = None
            if not found:
                return None
            areas = dict(list(areas.items())[1 - AREAS:]) | {key: found}
            self.store.set("areas", areas)
        return tuple(areas[key])

    def strikes_on(self, *trips):
        """The ones that touch these trips: that kind of transport, there, at that hour."""
        found, areas = [], set()
        coming = self.strikes.coming() if self.strikes else []
        for leg in (leg for t in trips if t for leg in t.rides if leg.at):
            near = [s for s in coming if strikes.kind(leg.mode) in s.kinds and s.during(leg.start, leg.end)]
            area = near and self.area(*leg.at)
            if area:
                areas.add(area)
                found += [s for s in near if s.near(*area)]
        return strikes.told(found, areas)

    def strikes_near(self, places, day=None):
        """Around these places, on that day or from today on. None: nobody knows in which province they are."""
        coming = [s for s in (self.strikes.coming() if self.strikes else []) if not day or s.on(day)]
        areas = {self.area(p.lat, p.lon) for p in places if p} if coming else {}
        if areas == {None}:
            return None
        areas = {a for a in areas if a}
        return strikes.told([s for s in coming if any(s.near(*a) for a in areas)], areas)

    def strikes_card(self, edit=False):
        w, city = self.say.w, self.city
        again = [[(w.B_RETRY, "strikes:")]]
        area = self.area(city.lat, city.lon)
        if not self.strikes or area == ("", ""):
            return Reply(w.STRIKES_ITALY, (), edit)
        if not self.strikes.fresh():
            try:
                self.strikes.read()
            except Unavailable as e:
                return Reply(self.say.down(e), again, edit)
        found = self.strikes_near([city])
        if found is None:
            return Reply(self.say.down(self.routes.name), again, edit)
        return Reply(self.say.strikes(found, city, self.now(), self.strikes.read_at), (), edit)

    def tap_strikes(self, *_):
        return [self.strikes_card(edit=True)]

    # ---------- rain and snow ----------
    def rain(self, moments):
        return self.weather.worst(moments) if self.weather else None

    def rain_on(self, t, b):
        """What `Say.rain` wants, for one trip."""
        return {"": self.rain(outdoors(t, b))}

    def rain_for(self, f, t):
        """For the followed trip. Going to a lesson, the whole day counts: later the umbrella would be at home."""
        day = self.lesson_day(f)
        return self.lessons.rain_around(day, t) if day else self.rain_on(t, Place(**f["b"]))

    @staticmethod
    def lesson_day(f):
        """The day of the lesson this followed trip goes to. None for any other trip, also the one home."""
        return date.fromisoformat(f["lesson"].split()[0]) if f.get("lesson") and not is_home(Place(**f["b"])) else None

    # ---------- places ----------
    def saved(self):
        """[(name, Place)] of the places the owner gave a name to."""
        found = [(name, self.store.recall(name)) for name in self.store.get("saved") or []]
        return [(name, place) for name, place in found if place]

    def recents(self):
        """Every city has its own. The first one keeps the name it had when there was only that."""
        return "recent" if self.city.name == self.first_city.name else self.here("recent")

    def recent(self):
        return [Place(**p) for p in self.store.get(self.recents()) or []]

    def recall(self, place):
        """The last places, newest first."""
        others = [p for p in self.recent() if distance(p, place) > 100]
        self.store.set(self.recents(), [dataclasses.asdict(p) for p in [place, *others][:4]])

    def suggest(self, kind="go", home=False, skip=None):
        """Buttons with the places the owner uses most. kind: "go" there, or start "from" there."""
        saved = [(name, place) for name, place in self.saved() if distance(place, self.city) < AROUND]
        items = [(self.say.w.MENU_HOME, self.home)] if home and self.home else []
        items += [(f"⭐ {name}", place) for name, place in saved]
        items += [(self.say.label(p.name), p) for p in self.recent() if all(distance(p, s) > 100 for _, s in saved)]
        items = [(label[:40], p) for label, p in items if p != skip][:8]
        if not items:
            return []
        number = self.keep(self.shelves, [p for _, p in items])
        return in_rows([(label, f"{kind}:{number}:{i}") for i, (label, _) in enumerate(items)], 2)

    def offered(self, number, value, index, kind=Place):
        """What was on that button. kind: a button of another list with the same number isn't good."""
        shelf = self.shelves.get(number) or []
        return shelf[index] if value and index < len(shelf) and isinstance(shelf[index], kind) else None

    def tap_go(self, *data):
        place = self.offered(*data)
        if not place:
            return self.old()
        d = self.waiting()
        d = d if d and d.wants == "to" else Draft(Ask(), self.now())
        d.b = place
        return self.solve(d, edit=True)

    def tap_from(self, *data):
        place, d = self.offered(*data), self.waiting()
        if not place or not d or d.wants != "from":
            return self.old()
        d.a = place
        return self.solve(d, edit=True)

    def places(self, edit=False, toast=""):
        w = self.say.w
        saved = self.saved()
        rows = self.suggest() + ([[(w.B_REMOVE, "remove:")]] if saved else [])
        return Reply(w.PLACES if saved else w.NO_PLACES, rows, edit, toast=toast)

    def tap_places(self, *_):
        return [self.places(edit=True)]

    def tap_remove(self, *_):
        saved = self.saved()
        number = self.keep(self.shelves, [name for name, _ in saved])
        rows = in_rows([(f"❌ {name}", f"forget:{number}:{i}") for i, (name, _) in enumerate(saved)], 2)
        return [Reply(self.say.w.WHICH_REMOVE, rows + [[(self.say.w.B_BACK, "places:")]], edit=True)]

    def tap_forget(self, *data):
        name = self.offered(*data, str)
        if not name:
            return self.old()
        self.store.forget(name)
        self.store.set("saved", [n for n in self.store.get("saved") or [] if n != name])
        return [self.places(edit=True, toast=self.say.w.DONE)]

    def on_save(self, q, _):
        self.naming = q.b
        w = self.say.w
        return [Reply(w.NAME_IT.format(place=self.say.name(q.b.name)), [[(w.B_CANCEL, "noname:")]])]

    def tap_noname(self, *_):
        self.naming = None
        return [Reply(self.say.w.NOT_SAVED, (), edit=True)]

    def name(self, text):
        """The name for the place, or None if this was a new question instead."""
        w, name = self.say.w, " ".join(text.split())
        try:
            ask = asking.read(name, self.now(), self.language)
        except asking.BadTime:
            ask = None
        if ask and ask.dest and (ask.when or ask.day or ask.origin):
            self.naming = None
            return None
        if not ask or ask.dest != name or len(name) > NAME_LIMIT:      # "casa", "21", "a Isola"
            return [Reply(w.NOT_A_NAME, [[(w.B_CANCEL, "noname:")]])]
        self.store.remember(name, self.naming)
        others = [n for n in self.store.get("saved") or [] if plain(n) != plain(name)]
        self.store.set("saved", [*others, name])
        self.naming = None
        return [Reply(w.SAVED.format(name=html.escape(name, quote=False)))]

    # ---------- settings ----------
    def settings(self, edit=False, toast=""):
        w = self.say.w
        text = w.SETTINGS.format(city=esc(self.city.name), language=w.NAME, remind=self.remind)
        rows = [[(w.B_CITY, "set:city"), (w.B_HOME, "set:home")], [(w.B_LANGUAGE, "set:lang"), (w.B_REMIND, "set:remind")]]
        return Reply(text, rows, edit, toast=toast)

    def ask_language(self, edit=False):
        w = self.say.w
        return Reply(w.ASK_LANGUAGE, languages() + [[(w.B_BACK, "set:")]], edit)

    def tap_set(self, what, *_):
        w = self.say.w
        back = [[(w.B_BACK, "set:")]]
        if what == "city":
            return [self.ask_city(edit=True)]
        if what == "home":
            return [self.home_card(edit=True)]
        if what == "lang":
            return [self.ask_language(edit=True)]
        if what == "walk":
            return [Reply(w.ASK_WALK, numbers("walk", WALKS) + [[(w.B_BACK, "set:home")]], edit=True)]
        if what == "remind":
            return [Reply(w.ASK_REMIND, numbers("remind", REMINDS) + back, edit=True)]
        return [self.settings(edit=True)]

    def tap_walk(self, number, *_):
        return self.set_number("walk", number, WALKS) or [self.home_card(edit=True, toast=self.say.w.DONE)]

    def tap_remind(self, number, *_):
        return self.set_number("remind", number, REMINDS) or [self.settings(edit=True, toast=self.say.w.DONE)]

    def tap_first(self, number, *_):
        return self.set_number("walk", number, WALKS) or [Reply(self.say.w.WALK_SET.format(n=number), (), edit=True)]

    def set_number(self, key, number, allowed):
        if not any(number in row for row in allowed):
            return self.old()
        self.store.set(key, number)

    # ---------- departures ----------
    def departures_at(self, words):
        """Near a place that was written, near you if you sent your position, otherwise near home."""
        if not words:
            place = self.spot[0] if self.spot and self.now() < self.spot[1] else self.home
            return [self.departures(place) if place else Reply(self.say.w.FROM_WHERE, [[(self.say.w.B_SET_HOME, "home:set")]])]
        try:
            ask = asking.read(words, self.now(), self.language)
            word = ask and (ask.dest or ask.origin) or words
            if word == asking.HOME:
                return [self.departures(self.home) if self.home else self.ask_home()]
            known = self.known(word)
            found = [known] if known else self.find(word)
        except asking.BadTime as e:
            return [Reply(self.say.bad_time(e))]
        except Unavailable as e:
            return [Reply(self.say.down(e))]
        return [self.departures(found[0]) if found else Reply(self.say.not_found(word, self.city))]

    def tap_near(self, number, value, index):
        """value: "road" for trams and buses, anything else for metro and trains."""
        place = self.home if number == "home" else self.offered(number, "0", 0)
        return [self.departures(place, value == "road", edit=True)] if place else self.old()

    def departures(self, place, road=False, edit=False):
        """Metro and trains first, trams and buses behind a button: together they are too long for a phone."""
        now, w = self.now(), self.say.w
        here = "near:home" if is_home(place) else f"near:{self.keep(self.shelves, [place])}"
        again = f"{here}:{'road' if road else 'rail'}"
        try:
            for radius in (self.radius,) if place == self.given else (300, 900):      # further only if there's nothing close
                found = self.routes.departures(place.stop_id, radius, 80, (place.lat, place.lon))
                if found:
                    break
        except Unavailable as e:
            return Reply(self.say.down(e), [[(w.B_RETRY, again)]], edit)
        boards, partial = {}, False
        for station in list(dict.fromkeys(station_code(d.stop_id) for d in found if d.train))[:3]:
            try:
                boards |= {b.number: b for b in self.trains.board(station)}
            except Unavailable:
                partial = True
        groups = defaultdict(list)
        for d in found:
            d = compare(d, boards.get(d.train), self.trains.name)
            if d.when + timedelta(minutes=max(d.delay or 0, 0)) >= now:
                groups[(d.mode, d.line, d.headsign)].append(d)
        both = len({key[0] in ROAD for key in groups}) == 2
        shown = [key for key in groups if not both or (key[0] in ROAD) == road]      # the ones that leave first are first
        rows = [(*key, groups[key][:3]) for key in sorted(shown[:LINES], key=line_order)]
        other = [(w.B_RAIL, f"{here}:rail") if road else (w.B_ROAD, f"{here}:road")] if both else []
        return Reply(self.say.departures(place, rows, now, partial, len(shown) > LINES, self.gap(now, place)), [[*other, (w.B_REFRESH, again)]], edit, toast=w.DONE if edit else "")


# ---------- small tools ----------
def command(text):
    """(what to do, the rest) for "/partenze", "🚉 Partenze" and "partenze Cadorna", in any language. ("", "") if it isn't one."""
    first, _, rest = text.strip().partition(" ")
    if first.startswith("/"):
        name = first[1:].partition("@")[0].lower()
        return "hello" if name == "start" else COMMANDS.get(name, "help"), rest.strip()
    if plain(text) in WORDS:
        return WORDS[plain(text)], ""
    if WORDS.get(first.lower()) == "departures":
        return "departures", rest.strip()
    if STRIKES & set(plain(text).split()):       # "c'è sciopero domani?"
        return "strikes", ""
    return "", ""


def merged(old, new):
    """The last thing said wins; what it doesn't say stays as it was."""
    when, arrive = (new.when, new.arrive) if new.when else (old.when, old.arrive)
    if new.day and not new.when and old.when:      # "and tomorrow?": the same hour
        when = datetime.combine(new.day, old.when.time(), old.when.tzinfo)
    return Ask(new.dest or old.dest, when, arrive, new.origin or old.origin, new.day or old.day, new.part or old.part)


def line_order(key):
    """Metro first, then trains; 2 before 10."""
    mode, line, headsign = key
    number = re.search(r"\d+", line)
    return MODES.index(mode) if mode in MODES else len(MODES), int(number[0][:9]) if number else 0, line, headsign


def compare(d, b, source):
    """The delay on the station's board against the one already there."""
    if not b or b.delay is None:
        return d
    readings = (Reading(source, b.delay), *d.readings)
    delay, low, cancelled, maybe = combine(readings)
    return replace(d, readings=readings, delay=delay, low=low, cancelled=cancelled, maybe_cancelled=maybe, track=b.track or d.track)


def languages():
    return [[(w.NAME, f"lang:{code}") for code, w in LANGS.items()]]


def with_walk(t, before, after):
    """Adds the minutes between the front door and the home stop."""
    legs = t.legs
    if before:
        legs = (Leg("WALK", "", legs[0].start - before, legs[0].start, HOME, legs[0].origin),) + legs
    if after:
        legs = legs + (Leg("WALK", "", legs[-1].end, legs[-1].end + after, legs[-1].dest, HOME),)
    return Trip(legs)


def rides(t):
    """What makes two trips the same one, whatever the delays."""
    return [(leg.line, leg.start) for leg in t.legs]


def ride(leg):
    """The name of a ride in the notes about what the owner has been told."""
    return str(leg.train) if leg.train else f"{leg.line} {leg.start.isoformat()}"


def pack(t):
    """A trip for the database."""
    return [{**dataclasses.asdict(leg), "start": leg.start.isoformat(), "end": leg.end.isoformat()} for leg in t.legs]


def unpack(legs):
    """What an older version saved has fewer fields: they are empty."""
    return Trip(tuple(Leg(**{**leg, "start": datetime.fromisoformat(leg["start"]), "end": datetime.fromisoformat(leg["end"]),
                             "at": tuple(leg["at"]) if leg.get("at") else None,
                             "readings": tuple(Reading(*r) for r in leg.get("readings", ())),
                             "seen": tuple(leg.get("seen", ())), "alerts": tuple(leg.get("alerts", ()))}) for leg in legs))
