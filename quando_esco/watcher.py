"""What happens without being asked, once a minute: saving train delays, the lessons and the followed trip."""
from datetime import datetime, timedelta

from .app import pack, ride, unpack
from .daily import Daily
from .live import arrival, problem
from .model import Place, Reply, Unavailable
from .routes import TRENORD
from .texts import known
from .weather import Weather

RECORD_EVERY = timedelta(minutes=5)
CHECK_EVERY = timedelta(minutes=3)
CHECK_FROM = timedelta(minutes=45)     # before leaving
WORTH = 3                              # minutes a delay has to move to be worth a message
NEVER_LEFT = timedelta(minutes=20)     # after this a train nobody has seen may be cancelled
SILENT = timedelta(days=2)             # a source without an answer for this long: not a bad day, something has changed
AWAKE = range(9, 21)                   # hours for a message that can wait
FORECAST_EVERY = timedelta(hours=3)    # when nobody asks


class Watcher:
    """say(reply): sends a message to the owner. panel: keeps the file with the next trip, for a display."""

    def __init__(self, store, routes, trains, app, say, now, log=print, panel=None):
        self.store, self.routes, self.trains, self.app, self.panel = store, routes, trains, app, panel
        self.say, self.now, self.log = say, now, log
        self.daily = Daily(app, say, now)
        self.recorded = self.checked = self.forecast = None
        self.lines, self.lines_day = {}, None     # train number: "S9". The station board only says "REG"
        self.looked = set()                       # (day, number) already checked for a cancellation

    def tick(self):
        for job in (self.record, self.days, self.follow, self.silence, self.show, self.weather, self.strikes):
            try:
                job()
            except Unavailable as e:
                self.log(f"{job.__name__}: {e} doesn't answer")
            except Exception as e:  # noqa: BLE001 - one bad minute must not stop the next one
                self.log(f"{job.__name__} failed:", type(e).__name__, e)

    def days(self):
        """Lessons and exams. Before `follow`, which writes the reminder of the trip chosen here."""
        self.daily.tick()

    def show(self):
        if self.panel:
            self.panel.tick()

    def weather(self):
        """Read also when nobody asks: a forecast that has stopped answering looks like a dry week."""
        now, source, city = self.now(), self.app.weather, self.app.city
        if source and not (self.forecast and now - self.forecast < FORECAST_EVERY):
            self.forecast = now
            self.hear(source, lambda: source.read(city.lat, city.lon))

    def strikes(self):
        """The last job: if the Ministry is slow, nothing else waits."""
        source = self.app.strikes
        if source and source.due():
            self.hear(source, source.read)

    # ---------- delays of every train at the home station ----------
    def record(self):
        now = self.now()
        if 90 <= now.hour * 60 + now.minute < 270:      # 01:30-04:30: no trains
            return
        if self.recorded and now - self.recorded < RECORD_EVERY:
            return
        self.recorded = now
        for station in self.app.stations:
            for b in self.hear(self.trains, lambda: self.trains.board(station)):
                line = self.line_of(b.number, now)
                self.store.save_run(b.planned.date(), b.number, station, line, b.line_dest, b.planned, b.delay)
                if b.delay is None and now - b.planned > NEVER_LEFT:
                    self.look(b, station, line)

    def look(self, b, station, line):
        key = (b.planned.date(), b.number)
        if key in self.looked:
            return
        self.looked = {k for k in self.looked if k[0] >= key[0] - timedelta(days=1)} | {key}
        train = self.trains.train(b.number, station, b.planned)
        stop = train and train.stops.get(station)
        if train and (train.cancelled or stop and stop.cancelled):
            self.store.save_run(b.planned.date(), b.number, station, line, b.line_dest, b.planned, None, True)

    def line_of(self, number, now):
        """The day's timetable is read once: it knows which number is an S9."""
        if self.lines_day != now.date():
            self.lines_day = now.date()      # set first: if it fails, the next try is tomorrow
            try:
                for station in self.app.stations:
                    found = self.hear(self.routes, lambda: self.routes.departures(TRENORD + station, 0, 400))      # more than a day
                    self.lines |= {d.train: d.line for d in found if d.train}
            except Unavailable as e:
                self.log(f"line names: {e} doesn't answer")
        return self.lines.get(number, "")        # unknown: a known name isn't erased

    # ---------- a source that says nothing any more ----------
    def hear(self, source, ask):
        """What the source answers, keeping note of since when it has been silent. An empty answer is silence too:
        it's normal for a night, not for days."""
        try:
            answer = ask()
        except Unavailable:
            self.note(source.name, False)
            raise
        self.note(source.name, bool(answer))
        return answer

    def note(self, name, answered):
        silent = self.store.get("silent") or {}
        if not answered:
            silent.setdefault(name, {"since": self.now().isoformat(), "told": False})["back"] = False
        elif name not in silent:
            return
        elif silent[name]["told"]:
            silent[name]["back"] = True
        else:
            del silent[name]
        self.store.set("silent", silent)

    def silence(self):
        """Without this, a service that changes its answers would stop the history of the delays, and nobody would know."""
        now, w = self.now(), self.app.say.w
        if now.hour not in AWAKE:
            return
        silent = self.store.get("silent") or {}
        for name, x in list(silent.items()):
            if x["back"]:
                self.say(Reply(w.HEARD_AGAIN.format(service=name)))
                del silent[name]
            elif not x["told"] and now - datetime.fromisoformat(x["since"]) >= SILENT:
                so = {self.trains.name: w.SILENT_TRAINS, self.routes.name: w.SILENT_ROUTES, Weather.name: w.SILENT_WEATHER}.get(name, w.SILENT_STRIKES)
                self.say(Reply(w.SILENT.format(service=name, so=so)))
                x["told"] = True
            self.store.set("silent", silent)      # after the message: if Telegram is out of reach, the next minute tries again

    # ---------- the followed trip ----------
    def follow(self):
        f = self.store.get("follow")
        if not f:
            self.checked = None
            return
        now, t = self.now(), unpack(f["trip"])
        if now > arrival(t) + timedelta(minutes=30):
            return self.save(f, None)
        remind = not f["reminded"] and now >= t.leave - timedelta(minutes=self.app.remind)
        due = not self.checked or now - self.checked >= CHECK_EVERY
        watching = any(leg.train or leg.trip_id for leg in t.rides) and now >= t.leave - CHECK_FROM
        if watching and (due or remind):
            self.checked = now
            t = self.app.live(t, again=True)
            f["checked"] = now.isoformat()
        if remind:
            f["reminded"] = True
            if now <= t.leave:
                day = self.app.lesson_day(f)
                rooms = self.app.lessons.check(day) if day else None      # a lesson cancelled this morning
                self.say(Reply(self.titled(f, self.app.say.reminder(t, now, self.app.strikes_on(t), self.app.rain_for(f, t), rooms)), self.stop()))
                f["told"] = self.known(t, f["told"])
                self.save(f, f)            # said: if the next message fails, this one isn't repeated
                self.changed(f, t, [], now)
                return
        self.changed(f, t, [leg for leg in t.rides if self.news(leg, f["told"], now)], now)

    def news(self, leg, told, now):
        """Is this worth a message? A ride that has already been left behind isn't."""
        if now > leg.end + timedelta(minutes=max(leg.delay or 0, 0)):
            return False
        before = told.get(ride(leg))
        if leg.cancelled:
            return before != "cancelled"
        if leg.delay is None or before == "cancelled":
            return False
        return abs(max(leg.delay, 0) - max(before or 0, 0)) >= WORTH

    def known(self, t, told):
        """What the owner has been told: an unknown delay doesn't erase the last known one."""
        out = dict(told)
        for leg in t.rides:
            if leg.cancelled or leg.delay is not None:
                out[ride(leg)] = "cancelled" if leg.cancelled else leg.delay
        return out

    def changed(self, f, t, news, now):
        """Says what is new, and only then saves that it was said: if Telegram is out of reach, the next check tries again."""
        trouble = problem(t)
        broke = trouble and trouble != f["problem"] and not (trouble == "doubt" and f.get("doubted"))
        if news or broke:
            if not self.current(f):
                return        # stopped or replaced while the delays were being read
            self.say(Reply(self.titled(f, self.app.say.change(t, news or [leg for leg in t.rides if known(leg)])), self.stop()))
            f["told"] = self.known(t, f["told"])
        f["trip"], f["problem"] = pack(t), trouble
        f["doubted"] = f.get("doubted") or trouble == "doubt"      # sources that keep changing their mind: said once
        if self.save(f, f) and broke and trouble != "doubt":
            when = f["when"] and self.when(f)
            for reply in self.app.offer(self.where(f, t, now), Place(**f["b"]), when):
                self.say(reply)

    def current(self, f):
        """Is it still the followed trip? /basta or a new trip may have come meanwhile."""
        now = self.store.get("follow")
        return bool(now) and key(now) == key(f)

    def save(self, old, new):
        with self.app.lock:
            if not self.current(old):
                return False
            self.store.set("follow", new)
            return True

    @staticmethod
    def titled(f, text):
        """Which lesson it's about, when it isn't a trip the owner asked for."""
        return f"{f['title']}\n\n{text}" if f.get("title") else text

    def stop(self):
        """Under everything written without being asked: one tap and it's quiet."""
        return [[(self.app.say.w.B_STOP, "stop:0")]]

    @staticmethod
    def when(f):
        return datetime.fromisoformat(f["when"])

    @staticmethod
    def where(f, t, now):
        """Where an alternative starts: the first place if you haven't left, otherwise the next stop on the way."""
        if now > t.leave:
            for leg in t.rides:
                if leg.at and leg.start + timedelta(minutes=max(leg.delay or 0, 0)) >= now:
                    return Place(leg.origin, *leg.at)
        return Place(**f["a"])


def key(f):
    return [(leg["line"], leg["start"]) for leg in f["trip"]]
