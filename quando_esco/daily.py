"""When the bot writes about lessons and exams without being asked: the evening before, before leaving, before going back.

The reminder and the delays are the ones of a followed trip (watcher.py): here it's only chosen which trip, and when."""
from datetime import date, timedelta

from .app import pack, unpack
from .lessons import EVENING
from .live import arrival
from .model import Place, Reply
from .texts import clock

CHECK = timedelta(minutes=60)          # before leaving: the trip is looked up again
AHEAD = timedelta(hours=5)             # before the first lesson: a plan is needed, if the evening one was never made
GOING_BACK = timedelta(minutes=30)     # before the end of the last lesson
WORTH = timedelta(minutes=3)           # a change of the time to leave that is worth a message
AGAIN = timedelta(minutes=10)          # between two tries when a service is down
TRIES = 4                              # then the evening message goes out without a trip


class Daily:
    """Remembers in the database what was already done, so a restart neither repeats a message nor loses one.

    "evening": the key of the last day written about. "plan": the trips of today, or of tomorrow after the evening message."""

    def __init__(self, app, say, now):
        self.app, self.store, self.lessons, self.say, self.now = app, app.store, app.lessons, say, now
        self.tried = {}                  # {what: (when, how many times)}

    def tick(self):
        self.forget_old()
        coming = self.lessons.coming()
        if coming:
            self.evening(coming)
            self.today(coming[0])

    def forget_old(self):
        """The day was cancelled, moved or silenced: its trip isn't followed any more."""
        with self.app.lock:
            f = self.store.get("follow")
            if f and f.get("lesson"):
                day = date.fromisoformat(f["lesson"].split()[0])
                if self.lessons.quiet(day) or self.lessons.key(day) != f["lesson"]:
                    self.store.set("follow", None)

    def may(self, what):
        """No more than one try every few minutes: each one asks something to a service run by volunteers."""
        now = self.now()
        self.tried = {k: v for k, v in self.tried.items() if now - v[0] < timedelta(days=1)}
        at, times = self.tried.get(what, (None, 0))
        if at and now - at < AGAIN:
            return False
        self.tried[what] = (now, times + 1)
        return True

    # ---------- the evening before ----------
    def evening(self, coming):
        for x in coming:                       # each lesson has the clock of its own place
            here = self.now().astimezone(x.start.tzinfo)
            days = (x.start.date() - here.date()).days
            if days >= 1:
                break
        else:
            return
        day = x.start.date()
        if days > 1 or here.time() < EVENING or self.lessons.quiet(day):
            return
        key = self.lessons.key(day)
        what = f"evening {key}"
        if self.store.get("evening") == key or not self.may(what):
            return
        p = self.lessons.plan(day)
        if p.why == "down" and self.tried[what][1] < TRIES:
            return
        self.say(self.lessons.day_card(p))
        self.store.set("evening", key)
        if p.go:                       # otherwise it's looked for again in the morning
            self.save(key, p, told=True)

    def save(self, key, p, told):
        plan = {"key": key, "told": told, "go": pack(p.go) if p.go else None, "done": False, "back": False}
        self.store.set("plan", plan)
        return plan

    # ---------- the day ----------
    def today(self, x):
        now = self.now()
        day = x.start.date()
        if day != now.astimezone(x.start.tzinfo).date() or self.lessons.quiet(day):
            return
        key, items = self.lessons.key(day), self.lessons.on(day)
        plan = self.store.get("plan")
        plan = plan if plan and plan["key"] == key else None
        begin, last = items[0].start, max(items, key=lambda x: x.end)
        if begin > now and not (plan and plan["done"]):
            if not plan:
                if begin - now > AHEAD or not self.may(f"plan {key}"):
                    return
                p = self.lessons.plan(day, back=False)
                if p.why == "down":
                    return
                plan = self.save(key, p, told=False)
            if plan["go"]:
                self.leave(day, plan, items[0])
        elif last.end - GOING_BACK <= now < last.end and not (plan and plan["back"]):
            self.go_back(day, key, last)

    def leave(self, day, plan, lesson):
        """An hour before: looks again, follows the trip, tells if the time to leave has moved.

        Nothing is "done" before the one message that matters is safe: Telegram may be out of reach right now."""
        now, before = self.now(), unpack(plan["go"])
        if now < before.leave - CHECK or not self.may(f"leave {plan['key']}"):
            return
        p = self.lessons.plan(day, back=False)
        t = p.go or before                     # a service is down: the one of the evening before is still good
        done = plan | {"done": True}
        if t.leave < now - timedelta(minutes=1):
            return self.store.set("plan", done)
        say, w = self.app.say, self.app.say.w
        title = f"🎓 {say.lesson_row(lesson)}"
        moved = plan["told"] and abs(t.leave - before.leave) >= WORTH
        busy = self.busy()                     # the owner is following another trip: only a message, now
        if not busy:                           # first, because from here on the reminder comes by itself
            self.app.follow(t, p.home, p.first, lesson.start, False, {}, title=title, lesson=plan["key"])
            self.store.set("plan", done)
        if moved:
            self.say(Reply("\n".join([title, "", w.LEAVE_MOVED.format(new=clock(t.leave), old=clock(before.leave)), say.way(t),
                                      w.NEW_ARRIVAL.format(time=clock(arrival(t)))])))
        elif busy:
            self.say(Reply(f"{title}\n\n{say.go(t)}"))
        self.store.set("plan", done)

    def go_back(self, day, key, last):
        """Only trains have live delays: for the others there would be nothing to tell."""
        if not self.may(f"back {key}"):
            return
        p = self.lessons.plan(day, go=False)
        if p.why == "down":
            return
        plan = self.store.get("plan") or {}
        plan = plan if plan.get("key") == key else {"key": key, "told": False, "go": None, "done": True}
        self.store.set("plan", plan | {"back": True})
        if p.back and any(leg.train for leg in p.back.rides) and not self.busy():
            self.app.follow(p.back, p.last, p.home, None, True, {}, title=f"🏠 {self.app.say.w.BACK_HOME}", lesson=key)

    def busy(self):
        """The owner is following a trip of their own."""
        f = self.store.get("follow")
        return bool(f) and not f.get("lesson") and arrival(unpack(f["trip"])) > self.now()
