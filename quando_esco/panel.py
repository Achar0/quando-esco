"""The next time to leave home, in a file for other programs on the same server: a display on the desk, a page.

Only what the owner chose or was already told: the trip being followed, or the one written the evening before."""
import html
import json
import os
from dataclasses import replace
from datetime import date, datetime, timedelta

from .app import unpack
from .live import arrival, problem
from .model import Trip
from .texts import HOME, known

GONE = timedelta(minutes=5)      # after the time to leave it isn't news any more


class Panel:
    """Written only when something changes: this runs every minute, on disks that can be heard."""

    def __init__(self, app, folder):
        self.app, self.path, self.written = app, os.path.join(folder, "next.json"), None

    def tick(self):
        text = json.dumps(self.next(), ensure_ascii=False)
        if text == self.written:
            return
        os.makedirs(os.path.dirname(self.path), mode=0o700, exist_ok=True)
        with open(self.path + ".new", "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(self.path + ".new", self.path)      # nobody reads half a file
        self.written = text

    def next(self):
        """{} when there is nothing to leave for."""
        coming = [x for x in (self.followed(), self.planned()) if x and x[0].leave + GONE > self.app.now()]
        return self.entry(*min(coming, key=lambda x: x[0].leave)) if coming else {}

    def followed(self):
        """(trip, title, when its delays were read). Only from home: on the way back nobody is looking at the display."""
        f = self.app.store.get("follow")
        if not f or f["a"]["name"] != HOME:
            return None
        title = self.first_lesson(f["lesson"]) if f.get("lesson") else self.app.say.label(f["b"]["name"])
        return unpack(f["trip"]), title, f.get("checked")

    def planned(self):
        p = self.app.store.get("plan")
        if not p or not p["go"] or p["done"]:
            return None
        day = date.fromisoformat(p["key"].split()[0])
        if self.app.lessons.quiet(day) or self.app.lessons.key(day) != p["key"]:
            return None
        return unpack(p["go"]), self.first_lesson(p["key"]), None

    def first_lesson(self, key):
        items = self.app.lessons.on(date.fromisoformat(key.split()[0]))
        return items[0].title if items else ""

    def entry(self, t, title, checked):
        """Times in seconds since 1970. `way` is the timetable; `live` is the same with the delays, true at the time `checked`.
        `strike`: who is on strike at that hour, "" if nobody."""
        timetable = Trip(tuple(replace(leg, delay=None, low=None, cancelled=False, maybe_cancelled=False) for leg in t.legs))
        live = checked and any(known(leg) for leg in t.rides)
        way = lambda trip: html.unescape(self.app.say.way(trip))
        return {"leave": int(t.leave.timestamp()), "arrive": int(arrival(t).timestamp()), "title": title, "way": way(timetable),
                "live": way(t) if live else "", "checked": int(datetime.fromisoformat(checked).timestamp()) if live else 0,
                "trouble": problem(t) if live else "", "strike": ", ".join(self.app.say.stopped(s) for s in self.app.strikes_on(t))}
