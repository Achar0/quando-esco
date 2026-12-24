from datetime import date, datetime, time, timedelta, timezone
import math
import re
import unicodedata
import urllib.parse

from quando_esco import web
from quando_esco.model import ROME, Departure, Leg, Place, Trip, Unavailable

MILAN = (45.4642, 9.19)
SAME_PLACE_M = 1200      # a station, its metro stop and the square in front are one place
_BASE = "https://api.transitous.org/api"
_RAIL_MODES = "SUBWAY,TRAM,REGIONAL_RAIL,SUBURBAN"
_TRAIN_NUM_RE = re.compile(r"(?:^|[-\s])(\d+)$")
TRENORD = "it-Lombardia-Trenord_"


def _fold(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text.strip().lower())
    return "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")


def _exact(text: str, p: Place) -> bool:
    return _fold(text) in (_fold(p.name), _fold(f"{p.name} {p.area}"))


def _matches(text: str, p: Place) -> bool:
    """Every word is in the name, or is the town."""
    words = set(re.findall(r"\w+", _fold(text))) - set(re.findall(r"\w+", _fold(p.area)))
    return bool(words) and words <= set(re.findall(r"\w+", _fold(p.name)))


def _distance_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6_371_000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def _parse_iso(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(ROME)


def train_number(short_name: str) -> int | None:
    m = _TRAIN_NUM_RE.search((short_name or "").strip())
    return int(m.group(1)) if m else None


def _train(item: dict, stop_id: str) -> int | None:
    """Only trains whose delay can be read: other operators number their buses too."""
    return train_number(item.get("tripShortName") or "") if station_code(stop_id) else None


def station_code(stop_id: str) -> str:
    if stop_id.startswith(TRENORD):
        return stop_id.removeprefix(TRENORD)
    return ""


class Routes:
    def __init__(
        self,
        contact: str,
        get=web.get_json,
        now=lambda: datetime.now(ROME),
        near=MILAN,
        daily_limit: int = 500,
    ):
        self._headers = {"User-Agent": f"quando-esco/0.1 ({contact})"}
        self._get = get
        self._now = now
        self._near = near
        self._daily_limit = daily_limit
        self._day: date | None = None
        self._count = 0

    def _call(self, path: str, params: dict[str, str | int]):
        today = self._now().astimezone(ROME).date()
        if self._day != today:
            self._day = today
            self._count = 0
        if self._count >= self._daily_limit:
            raise Unavailable("Transitous")
        self._count += 1
        url = f"{_BASE}{path}?{urllib.parse.urlencode(params)}"
        return self._get(url, "Transitous", headers=self._headers)

    def find(self, text: str) -> list[Place]:
        raw = self._call(
            "/v1/geocode",
            {
                "text": text,
                "language": "it",
                "place": f"{self._near[0]},{self._near[1]}",
                "placeBias": 5,
            },
        )
        found: list[Place] = []
        for item in raw:
            areas = item.get("areas") or []
            if any(x.get("name") == "Lombardia" for x in areas):
                town = next((x["name"] for x in areas if x.get("default")), "")
                stop_id = item.get("id", "") if item.get("type") == "STOP" else ""
                found.append(Place(item["name"], float(item["lat"]), float(item["lon"]), town, stop_id))
        # A station with that name is what people mean; otherwise the exact name wins over shops that contain it
        if found and not (found[0].stop_id and _matches(text, found[0])):
            found.sort(key=lambda p: not _exact(text, p))
        kept: list[Place] = []
        for p in found:
            if not any((p.name.lower(), p.area) == (k.name.lower(), k.area) or _distance_m(p.lat, p.lon, k.lat, k.lon) < SAME_PLACE_M
                       for k in kept):
                kept.append(p)
        return kept[:4]

    def is_clear(self, text: str, places: list[Place]) -> bool:
        """The first one is surely what was meant."""
        if not places:
            return False
        first, others = places[0], places[1:]
        if _exact(text, first):
            return not any(_exact(text, p) for p in others)
        if first.stop_id and _matches(text, first):
            return not any(p.stop_id and _matches(text, p) or _exact(text, p) and p.area != first.area for p in others)
        return not others

    def plan(
        self,
        a: Place,
        b: Place,
        when: datetime,
        arrive: bool,
        rail_only: bool = False,
    ) -> list[Trip]:
        params: dict[str, str | int] = {
            "fromPlace": f"{a.lat},{a.lon}",
            "toPlace": f"{b.lat},{b.lon}",
            "time": when.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "arriveBy": "true" if arrive else "false",
            "numItineraries": 5,
        }
        if rail_only:
            params["transitModes"] = _RAIL_MODES

        data = self._call("/v5/plan", params)
        trips: list[Trip] = []
        for itin in data.get("itineraries") or []:
            legs: list[Leg] = []
            for item in itin.get("legs") or []:
                frm = item["from"]
                to = item["to"]
                origin = a.name if frm["name"] == "START" else frm["name"]
                dest = b.name if to["name"] == "END" else to["name"]
                legs.append(
                    Leg(
                        mode=item["mode"],
                        line=item.get("routeShortName") or "",
                        start=_parse_iso(item["scheduledStartTime"]),
                        end=_parse_iso(item["scheduledEndTime"]),
                        origin=origin,
                        dest=dest,
                        headsign=item.get("headsign") or "",
                        origin_id=frm.get("stopId") or "",
                        dest_id=to.get("stopId") or "",
                        train=_train(item, frm.get("stopId") or ""),
                        cancelled=bool(item.get("cancelled", False)),
                        at=(frm["lat"], frm["lon"]),
                    )
                )
            if legs:
                trips.append(Trip(legs=tuple(legs)))
        return trips

    def last(self, a: Place, b: Place, now: datetime) -> Trip | None:
        now_rome = now.astimezone(ROME)
        target_day = now_rome.date() if now_rome.hour < 3 else now_rome.date() + timedelta(days=1)
        cutoff = datetime.combine(target_day, time(3, 0), tzinfo=ROME)
        trips = self.plan(a, b, cutoff, arrive=True, rail_only=True)
        after_now = [t for t in trips if t.leave > now_rome]
        if not after_now:
            return None
        return max(after_now, key=lambda t: t.leave)

    def departures(self, stop_id: str, radius: int, count: int, near: tuple[float, float] | None = None) -> list[Departure]:
        """Around a stop, or around a point when there is no stop."""
        where = {"stopId": stop_id} if stop_id else {"center": f"{near[0]},{near[1]}"}
        data = self._call("/v5/stoptimes", where | {"n": count, "radius": radius})
        deps: list[Departure] = []
        seen: set[str] = set()
        for item in data.get("stopTimes") or []:
            place = item["place"]
            end = (item.get("tripTo") or {}).get("name", "")
            if end and _fold(end) == _fold(place["name"]):
                continue   # it ends here, maybe on the other side of the road
            ride = item.get("tripId")
            if ride in seen:
                continue   # the same bus at the next stop, still within the radius
            if ride:
                seen.add(ride)
            when_str = place.get("scheduledDeparture") or place["departure"]
            deps.append(
                Departure(
                    line=item.get("routeShortName") or "",
                    mode=item["mode"],
                    headsign=item.get("headsign") or "",
                    when=_parse_iso(when_str),
                    stop_id=place.get("stopId") or "",
                    train=_train(item, place.get("stopId") or ""),
                    cancelled=bool(item.get("cancelled") or item.get("tripCancelled") or place.get("cancelled")),
                )
            )
        deps.sort(key=lambda d: d.when)
        return deps
