"""Puts trips, departures and delays into words, in the owner's language. The sentences are in lang/.

Texts are HTML for Telegram: everything that comes from outside goes through `esc`."""
import html
import re
from datetime import timedelta

from . import early
from .asking import BadDay
from .lang import LANGS
from .live import arrival, problem

HOME, HERE = "@home", "@here"      # names of places that every language says in its own way
ON_TIME = 2                        # a delay up to this many minutes is called "on time"
SOON = 100                         # minutes: closer than this it also says "in 25 min", and longer trips are in hours
ROAD = ("TRAM", "BUS", "COACH")
WALKED_A_MINUTE = 75 / 1.3         # metres in a straight line: streets are about a third longer
FAR = 30                           # minutes: longer than this, between two lessons nobody walks
LISTED = 8                         # strikes in one message
ROOMS_LISTED = 12                  # free rooms in one message
ROOMS_IN_LINE = 5                  # and in the plan of a day
ICONS = {"SUBWAY": "🚇", "TRAM": "🚋", "BUS": "🚌", "COACH": "🚌", "FERRY": "⛴️", "FUNICULAR": "🚞", "AERIAL_LIFT": "🚡",
         "AIRPLANE": "✈️"}         # anything else is a train
ROME_METRO = re.compile(r"ME([ABC]1?)")                 # what Rome calls MEB1 is line B1
SHORT = re.compile(r"\b([PCV])\.(Za|Zza|Le|So)\b")      # P.Za, V.Le, C.So: the second half stays small


def esc(text):
    return html.escape(text, quote=False)


def nice(name):
    """ATM writes names all in capitals or all in small letters."""
    if name != name.upper() and name != name.lower():
        return name
    name = re.sub(r"[^\W\d_]+", lambda m: m[0].upper() if m[0].upper() in ("FN", "FS") else m[0].capitalize(), name)
    return SHORT.sub(lambda m: f"{m[1]}.{m[2].lower()}", name)


def icon(mode):
    return ICONS.get(mode, "🚆")


def clock(t):
    return t.strftime("%H:%M")


def minutes(delta):
    return round(delta.total_seconds() / 60)


def mark(d):
    """What is known about a departure. Nothing after the hour: nothing is known."""
    if d.cancelled:
        return " ❌"
    if d.maybe_cancelled:
        return " ⚠️"
    if d.delay is None:
        return ""
    if d.low is not None:
        return f" (+{max(d.low, 0)}–{d.delay})"
    return f" (+{d.delay})" if d.delay > ON_TIME else " ✓"


def known(leg):
    """Somebody has seen it, or knows it won't come."""
    return leg.delay is not None or leg.cancelled or leg.maybe_cancelled or bool(leg.seen)


def strike_kind(s):
    return s.kinds[0] if len(s.kinds) == 1 else "both"


def watchable(t):
    """Is there any chance of hearing about a delay?"""
    return any(leg.train or leg.readings for leg in t.rides)


def cut(text, limit):
    """Whole lines only: half a tag would make Telegram refuse everything."""
    if len(text) <= limit:
        return text
    lines, size = [], 2
    for line in text.split("\n"):
        size += len(line) + 1
        if size > limit:
            break
        lines.append(line)
    return "\n".join([*lines, "…"])


class Say:
    def __init__(self, language):
        self.w = LANGS[language]

    # ---------- small pieces ----------
    def name(self, name):
        """A place for a message. For a button, where HTML doesn't count, see `label`."""
        return esc(self.label(name))

    def label(self, name):
        return {HOME: self.w.AT_HOME, HERE: self.w.HERE}.get(name) or nice(name)

    def place_label(self, place):
        return (f"{self.label(place.name)} · {place.area}" if place.area else self.label(place.name))[:60]

    def line(self, mode, name):
        if not name:
            return self.w.MODES[mode].format(line="").strip() if mode in self.w.MODES else self.w.TRAIN
        if mode == "SUBWAY":
            name = ROME_METRO.sub(r"\1", name)
            if name.isdecimal() or re.fullmatch(r"[ML]\d+", name):     # M1, L1: everybody calls it that
                return name if name[0] in "ML" else f"M{name}"
        return self.w.MODES.get(mode, "{line}").format(line=name)

    def long(self, n):
        return self.w.HOURS.format(h=n // 60, n=n % 60) if n >= SOON else self.w.LONG.format(n=n)

    def day(self, t, now):
        """Nothing for today."""
        gap = (t.date() - now.astimezone(t.tzinfo).date()).days
        if t.hour < 4 and gap == 1:      # 1 a.m. belongs to the evening before
            return self.w.LATE_TONIGHT
        if gap in (0, 1):
            return (self.w.TODAY, self.w.TOMORROW)[gap]
        return self.w.ON_DAY.format(weekday=self.w.DAYS[t.weekday()], date=f"{t.day}/{t.month}")

    def late(self, leg):
        """What is known about this ride right now, and how sure it is."""
        w = self.w
        if leg.cancelled:
            return f"<b>{w.CANCELLED}</b>"
        if leg.maybe_cancelled:
            return f"<b>{w.MAYBE_CANCELLED}</b>"
        if leg.delay is None:
            return w.UNKNOWN
        if leg.low is not None:
            return f"<b>{w.BETWEEN.format(low=max(leg.low, 0), high=leg.delay)}</b>"
        text = w.ON_TIME if leg.delay <= ON_TIME else f"<b>{w.LATE.format(n=leg.delay)}</b>"
        sources = sum(r.delay is not None for r in leg.readings)
        return w.SOURCES.format(late=text, n=sources) if sources > 1 else text

    def spread(self, low_high):
        low, high = low_high
        if high <= ON_TIME:
            return self.w.ON_TIME
        return self.w.LATE.format(n=high if low == high else f"{low}–{high}")

    def down(self, service):
        return self.w.DOWN.format(service=esc(str(service)))

    def bad_time(self, error):
        return self.w.BAD_DAY if isinstance(error, BadDay) else self.w.BAD_TIME

    def not_found(self, word, city):
        return self.w.NOT_FOUND.format(word=esc(word[:80]), city=esc(city.name))

    def which(self, word):
        return self.w.WHICH.format(word=esc(word[:80]))

    def no_trip(self, a, b, when, now, known="", more=()):
        """known: what is there instead, from `App.look`. more: lines that already say why."""
        text = self.w.NO_TRIP.format(a=self.name(a.name), b=self.name(b.name))
        if not more and (known or when and when - now > timedelta(days=2)):
            text += " " + (known or self.w.NOT_OUT_YET)
        return "\n".join([text, *self.early(when or now, a, b), *more])

    def no_last(self, a, b, when):
        return "\n".join([self.w.NO_LAST, *self.early(when, a, b)])

    def first_ride(self, t, now):
        return self.w.FIRST_RIDE.format(day=self.day(t, now), time=clock(t))

    def no_timetable(self, when, now):
        return self.w.NO_TIMETABLE.format(day=self.day(when, now))

    def early(self, when, *places):
        """A line on the days ATM stops early, if one of these places is around Milan."""
        day = early.day(when)
        return [self.w.EARLY[day]] if day and any(early.near(p.lat, p.lon) for p in places) else []

    def what_time(self, place, day, now):
        return self.w.WHAT_TIME.format(place=self.name(place.name), day=self.day(day, now) if day else "")

    def from_last(self, place, there, now):
        text = self.w.FROM_LAST if there > now else self.w.FROM_THERE
        return text.format(place=self.name(place.name), time=clock(there))

    # ---------- a trip ----------
    def trip(self, t, a, b, now, wanted=None, live=False, usual=None, title="", followed=0, checked=None, strikes=(), rain=None, more=()):
        """wanted: the time to be there by. live: delays were asked for. usual: {train number: (low, high)}.
        followed: minutes before leaving at which the owner gets a message. checked: when the delays were read again. rain: see `rain`."""
        w, there = self.w, arrival(t)
        left = minutes(t.leave - now)
        head = w.LEAVE_NOW if left < 2 else w.LEAVE.format(day=self.day(t.leave, now), time=clock(t.leave))
        out = [title, ""] if title else []
        out.append(f"<b>{head}</b>" + (f" ({w.IN_MINUTES.format(n=left)})" if 2 <= left < SOON else ""))
        out.append(w.ARRIVE.format(day=self.day(there, now) if there.date() != t.leave.date() else "", time=clock(there)))
        out.append("")
        about = [f"{self.name(a.name)} → {self.name(b.name)}", self.long(minutes(there - t.leave))]
        if t.rides:
            changes = len(t.rides) - 1
            about.append(w.CHANGES[min(changes, 2)].format(n=changes))
        out += [f"<i>{' · '.join(about)}</i>", ""]
        out += self.legs(t, live, usual or {})
        notes = [self.strike(s) for s in strikes] + self.early(t.leave, a, b) + list(more) + self.rain(rain)
        if problem(t):
            notes.append({"missed": w.MISSED, "cancelled": w.RIDE_CANCELLED, "doubt": w.DOUBT}[problem(t)])
        elif any(leg.low is not None for leg in t.rides):
            notes.append(w.DOUBT)
        notes += [w.UNLISTED.format(line=esc(self.line(leg.mode, leg.line))) for leg in t.rides if leg.unlisted and not known(leg)]
        notes += [f"ℹ️ {esc(text)}" for text in dict.fromkeys(text for leg in t.rides for text in leg.alerts)][:3]
        if wanted and there > wanted:
            notes.append(w.LATE_THERE.format(n=minutes(there - wanted), time=clock(wanted)))
        if followed:
            notes.append(self.following(t, now, followed))
        small = [self.how_live(t, live)] if t.rides else []
        if t.leave.utcoffset() != t.arrive.utcoffset():
            small.append(w.LOCAL_TIMES)
        if checked and live and watchable(t):
            small.append(w.CHECKED.format(time=clock(checked)))
        small = [s for s in small if s]
        if small:
            notes.append(f"<i>{' '.join(small)}</i>")
        return "\n".join(out + ([""] + notes if notes else []))

    def how_live(self, t, live):
        """A timetable must never look like live data."""
        if not live:
            return self.w.TOO_EARLY
        if all(known(leg) for leg in t.rides):
            return ""
        return self.w.SOME_LIVE if any(known(leg) or leg.train for leg in t.rides) else self.w.NO_LIVE

    def legs(self, t, live, usual):
        """Like a timetable: line and direction, then where you get on and off."""
        w, out, walk = self.w, [], timedelta()
        for leg in t.legs:
            if leg.mode == "WALK":       # two in a row are one walk
                walk += leg.end - leg.start
                continue
            out += self.walk(walk)
            walk = timedelta()
            facts = [f"<b>{esc(self.line(leg.mode, leg.line))}</b>"]
            if leg.headsign:
                facts[0] += " " + w.TOWARDS.format(place=esc(nice(leg.headsign)))
            if leg.cancelled or live and (leg.train or leg.delay is not None or leg.maybe_cancelled):
                facts.append(self.late(leg))
            if leg.train and usual.get(leg.train):
                facts.append(w.USUAL.format(delay=self.spread(usual[leg.train])))
            out.append(f"{icon(leg.mode)} {' · '.join(facts)}")
            if live and leg.seen:
                out.append(f"      <i>{w.SEEN.format(times=', '.join(leg.seen))}</i>")
            platform = f" · {w.PLATFORM.format(track=esc(leg.track[:12]))}" if leg.track and leg.mode not in ICONS else ""
            out.append(f"      {clock(leg.start)}  {esc(nice(leg.origin))}{platform}")
            out.append(f"      {clock(leg.end)}  {esc(nice(leg.dest))}")
        return out + self.walk(walk)

    def walk(self, time):
        return [f"🚶 {self.w.WALK.format(n=minutes(time))}"] if minutes(time) else []

    def following(self, t, now, ahead):
        at = t.leave - timedelta(minutes=ahead)
        first = self.w.WILL_WRITE.format(time=clock(at), n=ahead) if at > now else self.w.WILL_WATCH
        return first + (self.w.AND_CHANGES if watchable(t) else self.w.NO_CHANGES)

    def short_trip(self, t):
        """For a button: no HTML."""
        rides = " → ".join(self.line(leg.mode, leg.line) for leg in t.rides) or self.w.ONLY_WALK
        return f"{clock(t.leave)} → {clock(arrival(t))} · {rides}" + (" ⚠️" if problem(t) else "")

    def others(self, a, b):
        return self.w.OTHERS.format(a=self.name(a.name), b=self.name(b.name))

    # ---------- a followed trip ----------
    def reminder(self, t, now, strikes=(), rain=None, rooms=None):
        """The whole way again: at that moment the first answer is far up in the chat."""
        head = self.w.REMINDER.format(n=max(minutes(t.leave - now), 1), time=clock(t.leave))
        first = self.wrong_rooms(rooms)            # maybe there's no need to go: it has to be in the notification
        out = [*first, ""] if first else []
        out += [head, self.w.NEW_ARRIVAL.format(time=clock(arrival(t))), "", *self.legs(t, True, {})]
        notes = [self.strike(s) for s in strikes] + self.rain(rain)
        return "\n".join(out + ([""] + notes if notes else []))

    def change(self, t, changed):
        out = [self.w.RIDE_OF.format(line=f"<b>{esc(self.line(leg.mode, leg.line))}</b>", time=clock(leg.start), late=self.late(leg))
               for leg in changed]
        if problem(t) == "missed":
            out.append(self.w.LOST_CHANGE)
        elif problem(t) != "cancelled":
            out.append(self.w.NEW_ARRIVAL.format(time=clock(arrival(t))))
        return "\n".join(out)

    # ---------- strikes ----------
    def stopped(self, s):
        """Who stops, or what if it's everybody. Plain text."""
        return s.who or self.w.STRIKE_WHAT[strike_kind(s)]

    def strike_hours(self, s):
        """In the owner's words when they are simple, otherwise the ones of the announcement."""
        w = self.w
        if s.text:
            return esc(s.text)
        if not s.spans:
            if s.total >= 24 and s.first == s.last:
                return w.STRIKE_ALL_DAY
            return w.STRIKE_HOURS.format(n=s.total) if s.total else w.STRIKE_NO_HOURS
        out = []
        for start, end in s.spans:
            if not end:
                out.append(w.STRIKE_TO_CLOSE.format(start=clock(start)))
            elif start.date() == end.date():
                out.append(w.STRIKE_FROM.format(start=clock(start), end=clock(end)))
            else:
                out.append(w.STRIKE_FROM_DAY.format(start=clock(start), day=self.date(start.date()), end=clock(end), last=self.date(end.date())))
        return w.STRIKE_AND.join(out)

    def strike(self, s):
        """All on one line, to go with a trip."""
        w = self.w
        out = w.STRIKE.format(what=w.STRIKE_OF[strike_kind(s)], who=f" ({esc(s.who)})" if s.who else "", hours=self.strike_hours(s))
        return " ".join([out] + ([w.STRIKE_BUT.format(who=esc(s.but))] if s.but else []) + ([w.STRIKE_SAFE[s.safe]] if s.safe else []))

    def strikes(self, found, city, now, read_at):
        w = self.w
        if not found:
            out = [w.NO_STRIKES.format(city=esc(city.name))]
        else:
            out = [w.STRIKES.format(city=esc(city.name))]
            for s in found[:LISTED]:
                last = f" – {self.date(s.last)}" if s.last > s.first else ""
                what = w.STRIKE_WHAT[strike_kind(s)] + (f", {s.who}" if s.who else "")
                out += ["", f"<b>{self.date(s.first, now)}{last}</b> · {esc(what)}", self.strike_hours(s)]
                out += [w.STRIKE_BUT.format(who=esc(s.but))] if s.but else []
            if len(found) > LISTED:
                out += ["", w.AND_MORE.format(n=len(found) - LISTED)]
            safe = [w.STRIKE_SAFE[x] for x in dict.fromkeys(s.safe for s in found[:LISTED]) if x]
            out += ["", *safe] if safe else []
        return "\n".join([*out, "", f"<i>{w.STRIKES_SOURCE.format(time=clock(read_at.astimezone(now.tzinfo)))}</i>"])

    # ---------- rain and snow ----------
    def rain(self, ways):
        """ways: {"": a Wet of weather.py, or None} for a trip, {"go": ..., "back": ...} for a day.
        One line for rain and one for snow, to go with a trip. Nothing if it stays dry."""
        out = []
        for text, snow in ((self.w.RAIN, False), (self.w.SNOW, True)):
            found = {way: wet.chance for way, wet in (ways or {}).items() if wet and wet.snow == snow}
            if found:
                way = "both" if len(found) > 1 else next(iter(found))
                out.append(text.format(way=self.w.RAIN_WAY.get(way, ""), n=max(found.values())))
        return out

    # ---------- lessons and exams ----------
    def date(self, day, now=None):
        """"mar 13/10", and "Domani, mar 13/10" when it's near."""
        text = f"{self.w.DAYS[day.weekday()]} {day.day}/{day.month}"
        near = {0: self.w.THIS_DAY, 1: self.w.NEXT_DAY}.get((day - now.date()).days) if now else None
        return f"{near.capitalize()}, {text}" if near else text

    def room(self, lesson):
        """The place for an exam written by hand, the address of a lesson without a room."""
        return esc(lesson.room or lesson.spot.split(",")[0][:40])

    def lesson(self, x):
        return f"<b>{esc(x.title)}</b>, {self.date(x.start.date())} {clock(x.start)} · {self.room(x)}"

    def lesson_row(self, x):
        end = f"–{clock(x.end)}" if x.end > x.start else ""
        return f"<b>{clock(x.start)}</b>{end}  {esc(x.title)} · {self.room(x)}"

    def count(self, words, n):
        return words[n != 1].format(n=n)

    def way(self, t):
        """A trip on one line."""
        return " → ".join(f"{icon(leg.mode)} {esc(self.line(leg.mode, leg.line))} {clock(leg.start)}{mark(leg)}" for leg in t.rides) or f"🚶 {self.w.ONLY_WALK}"

    def go(self, t):
        return f"{self.w.DAY_GO.format(leave=clock(t.leave), there=clock(arrival(t)))}\n{self.way(t)}"

    def day_plan(self, p, now, remind, strikes=(), rain=None, rooms=None, more=()):
        """p: a Day of lessons.py. remind: 0 if nothing will be written that day. rooms: a Checked of lessons.py."""
        w = self.w
        out = [w.DAY.format(day=self.date(p.date, now)), "", *(self.lesson_row(x) for x in p.lessons)]
        for before, after, metres in p.moves:
            hours = {"end": clock(before.end), "start": clock(after.start)}
            walk, gap = round(metres / WALKED_A_MINUTE), max(minutes(after.start - before.end), 0)
            if walk > FAR:
                out.append(w.CHANGE_AREA.format(km=round(metres / 1000), **hours))
            elif not gap:
                out.append(w.CHANGE_NOW.format(n=walk, start=hours["start"]))
            elif walk > gap:
                out.append(w.CHANGE_BUILDING.format(n=walk, gap=gap, **hours))
        out += self.wrong_rooms(rooms) + self.breaks(rooms)
        out.append("")
        if p.guess:
            out.append(w.DAY_GUESS.format(spot=esc(p.guess), other=esc(p.instead)))
        if p.go:
            out.append(self.go(p.go))
            if arrival(p.go) > p.lessons[0].start:
                out.append(w.DAY_LATE.format(n=minutes(arrival(p.go) - p.lessons[0].start)))
        if p.why:
            out.append({"spot": w.DAY_NO_SPOT.format(spot=esc(p.lost)), "home": w.DAY_NO_HOME, "down": w.DAY_DOWN, "trip": w.DAY_NO_TRIP}[p.why])
        if p.back:
            out += [""] * bool(p.go) + [w.DAY_BACK.format(leave=clock(p.back.leave), there=clock(arrival(p.back))), self.way(p.back)]
        notes = [self.strike(s) for s in strikes] + list(more) + self.rain(rain)
        out += ["", *notes] if notes else []
        small = [w.DAY_REMIND.format(n=remind)] * bool(p.go and remind) + [w.ROOMS_CHECKED] * bool(rooms and rooms.sure)
        out += ["", *(f"<i>{x}</i>" for x in small)] if small else []
        return "\n".join(out)

    # ---------- the rooms of the university ----------
    def wrong_rooms(self, c):
        """c: a Checked of lessons.py, or None."""
        w = self.w
        if not c:
            return []
        if c.empty:
            return [w.ROOMS_EMPTY_DAY]
        return [(w.ROOM_MOVED if held else w.ROOM_FREE).format(title=esc(x.title), time=clock(x.start), room=self.room(x), other=esc(held or ""))
                for x, held in c.wrong]

    def breaks(self, c):
        return [self.w.ROOMS_BREAK.format(start=clock(start), end=clock(end), building=esc(building), rooms=esc(", ".join(names[:ROOMS_IN_LINE])))
                for start, end, building, names in (c.breaks if c else [])]

    def free_rooms(self, campus, building, rooms, read_at):
        """rooms: [(name, until when)], None for the rest of the day."""
        w = self.w
        rows = [f"<b>{esc(name)}</b>  {w.ROOM_UNTIL.format(time=clock(until)) if until else w.ROOM_ALL_DAY}" for name, until in rooms[:ROOMS_LISTED]]
        out = [w.ROOMS.format(campus=campus, building=esc(building)), "", *(rows or [w.ROOMS_NONE])]
        return "\n".join([*out, "", f"<i>{w.ROOMS_SOURCE.format(time=clock(read_at))}</i>"])

    # ---------- lists ----------
    def departures(self, place, groups, now, partial, more=False, notes=()):
        """groups: [(mode, line, headsign, [Departure])]. partial: some train delays couldn't be read.
        more: there are other lines, that leave later."""
        w = self.w
        note = [*self.early(now, place), *notes]
        if not groups:
            return "\n\n".join([w.NO_DEPARTURES, *note])
        title = {HOME: w.NEAR_HOME, HERE: w.NEAR_YOU}.get(place.name, w.NEAR)
        out = [title.format(place=self.name(place.name), time=clock(now)), ""]
        for mode, name, headsign, items in groups:
            times = [clock(d.when) + mark(d) for d in items]
            out.append(f"{icon(mode)} <b>{esc(self.line(mode, name))}</b> {esc(nice(headsign))}")
            out.append(f"      <b>{times[0]}</b>" + "".join(f" · {t}" for t in times[1:]))
        small = [w.MARKS if any(d.train or mark(d) for *_, items in groups for d in items) else w.NO_LIVE]
        if partial:
            small.append(w.NO_DELAYS_NOW)
        if more:
            small.append(w.ONLY_FIRST.format(n=len(groups)))
        return "\n".join([*out, "", *note, f"<i>{' '.join(small)}</i>"])

    def now_in(self, city, departures, covered=lambda d: False):
        """Which vehicles have live data there, seen just now and not promised. covered: another source knows that stop."""
        w = self.w
        kinds = {}
        for d in departures:
            kind = w.KINDS.get(d.mode, w.KINDS["TRAIN"])
            kinds[kind] = kinds.get(kind) or bool(d.train) or d.delay is not None or covered(d)
        out = [w.NOW_IN.format(city=esc(city.name)), ""]
        for text, wanted in ((w.LIVE_HERE, True), (w.PLANNED_HERE, False)):
            modes = [kind for kind, live in kinds.items() if live == wanted]
            if modes:
                out.append(text.format(modes=", ".join(modes)))
        return "\n".join(out if kinds else [*out, w.NOTHING_HERE])

    def delays(self, rows, days):
        w = self.w
        if not rows:
            return w.NO_HISTORY
        out = [w.DELAYS.format(days=days)]
        for name, dest, seen, behind, cancelled in rows:
            percent = round(100 * behind / seen)
            light = "🟢" if percent < 15 else "🟡" if percent < 35 else "🔴"
            text = w.DELAYS_ROW.format(percent=percent, seen=seen)
            if cancelled:
                text += " · " + w.DELAYS_CANCELLED[cancelled > 1].format(n=cancelled)
            out += ["", f"{light} <b>{esc(name) or w.TRAIN}</b> {esc(nice(dest))}", f"      {text}"]
        return "\n".join(out)
