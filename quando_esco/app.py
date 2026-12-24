"""The conversation: what was asked, what is still missing, what a button does.

Knows nothing about Telegram: it gets words, positions and taps, and returns replies."""
import dataclasses
import html
import math
import re
import threading
from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import datetime, time, timedelta

from . import asking
from .asking import Ask
from .lang import FIRST, LANGS
from .live import add_delays, arrival, problem, rank
from .model import Leg, Place, Reply, Trip, Unavailable
from .routes import station_code
from .texts import HERE, HOME, Say, clock

LIVE_AHEAD = timedelta(hours=2)        # further ahead today's delays say nothing
POSITION_LASTS = timedelta(minutes=30)
STAY_LASTS = timedelta(hours=12)       # "torno a casa" starts from where you went, for this long
DRAFT_LASTS = timedelta(minutes=10)    # how long an unfinished question waits for its missing piece
TALK_LASTS = timedelta(hours=6)        # how long "at 10" still means the last trip
KEEP = 20                              # answers whose buttons still work
ROAD = ("TRAM", "BUS")
MODES = ("SUBWAY", "SUBURBAN", "REGIONAL_RAIL", "TRAM", "BUS")
WALKS = ((0, 2, 3, 5), (7, 10, 15))    # minutes offered as buttons
REMINDS = ((5, 10, 15), (20, 30))
NAME_LIMIT = 30


def plain(text):
    return " ".join(re.findall(r"\w+", text.lower()))


# Commands work in every language at any time: {"partenze": "departures", "departures": "departures", ...}
COMMANDS = {name: what for w in LANGS.values() for what, name in ({k: v[0] for k, v in w.COMMANDS.items()} | w.SHORTCUTS).items()}
# The same without the slash, and the fixed buttons. "casa" alone isn't the command: it means going home
WORDS = {name: what for name, what in COMMANDS.items() if what != "walk"}
WORDS |= {plain(label): what for w in LANGS.values() for label, what in ((w.MENU_DEPARTURES, "departures"), (w.MENU_PLACES, "places"))}
HELLO = {word for w in LANGS.values() for word in w.HELLO}
THANKS = {word for w in LANGS.values() for word in w.THANKS}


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


class App:
    def __init__(self, store, routes, trains, home, radius, stations, now):
        self.store, self.routes, self.trains, self.now = store, routes, trains, now
        self.home, self.radius, self.stations = home, radius, stations
        self.lock = threading.RLock()          # the watcher asks for alternatives from its own thread
        self.count = int(now().timestamp()) % 100_000   # numbers of before a restart aren't used again
        self.questions, self.shelves = {}, {}  # number: Question, and number: places offered as buttons
        self.question = None                   # the last one
        self.draft = self.failed = None        # failed: a service didn't answer, "try again" uses it
        self.naming = None                     # the place waiting for a name
        self.spot = None                       # (Place, until)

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
            text = re.sub(r"^[^\w/]+", "", text)      # the fixed buttons begin with a picture
            what, rest = command(text)
            if what:
                self.draft = self.naming = None
                return self.run(what, rest)
            w = self.say.w
            if plain(text) in HELLO:
                return [Reply(w.HI, self.suggest())]
            if plain(text) in THANKS:
                return [Reply(w.YOU_ARE_WELCOME)]
            if self.naming:
                done = self.name(text)
                if done:
                    return done
            return self.understand(text)

    def position(self, lat, lon):
        with self.lock:
            place = Place(HERE, round(lat, 3), round(lon, 3))      # about 100 m: enough to find a stop
            self.spot = (place, self.now() + POSITION_LASTS)
            d = self.waiting()
            if d and d.wants == "from":
                d.a = place
                return self.solve(d)
            return [Reply(self.say.w.GOT_POSITION, self.suggest(home=True))]

    def run(self, what, rest):
        w = self.say.w
        if what == "departures":
            return self.departures_at(rest)
        if what == "places":
            return [self.places()]
        if what == "trip":
            return [self.followed()]
        if what == "delays":
            since = self.now().date() - timedelta(days=30)
            return [Reply(self.say.delays([r for s in self.stations for r in self.store.summary(s, since)], 30))]
        if what == "settings":
            return [self.settings()]
        if what == "language":
            return [self.ask_language()]
        if what == "walk":
            if rest.isdecimal() and int(rest) <= 60:
                self.store.set("walk", int(rest))
                return [Reply(w.WALK_SET.format(n=int(rest)))]
            return [Reply(w.ASK_WALK, numbers("first", WALKS))]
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
            handler = getattr(self, f"tap_{kind}", None)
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
        if self.store.get("walk") is None:
            replies.append(Reply(w.ASK_WALK, numbers("first", WALKS)))
        return replies

    # ---------- from words to a question ----------
    def waiting(self):
        """The unfinished question, unless it's too old to still be about that."""
        if self.draft and self.now() - self.draft.at > DRAFT_LASTS:
            self.draft = None
        return self.draft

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
        except asking.BadTime:
            return [Reply(w.BAD_TIME)]
        if not ask or not (ask.dest or ask.origin or ask.when or ask.day):
            return [Reply(w.WHERE_TO, self.suggest())]
        return self.solve(self.join(ask, d, q))

    def join(self, ask, d, q):
        """What was just said, together with what was said before."""
        now = self.now()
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
                return [Reply(w.WHERE_FROM, self.suggest("from", skip=d.b), edit)]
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
            setattr(d, side, self.home)
            return None
        known = self.store.recall(word)
        found = [known] if known else self.routes.find(word)
        if not found:           # the rest of the question is kept: only this word has to be written again
            d.ask = replace(d.ask, **{"origin" if side == "a" else "dest": ""})
            d.wants = "from" if side == "a" else "to"
            return [Reply(self.say.not_found(word), (), edit)]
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
        self.store.remember(d.word, d.found[index])
        setattr(d, d.side, d.found[index])
        return self.solve(d, edit=True)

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
            return [self.hours(d, edit, self.say.no_trip(d.a, d.b))]
        self.draft = None
        if d.b != self.home:
            self.store.set("stay", {"place": dataclasses.asdict(d.b), "at": arrival(trips[0]).isoformat()})
            self.recall(d.b)
        self.question = self.ask(ask.dest, d.a, d.b, when, ask.arrive and ask.when is not None, trips, late or title)
        return [self.card(self.question, edit)]

    def look(self, a, b, when, arrive):
        """(trips, a line to put first when they aren't what was asked for)."""
        now = self.now()
        trips = self.trips(a, b, max(when, now) if when and not arrive else when or now, arrive)
        if trips or not arrive:
            return trips, ""
        return self.trips(a, b, now, False), self.say.w.TOO_LATE.format(time=clock(when))

    def trips(self, a, b, when, arrive):
        """Best first, with the walk between the front door and the home stop, and with delays if it's soon."""
        now, walk = self.now(), timedelta(minutes=self.walk)
        from_home, to_home = walk * (a == self.home), walk * (b == self.home)
        found = self.routes.plan(a, b, when - to_home if arrive else when + from_home, arrive)
        found = [with_walk(t, from_home, to_home) for t in found]
        found = [t for t in found if t.leave >= now - timedelta(minutes=1)]
        return rank([self.live(t) for t in found], when if arrive else None, arrive)

    def live(self, t):
        return add_delays(t, self.trains) if self.is_soon(t) else t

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
                             self.remind if followed else 0, q.checked)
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
            elif q.b == self.home:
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
            trips, late = ([self.live(shown)], "") if q.fixed else self.look(q.a, q.b, q.when, q.arrive)
        except Unavailable as e:
            return [Reply(toast=html.unescape(self.say.down(e)))]
        if not trips:
            return [Reply(toast=html.unescape(self.say.no_trip(q.a, q.b)))]
        q.trips, q.checked, q.title = trips, self.now(), late or q.title
        q.chosen = next((i for i, t in enumerate(trips) if rides(t) == rides(shown)), 0)
        return [self.card(q, edit=True, toast=w.DONE)]

    def on_last(self, q, _):
        w = self.say.w
        try:
            t = self.routes.last(q.b, q.a, max(q.when or self.now(), self.now()))
        except Unavailable as e:
            return [Reply(self.say.down(e), [[(w.B_RETRY, f"last:{q.number}")]])]
        if not t:
            return [Reply(w.NO_LAST)]
        t = self.live(with_walk(t, timedelta(), timedelta(minutes=self.walk) * (q.a == self.home)))
        return [self.card(self.ask("", q.b, q.a, None, False, [t], w.LAST, fixed=True))]     # it can be followed too

    def on_other(self, q, _):
        """The name was right but the place wasn't."""
        try:
            found = self.routes.find(q.word)
        except Unavailable as e:
            return [Reply(toast=html.unescape(self.say.down(e)))]
        if len(found) < 2:
            return [Reply(self.say.w.ONLY_PLACE)]
        self.store.forget(q.word)
        return [self.choose(Draft(Ask(q.word, q.when, q.arrive), self.now(), q.a), "b", q.word, found, edit=True)]

    # ---------- following a trip ----------
    def is_followed(self, t):
        f = self.store.get("follow")
        return bool(f) and rides(unpack(f["trip"])) == rides(t)

    def on_follow(self, q, _):
        t, now = q.trips[q.chosen], self.now()
        self.store.set("follow", {
            "a": dataclasses.asdict(q.a), "b": dataclasses.asdict(q.b), "trip": pack(t),
            "when": q.when.isoformat() if q.when and q.arrive else None,
            "reminded": t.leave - now <= timedelta(minutes=self.remind),
            "told": {str(leg.train): leg.delay for leg in t.rides if leg.train}, "problem": problem(t)})
        return [self.card(q, edit=True, toast=self.say.w.FOLLOWING)]

    def tap_stop(self, number, *_):
        """Works on old messages too: a reminder must always be easy to silence."""
        self.store.set("follow", None)
        q, toast = self.questions.get(number), self.say.w.STOPPED
        return [self.card(q, edit=True, toast=toast) if q else Reply(edit=True, toast=toast)]

    def followed(self, edit=False):
        f, w = self.store.get("follow"), self.say.w
        if not f:
            return Reply(w.NOT_FOLLOWING, (), edit)
        now, t = self.now(), self.live(unpack(f["trip"]))
        wanted = datetime.fromisoformat(f["when"]) if f["when"] else None
        text = self.say.trip(t, Place(**f["a"]), Place(**f["b"]), now, wanted, self.is_soon(t), followed=self.remind, checked=now)
        return Reply(text, [[(w.B_REFRESH, "trip:"), (w.B_STOP, "stop:0")]], edit, toast=w.DONE if edit else "")

    def tap_trip(self, *_):
        return [self.followed(edit=True)]

    def offer(self, a, b, when):
        """The watcher's alternative when a followed trip breaks. A new question, so its buttons work."""
        with self.lock:
            good = [t for t in self.trips(a, b, self.now(), False) if not problem(t)]
            if when:
                good = rank(good, when, True)
            if not good:
                return [Reply(self.say.w.NO_INSTEAD)]
            self.question = self.ask("", a, b, when, when is not None, good, self.say.w.INSTEAD)
            return [self.card(self.question)]

    # ---------- places ----------
    def saved(self):
        """[(name, Place)] of the places the owner gave a name to."""
        found = [(name, self.store.recall(name)) for name in self.store.get("saved") or []]
        return [(name, place) for name, place in found if place]

    def recent(self):
        return [Place(**p) for p in self.store.get("recent") or []]

    def recall(self, place):
        """The last places, newest first."""
        others = [p for p in self.recent() if distance(p, place) > 100]
        self.store.set("recent", [dataclasses.asdict(p) for p in [place, *others][:4]])

    def suggest(self, kind="go", home=False, skip=None):
        """Buttons with the places the owner uses most. kind: "go" there, or start "from" there."""
        saved = self.saved()
        items = [(self.say.w.MENU_HOME, self.home)] if home else []
        items += [(f"⭐ {name}", place) for name, place in saved]
        items += [(self.say.label(p.name), p) for p in self.recent() if all(distance(p, s) > 100 for _, s in saved)]
        items = [(label[:40], p) for label, p in items if p != skip][:8]
        if not items:
            return []
        number = self.keep(self.shelves, [p for _, p in items])
        return in_rows([(label, f"{kind}:{number}:{i}") for i, (label, _) in enumerate(items)], 2)

    def offered(self, number, value, index):
        shelf = self.shelves.get(number) or []
        return shelf[index] if value and index < len(shelf) else None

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
        name = self.offered(*data)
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
        text = w.SETTINGS.format(language=w.NAME, walk=self.walk, remind=self.remind)
        return Reply(text, [[(w.B_LANGUAGE, "set:lang")], [(w.B_WALK, "set:walk"), (w.B_REMIND, "set:remind")]], edit, toast=toast)

    def ask_language(self, edit=False):
        w = self.say.w
        return Reply(w.ASK_LANGUAGE, languages() + [[(w.B_BACK, "set:")]], edit)

    def tap_set(self, what, *_):
        w = self.say.w
        back = [[(w.B_BACK, "set:")]]
        if what == "lang":
            return [self.ask_language(edit=True)]
        if what == "walk":
            return [Reply(w.ASK_WALK, numbers("walk", WALKS) + back, edit=True)]
        if what == "remind":
            return [Reply(w.ASK_REMIND, numbers("remind", REMINDS) + back, edit=True)]
        return [self.settings(edit=True)]

    def tap_walk(self, number, *_):
        return self.set_number("walk", number, WALKS) or [self.settings(edit=True, toast=self.say.w.DONE)]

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
            return [self.departures(self.spot[0] if self.spot and self.now() < self.spot[1] else self.home)]
        try:
            ask = asking.read(words, self.now(), self.language)
            word = ask and (ask.dest or ask.origin) or words
            if word == asking.HOME:
                return [self.departures(self.home)]
            known = self.store.recall(word)
            found = [known] if known else self.routes.find(word)
        except asking.BadTime:
            return [Reply(self.say.w.BAD_TIME)]
        except Unavailable as e:
            return [Reply(self.say.down(e))]
        return [self.departures(found[0]) if found else Reply(self.say.not_found(word))]

    def tap_near(self, number, value, index):
        """value: "road" for trams and buses, anything else for metro and trains."""
        place = self.home if number == "home" else self.offered(number, "0", 0)
        return [self.departures(place, value == "road", edit=True)] if place else self.old()

    def departures(self, place, road=False, edit=False):
        """Metro and trains first, trams and buses behind a button: together they are too long for a phone."""
        now, w = self.now(), self.say.w
        here = "near:home" if place == self.home else f"near:{self.keep(self.shelves, [place])}"
        again = f"{here}:{'road' if road else 'rail'}"
        try:
            found = self.routes.departures(place.stop_id, self.radius if place == self.home else 300, 80, (place.lat, place.lon))
        except Unavailable as e:
            return Reply(self.say.down(e), [[(w.B_RETRY, again)]], edit)
        delays, partial = {}, False
        for station in list(dict.fromkeys(station_code(d.stop_id) for d in found if d.train))[:3]:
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
        both = len({key[0] in ROAD for key in order}) == 2
        rows = [(*key, groups[key][:3]) for key in order if not both or (key[0] in ROAD) == road][:14]
        other = [(w.B_RAIL, f"{here}:rail") if road else (w.B_ROAD, f"{here}:road")] if both else []
        return Reply(self.say.departures(place, rows, now, partial), [[*other, (w.B_REFRESH, again)]], edit, toast=w.DONE if edit else "")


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
    return "", ""


def merged(old, new):
    """The last thing said wins; what it doesn't say stays as it was."""
    when, arrive = (new.when, new.arrive) if new.when else (old.when, old.arrive)
    if new.day and not new.when and old.when:      # "and tomorrow?": the same hour
        when = datetime.combine(new.day, old.when.time(), old.when.tzinfo)
    return Ask(new.dest or old.dest, when, arrive, new.origin or old.origin, new.day or old.day, new.part or old.part)


def in_rows(items, n):
    return [items[i:i + n] for i in range(0, len(items), n)]


def numbers(kind, rows):
    return [[(str(n), f"{kind}:{n}") for n in row] for row in rows]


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


def pack(t):
    """A trip for the database."""
    return [{**dataclasses.asdict(leg), "start": leg.start.isoformat(), "end": leg.end.isoformat()} for leg in t.legs]


def unpack(legs):
    return Trip(tuple(Leg(**{**leg, "start": datetime.fromisoformat(leg["start"]), "end": datetime.fromisoformat(leg["end"])})
                      for leg in legs))


def distance(a, b):
    """Metres. Flat-earth is fine inside a region."""
    x = math.radians(b.lon - a.lon) * math.cos(math.radians((a.lat + b.lat) / 2))
    return 6_371_000 * math.hypot(x, math.radians(b.lat - a.lat))
