"""Lessons and exams: the calendar the owner sends, where the buildings are, the plan of a day.

It's a part of the conversation, so it works together with app.py. When to write is decided by daily.py."""
import dataclasses
import hashlib
import json
import re
from collections import defaultdict
from dataclasses import dataclass, field, replace
from datetime import date, datetime, time, timedelta

from . import agenda, asking
from .asking import Ask
from .grammar import GRAMMARS
from .lang import LANGS
from .model import Lesson, Place, Reply, Trip, Unavailable
from .rooms import CAMPUSES, campus_near
from .texts import HERE, clock, esc, nice
from .tools import distance, in_rows, is_home, numbers, plain
from .weather import outdoors

EVENING = time(20, 30)                 # when tomorrow's plan is sent
EARLY = 5                              # minutes before the start, until the owner chooses
EARLIES = ((0, 5, 10), (15, 20, 30))
AFTER = timedelta(minutes=5)           # from the end of a lesson to the street
FOREVER = "9999-12-31"
NEXT_DAYS = 7
SHOWN = 6                              # courses on the first list, besides the ones already chosen
MOST = 90                              # Telegram takes 100 buttons
LISTED = 8                             # lessons listed in a message
SAME_SPOT = 100                        # metres
BREAK = timedelta(minutes=45)          # between two lessons: long enough to look for a room
AT_LEAST = timedelta(hours=1)          # nobody knows when an exam ends, or if it starts at 9:00 or at 9:15
SOON_TAKEN = timedelta(minutes=30)     # a room free for less isn't worth the stairs

EXAMS = re.compile(r"\W*(?P<kind>" + "|".join(word for w in LANGS.values() for word in w.EXAM_WORDS) + r")\b[\s:,]*", re.I)
ABOUT = re.compile(r"(?:di|del|della|dell['’]|of)\b\s*", re.I)
AT = re.compile(r"\s(?:a|ad|in|at)\s+(?=\S)", re.I)
IN_ROOM = re.compile(r"\b(?:in\s+)?(?:aula|room)\s+(?P<room>.+)$", re.I)
BARE_HOUR = re.compile(r"\b\d{1,2}[:.]\d{2}\b")


@dataclass
class Incoming:
    """A calendar that was read but not saved: only the lessons with a tick will be."""
    courses: list                      # [(name, [Lesson])], the likely ones first
    chosen: set
    shown: int


@dataclass
class Day:
    """The lessons of a day and the way there and back."""
    date: date
    lessons: list
    moves: list = field(default_factory=list)      # (lesson, next lesson, metres), when both places are known
    home: Place | None = None
    first: Place | None = None
    last: Place | None = None
    goes: list = field(default_factory=list)       # trips, best first
    backs: list = field(default_factory=list)
    why: str = ""                      # why there's no way there: "spot", "home", "down" or "trip"
    lost: str = ""                     # the building that isn't on the map
    guess: str = ""                    # the same, when another one of that day is used instead
    instead: str = ""

    @property
    def go(self) -> Trip | None:
        return next(iter(self.goes), None)

    @property
    def back(self) -> Trip | None:
        return next(iter(self.backs), None)


@dataclass
class Checked:
    """What the university's page says about the lessons of a day."""
    wrong: list = field(default_factory=list)      # (lesson, the room it seems to be in, None if nobody knows): its own is free
    breaks: list = field(default_factory=list)     # (from, to, building, [names of the free rooms])
    empty: bool = False                # nothing at all is booked that day
    sure: bool = False                 # every lesson that isn't over is in its room


class Lessons:
    def __init__(self, app, read=agenda.read):
        self.app, self.store, self.read = app, app.store, read
        self.fresh = False             # a calendar was just saved: when the buildings are all known, say that it's ready

    @property
    def say(self):
        return self.app.say

    @property
    def early(self):
        chosen = self.store.get("early")
        return EARLY if chosen is None else chosen

    # ---------- what is known ----------
    def coming(self):
        now = self.app.now()
        return [x for x in self.store.lessons() if x.end > now]

    def on(self, day):
        return [x for x in self.store.lessons() if x.start.date() == day]

    def spots(self):
        """{building: {"spot": its name, "place": where it is, None if the owner skipped the question}}"""
        return self.store.get("spots") or {}

    def where(self, lesson):
        known = self.spots().get(plain(lesson.spot)) or {}
        return Place(**known["place"]) if known.get("place") else None

    def quiet(self, day):
        """Nothing is written about this day."""
        return day.isoformat() < (self.store.get("paused") or "") or day.isoformat() in (self.store.get("off") or [])

    def key(self, day):
        """Changes when anything that matters for that day does: then its plan has to be made again."""
        facts = [[x.title, x.start.isoformat(), x.end.isoformat(), x.room, (self.spots().get(plain(x.spot)) or {}).get("place")] for x in self.on(day)]
        return f"{day.isoformat()} {hashlib.sha256(json.dumps([facts, self.early]).encode()).hexdigest()[:12]}"

    # ---------- the plan of a day ----------
    def plan(self, day, go=True, back=True):
        """Asks for the way there (if the first lesson is still to come) and for the way back. Two requests at most."""
        app, now, items = self.app, self.app.now(), self.on(day)
        at = [self.where(x) for x in items]
        known = [(x, place) for x, place in zip(items, at) if place]
        p = Day(day, items, [(x, y, distance(a, b)) for x, y, a, b in zip(items, items[1:], at, at[1:]) if a and b and distance(a, b) > SAME_SPOT])
        begin, end = items[0].start, max(items, key=lambda x: x.end)
        if not known:
            p.why, p.lost = "spot", items[0].spot
            return p
        p.first, p.last = known[0][1], known[-1][1]
        if not at[0]:
            p.guess, p.instead = items[0].spot, known[0][0].room or known[0][0].spot
        p.home = app.home_near(p.first)
        if not p.home:
            p.why = "home"
            return p
        try:
            if go and begin > now and distance(p.home, p.first) > SAME_SPOT:
                p.goes = app.look(p.home, p.first, begin - timedelta(minutes=self.early), True)[0]
                p.why = "" if p.goes else "trip"
            if back and end.end > end.start and end.end + AFTER > now and distance(p.home, p.last) > SAME_SPOT:      # nobody knows when an exam ends
                p.backs = app.trips(p.last, p.home, end.end + AFTER, False)
        except Unavailable:
            p.why = "down"
        return p

    def rain(self, p):
        """What `Say.rain` wants. Where there isn't a trip, the hours of the lessons will do."""
        if not p.first:
            return {}
        end = max(p.lessons, key=lambda x: x.end)
        go, back = [(p.first.lat, p.first.lon, p.lessons[0].start)], []
        if p.go:
            go = outdoors(p.go, p.first)
        if p.back:
            back = outdoors(p.back, p.home)
        elif end.end > end.start:              # nobody knows when an exam ends
            back = [(p.last.lat, p.last.lon, end.end + AFTER)]
            if p.go and p.home:                # going back takes about as long
                back.append((p.home.lat, p.home.lon, end.end + AFTER + (p.go.arrive - p.go.leave)))
        return {"go": self.app.rain(go), "back": self.app.rain(back)}

    def rain_around(self, day, t):
        """The same, knowing only the way there. Nothing is asked to the route service.
        Lessons and home may have changed since that trip was chosen: its reminder has to come anyway."""
        if not self.on(day):
            return {}
        p = self.plan(day, go=False, back=False)
        p.goes = [t]
        return self.rain(p)

    # ---------- the rooms of the university ----------
    def check(self, day):
        """Is every lesson in its room, and where to sit between two of them. None: nobody knows."""
        items = [x for x in self.on(day) if x.room and x.end >= self.app.now()]
        campus = next((c for c in (campus_near(self.where(x)) for x in items) if c), None)
        if not campus or not self.app.rooms:
            return None
        try:
            page = self.app.rooms.page(campus, day)
        except Unavailable:
            return None
        if page.empty:
            return Checked(empty=True)
        out, rooms = Checked(), [page.find_all(x.room) for x in items]
        for x, its in zip(items, rooms):
            end = max(x.end, x.start + AT_LEAST)
            if its and not any(room.taken(x.start, end) for room in its):
                held = page.held(x.title, x.start, end)
                out.wrong.append((x, held and held.name))
        for x, y, its in zip(items, items[1:], rooms[1:]):
            if its and y.start - x.end >= BREAK:
                free = [r.name for r, _ in page.free(x.end, y.start) if r.building == its[0].building]
                out.breaks += [(x.end, y.start, its[0].building, free)] if free else []
        out.sure = all(rooms) and not out.wrong
        return out

    def free_rooms(self, campus="", building="", edit=False):
        """Rooms nobody has booked for the next half hour. Without a building: the one of today's lessons, or the one with more of them."""
        app, w, now = self.app, self.say.w, self.app.now()
        if not campus:
            campus, building = self.campus_now()
        if not campus:
            return Reply(w.ROOMS_WHERE, [[(place.name, f"rooms:{code}:") for code, place in CAMPUSES.items()]], edit)
        place, again = CAMPUSES[campus].name, (w.B_REFRESH, f"rooms:{campus}:{building}"[:60])
        try:
            page = app.rooms.page(campus, now.date())
        except Unavailable as e:
            return Reply(self.say.down(e), [[(w.B_RETRY, again[1])]], edit)
        if page.empty:
            return Reply(w.ROOMS_HOLIDAY.format(campus=place), (), edit)
        if not page.opens <= now < page.closes - SOON_TAKEN:
            return Reply(w.ROOMS_NIGHT, (), edit)
        free = defaultdict(list)
        for room, until in sorted(page.free(now, now + SOON_TAKEN), key=lambda x: x[1], reverse=True):      # to study: the longest first
            free[room.building].append((room.name, until if until < page.closes else None))
        most = sorted(free, key=lambda b: -len(free[b]))
        building = building or next(iter(most), "")
        others = [(w.B_BUILDING.format(building=b, n=len(free[b])), f"rooms:{campus}:{b}") for b in most if b != building][:SHOWN]
        elsewhere = [(x.name, f"rooms:{code}:") for code, x in CAMPUSES.items() if code != campus]
        return Reply(self.say.free_rooms(place, building, free.get(building, []), page.read_at), [*in_rows(others, 3), [again, *elsewhere]], edit)

    def campus_now(self):
        """(campus, building): where the owner is, or has lessons today."""
        spot, now = self.app.spot, self.app.now()
        here = campus_near(spot[0]) if spot and now < spot[1] else None
        today = self.on(now.date())
        for x in sorted(today, key=lambda x: x.end <= now):              # the ones that are over come last
            campus = campus_near(self.where(x))
            if campus and here in (None, campus):
                return campus, x.spot
        return here, ""

    def tap_rooms(self, campus, building, *_):
        return [self.free_rooms(campus, building[:10], edit=True)] if campus in CAMPUSES and self.app.rooms else self.app.old()

    def day(self, day):
        """The answer to /oggi and /domani."""
        now, w = self.app.now(), self.say.w
        if not any(x.end > now for x in self.on(day)):
            coming = self.coming()
            if not coming:
                return Reply(w.NOTHING_AHEAD)
            near = {0: w.THIS_DAY, 1: w.NEXT_DAY}.get((day - now.date()).days, self.say.date(day))
            return Reply(f"{w.NO_LESSONS.format(day=near)}\n{w.NEXT_LESSON.format(lesson=self.say.lesson(coming[0]))}", [self.week_button()])
        return self.day_card(self.plan(day))

    def day_card(self, p):
        w, day, quiet = self.say.w, p.date.isoformat(), self.quiet(p.date)
        ways = [(w.B_GO, f"way:go:{day}")] * bool(p.go) + [(w.B_BACK_HOME, f"way:back:{day}")] * bool(p.back)
        lost = p.lost or p.guess
        tell = [(w.B_TELL_SPOT, f"tell:{self.keep([lost])}:0")] if lost else [(w.B_SET_HOME, "home:set")] if p.why == "home" else []
        off = day in (self.store.get("off") or [])
        rows = [ways, tell, [(w.B_GOING, f"dayon:{day}") if off else (w.B_NOT_GOING, f"dayoff:{day}")]]
        strikes = self.app.strikes_on(p.go, p.back) if p.go or p.back else self.app.strikes_near([p.home, p.first, p.last], p.date) or []
        gap = self.app.gap(p.lessons[0].start, p.home) if p.go or p.back else ()      # without a trip it already says so
        text = self.say.day_plan(p, self.app.now(), 0 if quiet else self.app.remind, strikes, self.rain(p), self.check(p.date), gap)
        return Reply(text, [row for row in rows if row])

    def tap_way(self, side, value, *_):
        """The whole trip, looked up again: delays change, and after a restart the old one isn't in memory."""
        day, app = a_day(value), self.app
        if not day or side not in ("go", "back") or not self.on(day):
            return app.old()
        p = self.plan(day, go=side == "go", back=side == "back")
        trips = p.goes if side == "go" else p.backs
        if not trips:
            return [Reply(self.say.down(app.routes.name) if p.why == "down" else self.say.w.DAY_NO_TRIP)]
        when = p.lessons[0].start - timedelta(minutes=self.early) if side == "go" else None
        a, b = (p.home, p.first) if side == "go" else (p.last, p.home)
        app.question = app.ask("", a, b, when, side == "go", trips)
        return [app.card(app.question)]

    def tap_dayoff(self, value, *_):
        return self.going(value, False)

    def tap_dayon(self, value, *_):
        return self.going(value, True)

    def going(self, value, yes):
        day, w = a_day(value), self.say.w
        if not day:
            return self.app.old()
        off = {d for d in self.store.get("off") or [] if d >= self.app.now().date().isoformat()} - {day.isoformat()}
        self.store.set("off", sorted(off if yes else off | {day.isoformat()}))
        if yes:
            return [replace(self.day(day), edit=True, toast=w.DAY_ON)]
        return [Reply(w.DAY_OFF.format(day=self.say.date(day)), [[(w.B_GOING, f"dayon:{day.isoformat()}")]], edit=True)]

    # ---------- commands ----------
    def run(self, what, rest):
        today = self.app.now().date()
        if what in ("today", "tomorrow"):
            return [self.day(today + timedelta(days=what == "tomorrow"))]
        if what == "week":
            return [self.week()]
        if what == "rooms":
            return [self.free_rooms()] if self.app.rooms else self.app.old()
        return self.pause(rest) if what == "pause" else [self.card()]

    def week_button(self):
        return [(self.say.w.B_WEEK, "week:")]

    def tap_week(self, *_):
        return [self.week()]

    def week(self):
        say, coming = self.say, self.coming()
        if not coming:
            return Reply(say.w.NOTHING_AHEAD)
        end = self.app.now().date() + timedelta(days=NEXT_DAYS)
        days = defaultdict(list)
        for x in coming:
            if x.start.date() < end:
                days[x.start.date()].append(x)
        out = [say.w.WEEK]
        for day, items in days.items():
            out += ["", f"<b>{say.date(day, self.app.now())}</b>" + " 🚫" * self.quiet(day), *(say.lesson_row(x) for x in items)]
            strikes = self.app.strikes_near([self.where(x) for x in items], day)
            if strikes:
                out.append(say.w.WEEK_STRIKE.format(who=esc(", ".join(say.stopped(s) for s in strikes))))
        if not days:
            out += ["", say.w.NEXT_LESSON.format(lesson=say.lesson(coming[0]))]
        return Reply("\n".join(out))

    def card(self, edit=False, toast=""):
        """What is followed, and everything that can be changed."""
        say, w, now = self.say, self.say.w, self.app.now()
        lessons, exams = ([x for x in self.store.lessons(source) if x.end > now] for source in ("file", "hand"))
        out = [w.CARD, ""]
        if not lessons and not exams:
            return Reply(f"{out[0]}\n\n{w.NOTHING_AHEAD}", (), edit, toast=toast)
        if lessons:
            courses = say.count(w.COURSES, len({plain(x.title) for x in lessons}))
            out.append(w.CARD_LESSONS.format(courses=courses, lessons=say.count(w.LESSONS, len(lessons)), last=say.date(lessons[-1].start.date())))
        if exams:
            out += [w.CARD_EXAMS, *(f"• {say.lesson(x)}" for x in exams[:LISTED])]
        out.append(w.NEXT_LESSON.format(lesson=say.lesson(self.coming()[0])))
        lost = [x.spot for x in self.coming() if not self.where(x)]
        if lost:
            out.append(w.CARD_LOST.format(spots=esc(", ".join(dict.fromkeys(s[:40] for s in lost)))))
        out += ["", f"<i>{w.CARD_RULES.format(time=clock(EVENING), early=self.early)}</i>"]
        paused = self.paused()
        if paused:
            out += ["", paused]
        rows = [[*self.week_button(), (w.B_SPOTS, "spots:")], [(w.B_EARLY, "ask:early"), (w.B_RESUME, "resume:") if paused else (w.B_PAUSE, "ask:pause")],
                [(w.B_FORGET_LESSONS, "ask:forget")] if lessons else [], [(w.B_FORGET_EXAM, "ask:exam")] if exams else []]
        return Reply("\n".join(out), [row for row in rows if row], edit, toast=toast)

    def tap_card(self, *_):
        return [self.card(edit=True)]

    def tap_ask(self, what, *_):
        """The small questions behind the buttons of the card."""
        w, back = self.say.w, [[(self.say.w.B_BACK, "card:")]]
        if what == "early":
            return [Reply(w.ASK_EARLY, numbers("early", EARLIES) + back, edit=True)]
        if what == "pause":
            return [Reply(w.ASK_PAUSE, self.pauses() + back, edit=True)]
        if what == "forget":
            return [Reply(w.FORGET_LESSONS, [[(w.B_REALLY, "forgetall:")], *back], edit=True)]
        if what == "exam":
            exams = [x for x in self.store.lessons("hand") if x.end > self.app.now()][:MOST]
            number = self.keep(exams)
            return [Reply(w.WHICH_REMOVE, [[(f"❌ {x.title[:30]} · {self.say.date(x.start.date())}", f"drop:{number}:{i}")] for i, x in enumerate(exams)] + back, edit=True)]
        return self.app.old()

    def tap_early(self, number, *_):
        return self.app.set_number("early", number, EARLIES) or [self.card(edit=True, toast=self.say.w.DONE)]

    def tap_forgetall(self, *_):
        self.store.save_lessons("file", [])
        return [self.card(edit=True, toast=self.say.w.DONE)]

    # ---------- a pause ----------
    def pauses(self):
        w = self.say.w
        return [[(name, f"pausing:{i + 1}") for i, name in enumerate(w.B_WEEKS)], [(w.B_UNTIL_I_SAY, "pausing:0")]]

    def paused(self):
        until = self.store.get("paused") or ""
        if until <= self.app.now().date().isoformat():
            return ""
        return self.say.w.PAUSED_LONG if until == FOREVER else self.say.w.PAUSED.format(day=self.say.date(date.fromisoformat(until)))

    def pause(self, rest):
        w, now = self.say.w, self.app.now()
        if rest:
            try:
                ask = asking.read(rest, now, self.app.language)
            except asking.BadTime as e:
                return [Reply(self.say.bad_time(e))]
            if ask and ask.day and ask.day > now.date():
                return [self.pause_until(ask.day.isoformat())]
        paused = self.paused()
        return [Reply(paused, [[(w.B_RESUME, "resume:")]]) if paused else Reply(w.ASK_PAUSE, self.pauses())]

    def pause_until(self, day, edit=False):
        self.store.set("paused", day)
        return Reply(self.paused(), [[(self.say.w.B_RESUME, "resume:")]], edit)

    def tap_pausing(self, weeks, *_):
        if weeks not in (0, 1, 2):
            return self.app.old()
        return [self.pause_until((self.app.now().date() + timedelta(weeks=weeks)).isoformat() if weeks else FOREVER, edit=True)]

    def tap_resume(self, *_):
        self.store.set("paused", None)
        return [Reply(self.say.w.RESUMED, (), edit=True)]

    # ---------- a calendar arrives ----------
    def file(self, data):
        w = self.say.w
        if data is None:
            return [Reply(w.FILE_TOO_BIG)]
        if data[:2] == b"PK":
            return [Reply(w.FILE_ZIP)]
        try:
            found = self.read(data, self.app.now(), self.app.city.tz)
        except agenda.NotACalendar:
            return [Reply(w.FILE_BAD)]
        if not found:
            return [Reply(w.FILE_EMPTY)]
        with self.app.lock:
            groups = defaultdict(list)
            for x in found:
                groups[plain(x.title)].append(x)
            before = self.store.get("courses") or {}
            rooms = {name for name, items in groups.items() if any(x.room for x in items)}      # the others may be the dentist
            likely = {name for name in groups if before.get(name, name in rooms)}
            order = sorted(groups, key=lambda name: (name not in likely, -len(groups[name])))[:MOST]
            incoming = Incoming([(name, groups[name]) for name in order], likely & set(order), len(likely) + SHOWN)
            return [self.choose(self.app.keep(self.app.shelves, [incoming]), incoming)]

    def choose(self, number, incoming, edit=False):
        w = self.say.w
        rows = [[(f"{'✅' if name in incoming.chosen else '▫️'} {items[0].title[:40]} · {len(items)}", f"course:{number}:{i}")]
                for i, (name, items) in enumerate(incoming.courses[:incoming.shown])]
        hidden = len(incoming.courses) - len(rows)
        if hidden > 0:
            rows.append([(w.B_ALL.format(n=hidden), f"allcourses:{number}")])
        return Reply(w.FILE_FOUND, rows + [[(w.B_TAKE, f"take:{number}"), (w.B_CANCEL, f"notake:{number}")]], edit)

    def incoming(self, number):
        return self.app.offered(number, "0", 0, Incoming)

    def tap_course(self, number, value, index):
        incoming = self.incoming(number)
        if not incoming or index >= len(incoming.courses):
            return self.app.old()
        incoming.chosen ^= {incoming.courses[index][0]}
        return [self.choose(number, incoming, edit=True)]

    def tap_allcourses(self, number, *_):
        incoming = self.incoming(number)
        if not incoming:
            return self.app.old()
        incoming.shown = MOST
        return [self.choose(number, incoming, edit=True)]

    def tap_notake(self, *_):
        return [Reply(self.say.w.NOT_SAVED, (), edit=True)]

    def tap_take(self, number, *_):
        """Saves what has a tick. The rest of the calendar is forgotten here."""
        incoming, say, w, now = self.incoming(number), self.say, self.say.w, self.app.now()
        if not incoming:
            return self.app.old()
        self.app.shelves.pop(number)
        lessons = sorted((x for name, items in incoming.courses if name in incoming.chosen for x in items), key=lambda x: x.start)
        saved = self.store.lessons("file")
        begun = [x for x in saved if x.start <= now and x.start.date() == now.date()]      # the file isn't read back in time, but today isn't over
        self.store.save_lessons("file", list(dict.fromkeys(begun + lessons)))
        self.store.set("courses", (self.store.get("courses") or {}) | {name: name in incoming.chosen for name, _ in incoming.courses})
        text = w.FILE_NOTHING
        if lessons:
            text = w.FILE_TAKEN.format(courses=say.count(w.COURSES, len(incoming.chosen)), lessons=say.count(w.LESSONS, len(lessons)),
                                       first=say.date(lessons[0].start.date()), last=say.date(lessons[-1].start.date()))
        before = [x for x in saved if x.start > now]
        if before:
            text += "\n\n" + self.changes(before, [x for x in lessons if x.start > now])
        self.fresh = bool(lessons)
        return [Reply(text, (), edit=True), *self.next_spot()]

    def changes(self, before, after):
        say, w, old, new = self.say, self.say.w, set(before), set(after)
        rows = sorted([(x.start, "➖", x) for x in old - new] + [(x.start, "➕", x) for x in new - old], key=lambda row: row[:2])
        if not rows:
            return w.NOTHING_CHANGED
        out = [w.CHANGED, *(f"{sign} {say.lesson(x)}" for _, sign, x in rows[:LISTED])]
        return "\n".join(out + [w.AND_MORE.format(n=len(rows) - LISTED)] * (len(rows) > LISTED))

    # ---------- where the buildings are ----------
    def next_spot(self):
        """Asks for the first building that isn't on the map: one question at a time, and only once for each."""
        known = self.spots()
        lesson = next((x for x in self.coming() if plain(x.spot) not in known), None)
        if lesson:
            return [self.ask_spot(lesson.spot)]
        fresh, self.fresh = self.fresh, False
        return [Reply(self.say.w.READY.format(time=clock(EVENING)), [self.week_button()])] if fresh else []

    def ask_spot(self, spot, edit=False):
        app, w = self.app, self.say.w
        app.wanted = app.wanting("spot", spot)
        lesson = next((x for x in self.coming() if x.spot == spot), None)
        about = f"{esc(lesson.title)} · {w.ROOM.format(room=esc(lesson.room))}" if lesson and lesson.room else esc(lesson.title) if lesson else ""
        likes = {}      # one button for each place, not for each building
        for known in self.spots().values():
            if known["place"] and known["spot"] != spot:
                likes.setdefault((known["place"]["lat"], known["place"]["lon"]), (known["spot"], (spot, Place(**known["place"]))))
        likes = list(likes.values())[-6:]
        number = self.keep([pair for _, pair in likes])
        rows = in_rows([(w.B_LIKE_SPOT.format(spot=name[:20]), f"putspot:{number}:{i}") for i, (name, _) in enumerate(likes)], 2)
        if "," in spot or re.search(r"\w{3,}\s.*\d", spot):      # it's an address: it leaves the house only if the owner says so
            rows.insert(0, [(w.B_SEARCH_SPOT, f"seekspot:{self.keep([spot])}:0")])
        rows.append([(w.B_SKIP, f"skipspot:{self.keep([spot])}:0")])
        name = w.BUILDING.format(spot=esc(spot)) if lesson and lesson.room not in ("", spot) else f"<b>{esc(spot)}</b>"      # "3" alone says little
        return Reply(w.WHERE_IS.format(spot=name, lesson=about), rows, edit)

    def keep(self, items):
        return self.app.keep(self.app.shelves, items)

    def find_spot(self, text):
        """What was written after "where is it?". None if it was a new question instead."""
        app, spot = self.app, self.app.wanted.word
        try:
            ask = asking.read(text, app.now(), app.language)
        except asking.BadTime:
            ask = None
        if ask and ask.dest and (ask.when or ask.origin):
            app.wanted = None
            return None
        place = app.home if ask and ask.dest == asking.HOME else app.known(text)
        return self.put_spot(spot, place) if place else self.search_spot(spot, [text])

    def tap_seekspot(self, *data):
        spot = self.app.offered(*data, str)
        if not spot:
            return self.app.old()
        parts = [p.strip() for p in spot.split(",")]
        return self.search_spot(spot, [spot, ", ".join(parts[1:3]), " ".join(parts[:2]), parts[0]])      # "Edificio Nord, Via Inventata, 13, Milano"

    def search_spot(self, spot, words):
        app, w, found = self.app, self.say.w, []
        try:
            for word in dict.fromkeys(filter(None, words)):
                found = app.find(word)
                if found:
                    break
        except Unavailable as e:
            return [Reply(self.say.down(e))]
        app.wanted = app.wanting("spot", spot)
        if not found:
            return [Reply(self.say.not_found(words[0], app.city), [[(w.B_SKIP, f"skipspot:{self.keep([spot])}:0")]])]
        if app.routes.is_clear(word, found):
            return self.put_spot(spot, found[0])
        number = self.keep([(spot, p) for p in found])
        return [Reply(self.say.which(word), [[(self.say.place_label(p), f"putspot:{number}:{i}")] for i, p in enumerate(found)])]

    def tap_putspot(self, *data):
        pair = self.app.offered(*data, tuple)
        return self.put_spot(*pair, edit=True) if pair else self.app.old()

    def tap_skipspot(self, *data):
        spot = self.app.offered(*data, str)
        if not spot:
            return self.app.old()
        self.app.wanted = None
        self.remember(spot, None)
        return [Reply(self.say.w.SPOT_SKIPPED, (), edit=True), *self.next_spot()]

    def put_spot(self, spot, place, edit=False):
        self.app.wanted = None
        self.remember(spot, place)
        text = self.say.w.SPOT_SET.format(spot=esc(spot), place=self.say.name(place.name))
        return [Reply(text, (), edit), *self.next_spot()]

    def remember(self, spot, place):
        self.store.set("spots", self.spots() | {plain(spot): {"spot": spot, "place": place and dataclasses.asdict(place)}})

    def tap_spots(self, *_):
        """Only the buildings of the lessons to come: the others don't matter any more."""
        w = self.say.w
        spots = list({plain(x.spot): x.spot for x in self.coming()}.values())[:MOST]
        number, known = self.keep(spots), self.spots()
        rows = in_rows([(("📍 " if (known.get(plain(s)) or {}).get("place") else "❓ ") + s[:30], f"tell:{number}:{i}") for i, s in enumerate(spots)], 2)
        return [Reply(w.SPOTS if spots else w.NO_SPOTS, rows + [[(w.B_BACK, "card:")]], edit=True)]

    def tap_tell(self, *data):
        spot = self.app.offered(*data, str)
        return [self.ask_spot(spot)] if spot else self.app.old()

    # ---------- an exam written by hand ----------
    def exam(self, text):
        """"esame di Fisica 14 gennaio 9:00 Bovisa". None if it's something else."""
        found = EXAMS.match(text)
        if not found:
            return None
        app, w = self.app, self.say.w
        app.naming = app.wanted = None
        title, rest = found["kind"].capitalize(), text[found.end():]
        room = IN_ROOM.search(rest)
        if room:
            rest = rest[:room.start()]
        about, rest = split(rest)
        title = " ".join(f"{title} {about}".split())[:80]
        try:
            ask = asking.read(rest, app.now(), app.language)
        except asking.BadTime as e:
            return [Reply(self.say.bad_time(e))]
        return app.solve(app.new_draft(replace(ask or Ask(), arrive=True), exam=title, room=" ".join(room["room"].split())[:40] if room else ""))

    def solve(self, d, edit):
        """Asks for what is still missing, one thing at a time: the same draft of a trip, with a day instead of "now"."""
        app, w, now = self.app, self.say.w, self.app.now()
        if d.ask.when and d.ask.when < now:
            d.ask = replace(d.ask, when=None, day=None, part="")
            return [Reply(f"{w.PAST}\n\n{w.EXAM_WHEN}", (), edit)]
        if not d.ask.day or not d.ask.when:      # "at 9" alone isn't enough: an exam is hardly ever today
            d.ask = replace(d.ask, when=None)      # said at 19:30, "at 9" was understood as this evening
            return [Reply(w.EXAM_HOUR.format(day=self.say.date(d.ask.day)) if d.ask.day else w.EXAM_WHEN, (), edit)]
        spot = agenda.building(d.room)
        if d.ask.dest and not d.b:
            question = app.place(d, "b", d.ask.dest, edit)
            if question:
                return question
        if not d.b and not spot:
            d.wants = "to"
            return [Reply(w.EXAM_WHERE, app.suggest(), edit)]
        app.draft = None
        if d.b:
            spot = spot or (self.say.w.AT_HOME if is_home(d.b) else nice(d.ask.dest or (d.b.name if d.b.name != HERE else self.say.label(HERE))))
            self.remember(spot, d.b)
        return self.save_exam(Lesson(d.exam, d.ask.when, d.ask.when, d.room, spot), edit)

    def save_exam(self, exam, edit):
        w, now = self.say.w, self.app.now()
        self.store.save_lessons("hand", [x for x in self.store.lessons("hand") if x.end > now and x != exam] + [exam])
        near = exam.start.date() == now.date() or exam.start.date() == now.date() + timedelta(days=1) and now.time() >= EVENING
        silent = self.quiet(exam.start.date()) and self.paused()      # better to know it now than after the exam
        text = w.EXAM_SAVED.format(lesson=self.say.lesson(exam)) + (f"\n\n{silent}" if silent else "" if near else f"\n{w.EXAM_PLAN}")
        return [Reply(text, [[(w.B_DROP, f"drop:{self.keep([exam])}:0")]], edit), *self.next_spot()]

    def tap_drop(self, *data):
        exam = self.app.offered(*data, Lesson)
        if not exam:
            return self.app.old()
        self.store.save_lessons("hand", [x for x in self.store.lessons("hand") if x != exam])
        return [Reply(self.say.w.EXAM_DROPPED.format(lesson=self.say.lesson(exam)), (), edit=True)]


def split(text):
    """("di Fisica", "14 gennaio 9:00 Bovisa"): the subject ends where the day, the hour or the place begins."""
    if not ABOUT.match(text):
        return "", text
    starts = [m.start() for g in GRAMMARS.values() for p in (g.date, g.day, g.named_time, *g.clock_times, BARE_HOUR) if (m := p.search(text))]
    about, rest = (text[:min(starts)], text[min(starts):]) if starts else (text, "")
    place = AT.search(about)
    if place:
        about, rest = about[:place.start()], f"{rest} {about[place.end():]}"
    return about.strip(" ,"), rest


def a_day(value):
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        return None
