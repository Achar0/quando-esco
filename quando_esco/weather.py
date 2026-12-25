"""Does it rain while you're outdoors? The forecast is Open-Meteo's: free, without an account, under CC BY 4.0.

It never learns where home is: it's asked about a tenth of a degree, an area of about ten kilometres."""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from . import web
from .live import arrival
from .model import Unavailable

URL = ("https://api.open-meteo.com/v1/forecast?latitude={}&longitude={}"
       "&hourly=precipitation_probability,precipitation,snowfall&forecast_days=4&timeformat=unixtime")
WAIT = 4                               # seconds: the answer about a trip doesn't wait longer than this for one line
EVERY = timedelta(hours=1)
AGAIN = timedelta(minutes=10)          # after a try without an answer
STILL_GOOD = timedelta(hours=6)        # for the last forecast, when there isn't a newer one
AHEAD = timedelta(days=2)              # further away nobody knows at what hour it rains
AROUND = timedelta(minutes=30)
HOUR = timedelta(hours=1)
LIKELY, ENOUGH = 50, 0.2               # % and mm in an hour. Both: when a shower is over there are hours with "82%, 0 mm"
WATER = 1 / 0.7                        # mm in a centimetre of snow
AREAS = 30                             # kept in memory


@dataclass(frozen=True)
class Wet:
    chance: int            # %
    snow: bool = False


def outdoors(t, b):
    """[(lat, lon, when)] of a trip to b: when you leave, wherever you get on, and when you arrive."""
    stops = [(*leg.at, leg.start) for leg in t.rides if leg.at]
    first = stops[0][:2] if stops else (b.lat, b.lon)
    return [(*first, t.leave), *stops, (b.lat, b.lon, arrival(t))]


class Weather:
    """Kept in memory. Whatever happens to the service, an answer about a trip only loses a line."""
    name = "Open-Meteo"

    def __init__(self, now, get_json=web.get_json):
        self.now, self.get_json = now, get_json
        self.known, self.next = {}, None       # {area: (when it was read, {end of an hour: (%, mm, cm of snow)})}

    def worst(self, moments):
        """The likeliest rain, or snow, around these (lat, lon, when). None: it stays dry, or nobody knows."""
        now, found = self.now(), []
        for lat, lon, when in moments:
            if now - AROUND < when < now + AHEAD:
                found += [Wet(chance, snow * WATER >= water / 2) for end, (chance, water, snow) in self.hours(lat, lon).items()
                          if when - AROUND < end < when + AROUND + HOUR and chance >= LIKELY and water >= ENOUGH]
        return max(found, key=lambda x: x.chance, default=None)

    def hours(self, lat, lon):
        now = self.now()
        read_at, hours = self.known.get(area(lat, lon), (None, {}))
        if read_at and now - read_at < EVERY:
            return hours
        if not self.next or now >= self.next:
            try:
                return self.read(lat, lon)
            except Unavailable:
                pass
        return hours if read_at and now - read_at < STILL_GOOD else {}

    def read(self, lat, lon):
        try:
            hours = self.parse(self.get_json(URL.format(*area(lat, lon)), self.name, timeout=WAIT))
        except Unavailable:
            self.next = self.now() + AGAIN     # for every area: a trip through five of them must not wait five times
            raise
        self.known = dict(list(self.known.items())[1 - AREAS:]) | {area(lat, lon): (self.now(), hours)}
        self.next = None
        return hours

    def parse(self, answer):
        """Every number is about the hour that ends at that time."""
        try:
            h = answer["hourly"]
            rows = zip(h["time"], h["precipitation_probability"], h["precipitation"], h["snowfall"], strict=True)
            hours = {datetime.fromtimestamp(end, timezone.utc): (min(round(chance), 100), float(water), float(snow or 0))
                     for end, chance, water, snow in rows if chance is not None and water is not None}
        except (KeyError, TypeError, ValueError, OverflowError, OSError):
            hours = {}
        if not hours:
            raise Unavailable(self.name)
        return hours


def area(lat, lon):
    return round(lat, 1) + 0.0, round(lon, 1) + 0.0      # + 0.0: there is also a -0.0
