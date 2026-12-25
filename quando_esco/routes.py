from datetime import date, datetime, time, timedelta, timezone
import html
import math
import re
import threading
import unicodedata
import urllib.parse
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from quando_esco import early, web
from quando_esco.model import ROME, City, Departure, Leg, Place, Reading, Trip, Unavailable, believable, combine, local

MILAN = (45.4642, 9.19)
SAME_PLACE_M = 1200      # a station, its metro stop and the square in front are one place
_NEAR_M = 80_000.0
_SAME_CITY_M = 30_000.0
_BASE = "https://api.transitous.org/api"
_RAIL_MODES = "SUBWAY,TRAM,REGIONAL_RAIL,SUBURBAN"
# Without the metro the way goes through a railway station, often further than the quarter of an hour on foot allowed otherwise
_TRAINS_ONLY = {"transitModes": "HIGHSPEED_RAIL,LONG_DISTANCE,NIGHT_RAIL,REGIONAL_RAIL,SUBURBAN", "maxPreTransitTime": 1800, "maxPostTransitTime": 1800}
_TRAIN_NUM_RE = re.compile(r"(?:^|[-\s])(\d+)$")
_BLOCK_TAG_RE = re.compile(r"</?(?:br|p|div|li|tr|h\d)\b[^>]*>", re.IGNORECASE)
_TAG_RE = re.compile(r"<[^>]*>")
_LIVE_REASONS = {"OBSERVED", "PREDICTED", "PROPAGATED"}
_CITY_RE = re.compile(r"place_\d+$|city$")          # a big one. Its size is in the category: Paris is "place_6", ...
_SMALLER = ("place_capital", "town", "municipality", "borough", "village")      # ...Paris, Texas "place_capital_8"
_TRIP_CACHE_TTL = timedelta(seconds=60)
_TRIP_CACHE_MAX = 50
TRENORD = "it-Lombardia-Trenord_"
_TRENITALIA = "it-trenitalia_"


def _fold(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text.strip().lower())
    return "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")


def _words_str(text: str) -> str:
    return " ".join(re.findall(r"\w+", _fold(text)))


def _exact(text: str, p: Place) -> bool:
    target = _words_str(text)
    if not target:
        return False
    first_area = p.area.split(",", 1)[0]
    return target in (
        _words_str(p.name),
        _words_str(f"{p.name} {p.area}"),
        _words_str(f"{p.name} {first_area}"),
    )


def _matches(text: str, p: Place) -> bool:
    """Every word is in the name, or is the town/area."""
    words = set(re.findall(r"\w+", _fold(text))) - set(re.findall(r"\w+", _fold(p.area)))
    return bool(words) and words <= set(re.findall(r"\w+", _fold(p.name)))


def _distance_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6_371_000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(min(1.0, a)))


def _on_earth(point: dict) -> bool:
    """Has a latitude and a longitude that exist."""
    return all(isinstance(point.get(key), (int, float)) and not isinstance(point[key], bool) and abs(point[key]) <= limit
               for key, limit in (("lat", 90), ("lon", 180)))


def _valid_tz(tz: str) -> bool:
    if not tz:
        return False
    try:
        ZoneInfo(tz)
        return True
    except (ZoneInfoNotFoundError, ValueError, KeyError, OSError):      # OSError: a name too long, or a folder
        return False


def _parse_utc(value: str) -> datetime:
    if not isinstance(value, str):
        raise ValueError("timestamp must be string")
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError("timestamp must have offset")
    return dt


def _named_areas(raw_areas) -> list[dict]:
    if not isinstance(raw_areas, list):
        return []
    return [x for x in raw_areas if isinstance(x, dict) and isinstance(x.get("name"), str) and x["name"].strip()]


def _extract_areas(raw_areas) -> tuple[str, str, str]:
    """Return (town, region, country) from a Transitous areas list."""
    valid = _named_areas(raw_areas)
    town = next((x["name"].strip() for x in valid if x.get("default")), "")
    region = next((x["name"].strip() for x in valid if x.get("adminLevel") == 4), "")
    country = next((x["name"].strip() for x in valid if x.get("adminLevel") == 2), "")
    if not region and not country and not any("adminLevel" in x for x in valid):
        region = next((x["name"].strip() for x in valid if not x.get("default")), "")
    return town, region, country


def _far_area(name: str, town: str, region: str, country: str, is_city: bool = False) -> str:
    folded = _fold(name)
    candidates = (region, town) if is_city else (town, region)
    first = next((c for c in candidates if c and _fold(c) != folded), "")
    parts = [p for p in (first, country) if p and _fold(p) != folded]
    if len(parts) == 2 and _fold(parts[0]) == _fold(parts[1]):
        parts = parts[:1]
    return ", ".join(parts)


def _is_live(stop: dict, item: dict) -> bool:
    reason = stop.get("departureTimestampReason")
    return reason in _LIVE_REASONS if reason else bool(item.get("realTime"))


def _stop_track(stop: dict) -> str:
    for key in ("track", "scheduledTrack"):
        val = stop.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    return ""


def _line(item: dict, stop_id: str) -> str:
    short = (item.get("routeShortName") or "").strip() if isinstance(item.get("routeShortName"), str) else ""
    trip_short = (item.get("tripShortName") or "").strip() if isinstance(item.get("tripShortName"), str) else ""
    if stop_id.startswith(_TRENITALIA) and short and trip_short:
        return trip_short if trip_short.startswith(f"{short} ") else f"{short} {trip_short}"
    if short:
        return short
    for key in ("routeLongName", "agencyName"):
        val = item.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()[:25]
    return ""


def _clean_alerts(raw_alerts, ride_start: datetime, ride_end: datetime) -> tuple[str, ...]:
    if not isinstance(raw_alerts, list):
        return ()
    kept: list[str] = []
    for alert in raw_alerts:
        if not isinstance(alert, dict):
            continue
        header = alert.get("headerText")
        if not isinstance(header, str):
            continue
        periods = alert.get("impactPeriod")
        if isinstance(periods, list) and periods:
            overlaps = False
            for period in periods:
                if not isinstance(period, dict):
                    continue
                try:
                    p_start = _parse_utc(period["start"]) if period.get("start") else None
                    p_end = _parse_utc(period["end"]) if period.get("end") else None
                except ValueError:
                    continue
                if (p_start is None or p_start <= ride_end) and (p_end is None or p_end >= ride_start):
                    overlaps = True
                    break
            if not overlaps:
                continue

        text = _BLOCK_TAG_RE.sub(" ", header)
        text = _TAG_RE.sub("", text)
        text = " ".join(html.unescape(text).split())
        if not text:
            continue
        if len(text) > 140:
            text = text[:139].rstrip() + "…"
        if text not in kept:
            kept.append(text)
            if len(kept) == 2:
                break
    return tuple(kept)


def train_number(short_name: str) -> int | None:
    if not isinstance(short_name, str):
        return None
    m = _TRAIN_NUM_RE.search(short_name.strip())
    return int(m.group(1)) if m else None


def _train(item: dict, stop_id: str) -> int | None:
    """Only trains whose delay can be read: buses and coaches number their runs too."""
    if item.get("mode") in ("BUS", "COACH") or not station_code(stop_id):
        return None
    return train_number(item.get("tripShortName") or "")


def station_code(stop_id: str) -> str:
    if not isinstance(stop_id, str):
        return ""
    if stop_id.startswith(TRENORD):
        return stop_id.removeprefix(TRENORD)
    if stop_id.startswith(_TRENITALIA):
        code = stop_id.removeprefix(_TRENITALIA).removesuffix(":station")
        if code.isdigit():
            return f"S{code}"
        if code.startswith("S") and code[1:].isdigit():
            return code
    return ""


class Routes:
    name = "Transitous"

    def __init__(
        self,
        contact: str,
        get=web.get_json,
        now=lambda: datetime.now(ROME),
        daily_limit: int = 500,
    ):
        self._headers = {"User-Agent": f"quando-esco/0.2 ({contact})"}
        self._get = get
        self._now = now
        self._daily_limit = daily_limit
        self._lock = threading.Lock()
        self._day: date | None = None
        self._count = 0
        self._trip_cache: dict[str, tuple[datetime, dict]] = {}

    def _call(self, path: str, params: dict[str, str | int]):
        with self._lock:
            today = self._now().astimezone(ROME).date()
            if self._day != today:
                self._day = today
                self._count = 0
            if self._count >= self._daily_limit:
                raise Unavailable(self.name)
            self._count += 1
        url = f"{_BASE}{path}?{urllib.parse.urlencode(params)}"
        return self._get(url, self.name, headers=self._headers)

    def find(
        self,
        text: str,
        near: tuple[float, float] = MILAN,
        language: str = "it",
    ) -> list[Place]:
        raw = self._call(
            "/v1/geocode",
            {
                "text": text,
                "language": language,
                "place": f"{near[0]},{near[1]}",
                "placeBias": 5,
            },
        )
        if not isinstance(raw, list):
            raise Unavailable(self.name)

        folded_query = _fold(text)
        city_hits: list[tuple[bool, bool, Place]] = []      # (small, far, place)
        city_indices: set[int] = set()
        near_matching: list[Place] = []
        far_matching: list[Place] = []
        near_unmatched: list[Place] = []
        near_stop_matches = False

        parsed_rows: list[tuple[int, bool, str, Place, Place]] = []
        for idx, item in enumerate(raw):
            if not isinstance(item, dict):
                continue
            name = item.get("name")
            lat_raw, lon_raw = item.get("lat"), item.get("lon")
            if not isinstance(name, str) or not name.strip() or not _on_earth(item):
                continue
            lat, lon = float(lat_raw), float(lon_raw)
            kind = item.get("type") if isinstance(item.get("type"), str) else ""
            cat = item.get("category") if isinstance(item.get("category"), str) else ""
            is_city = kind == "PLACE" and (cat.startswith("place_") or cat == "city")
            is_near = _distance_m(near[0], near[1], lat, lon) <= _NEAR_M
            stop_id = item.get("id") if (kind == "STOP" and isinstance(item.get("id"), str)) else ""
            town, region, country = _extract_areas(item.get("areas"))
            normal_area = town if is_near else _far_area(name, town, region, country, is_city=is_city)
            city_area = _far_area(name, town, region, country, is_city=True)
            normal_place = Place(name, lat, lon, normal_area, stop_id)
            city_place = Place(name, lat, lon, city_area, "")
            if is_near and stop_id and (_exact(text, normal_place) or _matches(text, normal_place)):
                near_stop_matches = True
            parsed_rows.append((idx, is_near, cat if is_city else "", normal_place, city_place))

        if not near_stop_matches and folded_query:
            for idx, is_near, cat, _, city_place in parsed_rows:
                if cat and _fold(city_place.name) == folded_query:
                    city_hits.append((not _CITY_RE.match(cat), not is_near, city_place))
                    city_indices.add(idx)
            city_hits.sort(key=lambda hit: hit[:2])
            if sum(not small for small, *_ in city_hits) == 1:      # Pavia isn't the one in Portugal
                city_hits = city_hits[:1]

        for idx, is_near, _, place, _ in parsed_rows:
            if idx in city_indices:
                continue
            matched = _exact(text, place) or _matches(text, place)
            if is_near and matched:
                near_matching.append(place)
            elif not is_near and matched:
                far_matching.append(place)
            elif is_near:
                near_unmatched.append(place)

        pool = near_matching or far_matching or ([] if city_hits else near_unmatched)
        # A station with that name is what people mean; otherwise the exact name wins over shops that contain it.
        if pool and not (pool[0].stop_id and _matches(text, pool[0])):
            pool.sort(key=lambda p: not _exact(text, p))

        kept: list[Place] = []
        for p in [*(place for *_, place in city_hits), *pool]:
            if not any(
                (p.name.lower(), p.area) == (k.name.lower(), k.area)
                or _distance_m(p.lat, p.lon, k.lat, k.lon) < SAME_PLACE_M
                for k in kept
            ):
                kept.append(p)
        return kept[:4]

    def is_clear(self, text: str, places: list[Place]) -> bool:
        """The first one is surely what was meant."""
        if not places:
            return False
        first, others = places[0], places[1:]
        if _exact(text, first):
            if ", " in first.area:
                return not any(_exact(text, p) and ", " in p.area for p in others)
            return not any(_exact(text, p) for p in others)
        if first.stop_id and _matches(text, first):
            return not any(p.stop_id and _matches(text, p) or _exact(text, p) and p.area != first.area for p in others)
        return not others

    def cities(self, text: str, language: str = "it") -> list[City]:
        """The big city with that name when there's only one, otherwise all of them. "Paris Texas" works too."""
        raw = self._call("/v1/geocode", {"text": text, "language": language, "type": "PLACE"})
        if not isinstance(raw, list):
            raise Unavailable(self.name)

        folded_query = _fold(text)
        query_words = set(re.findall(r"\w+", folded_query))
        if not folded_query or not query_words:
            return []

        candidates: list[tuple[int, bool, City]] = []       # (size: 0 is a big city, not that exact name, city)
        for item in raw:
            if not isinstance(item, dict):
                continue
            name = item.get("name")
            lat_raw, lon_raw = item.get("lat"), item.get("lon")
            cat = item.get("category")
            tz = item.get("tz")
            if (
                not isinstance(name, str)
                or not name.strip()
                or not _on_earth(item)
                or not isinstance(cat, str)
                or not isinstance(tz, str)
                or not _valid_tz(tz)
            ):
                continue
            size = 0 if _CITY_RE.match(cat) else next((n for n, kind in enumerate(_SMALLER, 1) if cat.startswith(kind)), None)
            if size is None:
                continue
            town, region, country = _extract_areas(item.get("areas"))
            areas = " ".join(area["name"] for area in _named_areas(item.get("areas")))
            folded_name = _fold(name)
            if not query_words <= set(re.findall(r"\w+", f"{folded_name} {_fold(areas)}")) or not (
                    query_words & set(re.findall(r"\w+", folded_name)) or folded_name == folded_query):
                continue

            # Several villages with one name can be in the same region: their town tells them apart
            area = _far_area(name, town, region, country, is_city=size == 0)
            candidates.append((size, folded_name != folded_query,
                               City(name=name, lat=float(lat_raw), lon=float(lon_raw), tz=tz, area=area)))

        big = [c for size, other_name, c in candidates if size == 0 and not other_name]
        if big and all(_distance_m(big[0].lat, big[0].lon, c.lat, c.lon) < _SAME_CITY_M for c in big):
            return big[:1]
        candidates.sort(key=lambda c: c[:2])
        kept: list[City] = []
        for *_, city in candidates:
            if any(_distance_m(city.lat, city.lon, k.lat, k.lon) < _SAME_CITY_M for k in kept):
                continue
            kept.append(city)
            if len(kept) == 5:
                break
        return kept

    def city_at(self, lat: float, lon: float, language: str = "it") -> City | None:
        raw = self._call("/v1/reverse-geocode", {"place": f"{lat},{lon}", "language": language})
        if not isinstance(raw, list):
            raise Unavailable(self.name)

        for item in raw:
            if not isinstance(item, dict):
                continue
            tz = item.get("tz")
            if not isinstance(tz, str) or not _valid_tz(tz):
                continue
            town, region, country = _extract_areas(item.get("areas"))
            if not town:
                continue
            area = ", ".join(p for p in (region, country) if p)
            return City(name=town, lat=round(lat, 2), lon=round(lon, 2), tz=tz, area=area)
        return None

    def area_at(self, lat: float, lon: float) -> tuple[str, str] | None:
        """(region, province) of a point in Italy, in Italian. ("", "") abroad, None if there's nothing around to tell from."""
        raw = self._call("/v1/reverse-geocode", {"place": f"{lat},{lon}", "language": "it"})
        if not isinstance(raw, list):
            raise Unavailable(self.name)
        items = [item for item in raw if isinstance(item, dict) and item.get("country")]
        for item in items:
            named = _named_areas(item.get("areas"))
            region, province = (next((x["name"].strip() for x in named if x.get("adminLevel") == level), "") for level in (4, 6))
            if item["country"] == "IT" and region:
                return region, province
        return ("", "") if items else None

    def plan(
        self,
        a: Place,
        b: Place,
        when: datetime,
        arrive: bool,
        rail_only: bool = False,
    ) -> list[Trip]:
        trips, gone = self._plan(a, b, when, arrive, {"transitModes": _RAIL_MODES} if rail_only else {})
        if gone and not trips:
            trips, _ = self._plan(a, b, when, arrive, _TRAINS_ONLY)
        return trips

    def _plan(self, a: Place, b: Place, when: datetime, arrive: bool, limits: dict[str, str | int]) -> tuple[list[Trip], list[Trip]]:
        """(the trips, the ones with a ride that isn't there: see `early`)."""
        params: dict[str, str | int] = {
            "fromPlace": f"{a.lat},{a.lon}",
            "toPlace": f"{b.lat},{b.lon}",
            "time": when.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "arriveBy": "true" if arrive else "false",
            "numItineraries": 5,
        } | limits

        data = self._call("/v5/plan", params)
        if not isinstance(data, dict) or not isinstance(data.get("itineraries"), list):
            raise Unavailable(self.name)

        trips: list[Trip] = []
        gone: list[Trip] = []
        for itin in data["itineraries"]:
            if not isinstance(itin, dict) or not isinstance(itin.get("legs"), list):
                continue
            legs: list[Leg] = []
            broken = False
            for item in itin["legs"]:
                if not isinstance(item, dict):
                    broken = True
                    break
                try:
                    mode = item["mode"]
                    frm = item["from"]
                    to = item["to"]
                    if (
                        not isinstance(mode, str)
                        or not isinstance(frm, dict)
                        or not isinstance(to, dict)
                        or not isinstance(frm.get("name"), str)
                        or not isinstance(to.get("name"), str)
                        or not _on_earth(frm)
                    ):
                        broken = True
                        break
                    sched_start = _parse_utc(item["scheduledStartTime"])
                    sched_end = _parse_utc(item["scheduledEndTime"])
                    start = local(sched_start, frm.get("tz") or "Europe/Rome")
                    end = local(sched_end, to.get("tz") or "Europe/Rome")
                    origin = a.name if frm["name"] == "START" else frm["name"]
                    dest = b.name if to["name"] == "END" else to["name"]
                    origin_id = frm.get("stopId") if isinstance(frm.get("stopId"), str) else ""
                    dest_id = to.get("stopId") if isinstance(to.get("stopId"), str) else ""
                    trip_id = item.get("tripId") if isinstance(item.get("tripId"), str) else ""

                    readings: tuple[Reading, ...] = ()
                    if mode != "WALK":
                        live = _is_live(frm, item)
                        is_cancelled = bool(item.get("cancelled") or frm.get("cancelled") or to.get("cancelled"))
                        if live or is_cancelled:
                            if live:
                                actual_start = _parse_utc(item["startTime"])
                                delay_val: int | None = believable(round((actual_start - sched_start).total_seconds() / 60))
                            else:
                                delay_val = None
                            readings = (Reading(self.name, delay=delay_val, cancelled=is_cancelled),)
                    delay, low, cancelled, maybe_cancelled = combine(readings)

                    legs.append(
                        Leg(
                            mode=mode,
                            line=_line(item, origin_id),
                            start=start,
                            end=end,
                            origin=origin,
                            dest=dest,
                            headsign=item.get("headsign") if isinstance(item.get("headsign"), str) else "",
                            origin_id=origin_id,
                            dest_id=dest_id,
                            train=_train(item, origin_id),
                            delay=delay,
                            cancelled=cancelled,
                            at=(float(frm["lat"]), float(frm["lon"])),
                            trip_id=trip_id,
                            track=_stop_track(frm),
                            readings=readings,
                            low=low,
                            maybe_cancelled=maybe_cancelled,
                            alerts=_clean_alerts(item.get("alerts"), sched_start, sched_end),
                        )
                    )
                except (KeyError, TypeError, ValueError):
                    broken = True
                    break
            if not broken and legs:
                missing = any(early.gone(leg.trip_id, leg.line, leg.start) for leg in legs)
                (gone if missing else trips).append(Trip(legs=tuple(legs)))
        return trips, gone

    def check(self, leg: Leg) -> dict | None:
        if not leg.trip_id:
            return None
        has_reading = any(r.source == self.name for r in leg.readings)
        now = self._now()
        if not (has_reading or leg.start - timedelta(minutes=30) <= now <= leg.start + timedelta(minutes=5)):
            return None

        with self._lock:
            now = self._now()
            self._trip_cache = {k: v for k, v in self._trip_cache.items() if now - v[0] < _TRIP_CACHE_TTL}
            cached = self._trip_cache.get(leg.trip_id)

        if cached is not None:
            data = cached[1]
        else:
            data = self._call("/v5/trip", {"tripId": leg.trip_id})
            if not isinstance(data, dict) or not isinstance(data.get("legs"), list):
                raise Unavailable(self.name)
            with self._lock:
                now = self._now()
                self._trip_cache[leg.trip_id] = (now, data)
                while len(self._trip_cache) > _TRIP_CACHE_MAX:
                    oldest = next(iter(self._trip_cache))
                    del self._trip_cache[oldest]

        trip_cancelled = bool(data.get("cancelled") or data.get("tripCancelled"))
        for item in data["legs"]:
            if not isinstance(item, dict):
                continue
            mid = item.get("intermediateStops")
            stops = [item.get("from"), *(mid if isinstance(mid, list) else []), item.get("to")]
            for stop in stops:
                if not isinstance(stop, dict):
                    continue
                if (stop.get("stopId") or "") != leg.origin_id:
                    continue
                sched_str = stop.get("scheduledDeparture")
                if not isinstance(sched_str, str):
                    continue
                try:
                    sched = _parse_utc(sched_str)
                except ValueError:
                    continue
                if sched != leg.start:
                    continue

                is_cancelled = bool(trip_cancelled or item.get("cancelled") or stop.get("cancelled"))
                live = _is_live(stop, item)
                if not live and not is_cancelled:
                    return None
                if live:
                    dep_str = stop.get("departure")
                    if not isinstance(dep_str, str):
                        return None
                    try:
                        dep = _parse_utc(dep_str)
                    except ValueError:
                        return None
                    delay_val: int | None = believable(round((dep - sched).total_seconds() / 60))
                else:
                    delay_val = None

                out: dict = {"reading": Reading(self.name, delay=delay_val, cancelled=is_cancelled)}
                track = _stop_track(stop)
                if track:
                    out["track"] = track
                return out
        return None

    def last(self, a: Place, b: Place, now: datetime) -> Trip | None:
        tz = now.tzinfo or ROME
        target_day = now.date() if now.hour < 3 else now.date() + timedelta(days=1)
        for cutoff in (datetime.combine(target_day, time(3, 0), tzinfo=tz), early.over(now)):
            trips = self.plan(a, b, cutoff, arrive=True, rail_only=True) if cutoff else []
            after_now = [t for t in trips if t.leave > now]
            if after_now:
                return max(after_now, key=lambda t: t.leave)
        return None

    def runs(self, stop_id: str, day: date) -> bool:
        """Whether that stop has rides on that day. A timetable can end before the next one is out."""
        morning = datetime.combine(day, time(9, 0), tzinfo=ROME)
        params = {"stopId": stop_id, "n": 30, "radius": 100, "time": morning.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
        data = self._call("/v5/stoptimes", params)
        if not isinstance(data, dict) or not isinstance(data.get("stopTimes"), list):
            raise Unavailable(self.name)
        feed = stop_id.partition("_")[0] + "_"         # the station next to it may have a timetable of its own
        for item in data["stopTimes"]:
            try:
                if feed in item["tripId"] and _parse_utc(item["place"]["departure"]) - morning < timedelta(hours=12):
                    return True
            except (KeyError, TypeError, ValueError):
                continue
        return False

    def departures(
        self,
        stop_id: str,
        radius: int,
        count: int,
        near: tuple[float, float] | None = None,
    ) -> list[Departure]:
        """Around a stop, or around a point when there is no stop."""
        where = {"stopId": stop_id} if stop_id else {"center": f"{near[0]},{near[1]}"}  # type: ignore[index]
        data = self._call("/v5/stoptimes", where | {"n": count, "radius": radius})
        if not isinstance(data, dict) or not isinstance(data.get("stopTimes"), list):
            raise Unavailable(self.name)

        deps: list[Departure] = []
        seen: set[str] = set()
        for item in data["stopTimes"]:
            if not isinstance(item, dict):
                continue
            try:
                place = item["place"]
                mode = item["mode"]
                if not isinstance(place, dict) or not isinstance(mode, str) or not isinstance(place.get("name"), str):
                    continue
                trip_to = item.get("tripTo")
                end = trip_to.get("name", "") if isinstance(trip_to, dict) else ""
                if isinstance(end, str) and end and _fold(end) == _fold(place["name"]):
                    continue   # it ends here, maybe on the other side of the road
                ride = item.get("tripId")
                if isinstance(ride, str) and ride:
                    if ride in seen:
                        continue   # the same bus at the next stop, still within the radius
                    seen.add(ride)

                when_str = place.get("scheduledDeparture") or place.get("departure")
                if not isinstance(when_str, str):
                    continue
                sched_utc = _parse_utc(when_str)
                when = local(sched_utc, place.get("tz") or "Europe/Rome")
                sid = place.get("stopId") if isinstance(place.get("stopId"), str) else ""
                if early.gone(ride, _line(item, sid), when):
                    continue

                is_cancelled = bool(item.get("cancelled") or item.get("tripCancelled") or place.get("cancelled"))
                live = _is_live(place, item)
                readings: tuple[Reading, ...] = ()
                if live or is_cancelled:
                    if live:
                        dep_str = place.get("departure") or when_str
                        dep_utc = _parse_utc(dep_str)
                        delay_val: int | None = believable(round((dep_utc - sched_utc).total_seconds() / 60))
                    else:
                        delay_val = None
                    readings = (Reading(self.name, delay=delay_val, cancelled=is_cancelled),)
                delay, low, cancelled, maybe_cancelled = combine(readings)

                deps.append(
                    Departure(
                        line=_line(item, sid),
                        mode=mode,
                        headsign=item.get("headsign") if isinstance(item.get("headsign"), str) else "",
                        when=when,
                        stop_id=sid,
                        train=_train(item, sid),
                        delay=delay,
                        cancelled=cancelled,
                        readings=readings,
                        low=low,
                        maybe_cancelled=maybe_cancelled,
                        track=_stop_track(place),
                    )
                )
            except (KeyError, TypeError, ValueError):
                continue
        deps.sort(key=lambda d: d.when)
        return deps
