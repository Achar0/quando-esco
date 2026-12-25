from concurrent.futures import ThreadPoolExecutor
import copy
from datetime import date, datetime, timedelta, timezone
import http.client
import io
import json
from pathlib import Path
import unittest
import urllib.error
from urllib.parse import parse_qs, urlsplit
from zoneinfo import ZoneInfo

from quando_esco.model import City, Leg, Place, Reading, Unavailable, local
from quando_esco.routes import MILAN, TRENORD, Routes, station_code, train_number
from quando_esco.web import get_json

ROME = ZoneInfo("Europe/Rome")
FIXTURES = Path(__file__).parent / "fixtures"


def load_fixture(name: str):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


class _FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class TestWeb(unittest.TestCase):
    def test_get_json_errors(self) -> None:
        cases = [
            ("empty", lambda req, timeout: _FakeResponse(b"")),
            ("html", lambda req, timeout: _FakeResponse(b"<html><body>oops</body></html>")),
            (
                "http_500",
                lambda req, timeout: (_ for _ in ()).throw(
                    urllib.error.HTTPError(req.full_url, 500, "Server Error", {}, None)
                ),
            ),
            ("timeout", lambda req, timeout: (_ for _ in ()).throw(TimeoutError("timed out"))),
        ]
        for label, opener in cases:
            with self.subTest(case=label):
                with self.assertRaises(Unavailable) as ctx:
                    get_json("https://example.invalid/api", "Transitous", opener=opener)
                self.assertEqual(str(ctx.exception), "Transitous")


class TestCut(unittest.TestCase):
    def test_every_request_has_our_name(self) -> None:
        asked = []
        get_json("http://x", "S", opener=lambda req, **k: asked.append(req.get_header("User-agent")) or _FakeResponse(b"{}"))
        self.assertEqual(asked, ["quando-esco/0.2"])      # Python's own is refused by ViaggiaTreno

    def test_an_answer_cut_in_the_middle_is_unavailable(self) -> None:
        class Cut(_FakeResponse):
            def read(self, *a):
                raise http.client.IncompleteRead(b"{")
        with self.assertRaises(Unavailable):
            get_json("http://x", "S", opener=lambda *a, **k: Cut(b""))


class TestLocalTime(unittest.TestCase):
    def test_local_across_spring_forward_and_autumn_fallback(self) -> None:
        # 2027-03-28: Europe/Rome jumps 02:00 CET (+01) -> 03:00 CEST (+02).
        # 01:30 local (00:30Z) to 03:30 local (01:30Z) is 1 real hour.
        before_spring = local(datetime(2027, 3, 28, 0, 30, tzinfo=timezone.utc), "Europe/Rome")
        after_spring = local(datetime(2027, 3, 28, 1, 30, tzinfo=timezone.utc), "Europe/Rome")
        self.assertEqual((before_spring.hour, before_spring.minute), (1, 30))
        self.assertEqual((after_spring.hour, after_spring.minute), (3, 30))
        self.assertIs(type(before_spring.tzinfo), timezone)
        self.assertIs(type(after_spring.tzinfo), timezone)
        self.assertEqual(after_spring - before_spring, timedelta(hours=1))

        # 2027-10-31: Europe/Rome falls back 03:00 CEST (+02) -> 02:00 CET (+01).
        # 02:30 CEST (00:30Z) to 02:30 CET (01:30Z) is 1 real hour even though wall clock matches.
        before_fall = local(datetime(2027, 10, 31, 0, 30, tzinfo=timezone.utc), ROME)
        after_fall = local(datetime(2027, 10, 31, 1, 30, tzinfo=timezone.utc), ROME)
        self.assertEqual((before_fall.hour, before_fall.minute), (2, 30))
        self.assertEqual((after_fall.hour, after_fall.minute), (2, 30))
        self.assertEqual(before_fall.utcoffset(), timedelta(hours=2))
        self.assertEqual(after_fall.utcoffset(), timedelta(hours=1))
        self.assertEqual(after_fall - before_fall, timedelta(hours=1))

    def test_unknown_tz_falls_back_to_rome(self) -> None:
        t = local(datetime(2026, 12, 24, 18, 0, tzinfo=timezone.utc), "Mars/Olympus_Mons")
        self.assertEqual(t.hour, 19)
        self.assertEqual(t.utcoffset(), timedelta(hours=1))


class TestRoutes(unittest.TestCase):
    def setUp(self) -> None:
        self.now = datetime(2026, 12, 24, 18, 0, tzinfo=ROME)

    def test_helpers(self) -> None:
        self.assertEqual(TRENORD, "it-Lombardia-Trenord_")
        self.assertEqual(train_number("S9 - 24996"), 24996)
        self.assertEqual(train_number("S3 - 883"), 883)
        self.assertEqual(train_number("9657"), 9657)
        self.assertIsNone(train_number(""))
        self.assertEqual(station_code("it-Lombardia-Trenord_S01066"), "S01066")
        self.assertEqual(station_code("it-trenitalia_08409"), "S08409")
        self.assertEqual(station_code("it-trenitalia_08409:station"), "S08409")
        self.assertEqual(station_code("it-trenitalia_05043"), "S05043")
        self.assertEqual(station_code("it-Lombardia-ATM_DUOMO M1"), "")

    # ---------- the days on which ATM stops early
    def rides(self, *trips):
        """trips: lists of (mode, line, feed, start in Rome). An answer of the route planner with one ride after the other."""
        def leg(mode, line, feed, start):
            at = datetime.fromisoformat(start).replace(tzinfo=ROME).astimezone(timezone.utc)
            iso = lambda t: t.strftime("%Y-%m-%dT%H:%M:%SZ")
            stop = lambda name: {"name": name, "lat": 45.46, "lon": 9.19, "stopId": f"{feed}{name}", "tz": "Europe/Rome"}
            return {"mode": mode, "routeShortName": line, "tripId": f"20261225_{feed}{line}{start}", "from": stop("A"), "to": stop("B"),
                    "startTime": iso(at), "scheduledStartTime": iso(at), "endTime": iso(at + timedelta(minutes=9)),
                    "scheduledEndTime": iso(at + timedelta(minutes=9))}
        return {"itineraries": [{"legs": [leg(*ride) for ride in trip]} for trip in trips]}

    def ask(self, *answers, last=False, now=None, when=datetime(2026, 12, 25, 21, 0, tzinfo=ROME)):
        """What is left of these answers, as (line, hour) of the first ride, and the questions that were asked."""
        answers, asked = list(answers), []

        def get(url, service, headers=None, timeout=15):
            asked.append(parse_qs(urlsplit(url).query))
            return answers.pop(0)
        routes, a, b = Routes("x", get=get, now=lambda: self.now), Place("A", 45.46, 9.19), Place("B", 45.45, 9.17)
        trips = [t for t in [routes.last(a, b, now)] if t] if last else routes.plan(a, b, when, False)
        return [(t.rides[0].line, f"{t.rides[0].start:%d %H:%M}") for t in trips], asked

    ATM, TRENORD = "it-Lombardia-ATM_", TRENORD

    def test_on_christmas_evening_only_the_trains_are_left(self) -> None:
        metro = [("SUBWAY", "4", self.ATM, "2026-12-25T21:16"), ("REGIONAL_RAIL", "S5", self.TRENORD, "2026-12-25T21:25")]
        train = [("REGIONAL_RAIL", "S9", self.TRENORD, "2026-12-25T21:40")]
        left, asked = self.ask(self.rides(metro, metro), self.rides(train))
        self.assertEqual(left, [("S9", "25 21:40")])
        self.assertNotIn("transitModes", asked[0])
        self.assertNotIn("SUBWAY", asked[1]["transitModes"][0])
        self.assertIn("REGIONAL_RAIL", asked[1]["transitModes"][0])
        self.assertEqual(asked[1]["maxPreTransitTime"], ["1800"])        # the stations are further than the metro was

    def test_asked_once_when_something_is_left(self) -> None:
        left, asked = self.ask(self.rides([("SUBWAY", "1", self.ATM, "2026-12-25T18:00")], [("SUBWAY", "4", self.ATM, "2026-12-25T20:05")]))
        self.assertEqual((left, len(asked)), ([("1", "25 18:00")], 1))
        left, asked = self.ask(self.rides([("SUBWAY", "4", self.ATM, "2026-12-25T20:05")]), self.rides())
        self.assertEqual((left, len(asked)), ([], 2))                     # and never a third time

    def test_which_rides_are_not_there(self) -> None:
        for there, mode, line, start in [
            (True, "SUBWAY", "4", "2026-12-25T19:34"), (False, "SUBWAY", "4", "2026-12-25T20:00"), (False, "SUBWAY", "5", "2026-12-26T00:23"),
            (True, "SUBWAY", "1", "2026-12-25T00:20"), (False, "BUS", "NM1", "2026-12-25T00:49"), (False, "BUS", "N25", "2026-12-26T01:10"),
            (False, "BUS", "90", "2026-12-25T03:00"), (False, "SUBWAY", "2", "2026-12-25T06:10"), (True, "SUBWAY", "2", "2026-12-25T07:01"),
            (True, "SUBWAY", "3", "2026-12-26T05:40"), (True, "SUBWAY", "4", "2026-12-24T23:50"), (True, "SUBWAY", "4", "2026-12-26T21:00"),
            (False, "TRAM", "9", "2027-05-01T20:10"), (True, "TRAM", "9", "2027-05-01T19:20"), (False, "BUS", "NM4", "2027-05-02T02:00"),
            (True, "TRAM", "9", "2027-05-02T20:10"),
        ]:
            with self.subTest(line=line, start=start):
                left, _ = self.ask(self.rides([(mode, line, self.ATM, start)]), self.rides())
                self.assertEqual(bool(left), there)
        left, asked = self.ask(self.rides([("BUS", "Z301", "it-Lombardia-Movibus_", "2026-12-25T21:00")]))      # somebody else's bus
        self.assertEqual((len(left), len(asked)), (1, 1))

    def test_last_ride_home_at_christmas(self) -> None:
        night = self.rides([("SUBWAY", "4", self.ATM, "2026-12-26T00:26")])
        train = self.rides([("REGIONAL_RAIL", "S9", self.TRENORD, "2026-12-25T22:10")])
        early = self.rides([("SUBWAY", "4", self.ATM, "2026-12-25T19:12")], [("SUBWAY", "4", self.ATM, "2026-12-25T19:27")])
        noon = datetime(2026, 12, 25, 12, 0, tzinfo=ROME)
        self.assertEqual(self.ask(night, train, last=True, now=noon)[0], [("S9", "25 22:10")])
        left, asked = self.ask(night, self.rides(), early, last=True, now=noon)
        self.assertEqual(left, [("4", "25 19:27")])
        self.assertEqual(asked[2]["time"], ["2026-12-25T19:00:00Z"])      # there by 20:00 in Rome
        left, asked = self.ask(night, self.rides(), last=True, now=noon.replace(hour=21))
        self.assertEqual((left, len(asked)), ([], 2))                     # the metro is over: no need to ask for it
        self.assertEqual(self.ask(self.rides(), last=True, now=noon - timedelta(days=1))[0], [])      # an ordinary night: asked once

    def test_whether_a_timetable_goes_that_far(self) -> None:
        def ride(feed, start):
            at = datetime.fromisoformat(start).replace(tzinfo=ROME).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            return {"tripId": f"20270101_{feed}x", "place": {"name": "A", "tz": "Europe/Rome", "departure": at, "scheduledDeparture": at}}
        asked = []

        def runs(*rides):
            def get(url, service, headers=None, timeout=15):
                asked.append(parse_qs(urlsplit(url).query))
                return {"stopTimes": list(rides)}
            return Routes("x", get=get, now=lambda: self.now).runs(f"{self.ATM}DUOMO M1", date(2027, 1, 1))
        self.assertTrue(runs(ride(self.TRENORD, "2027-01-01T09:05"), ride(self.ATM, "2027-01-01T09:10")))
        self.assertEqual((asked[0]["time"], asked[0]["stopId"]), (["2027-01-01T08:00:00Z"], [f"{self.ATM}DUOMO M1"]))
        self.assertFalse(runs())
        self.assertFalse(runs(ride(self.TRENORD, "2027-01-01T09:05")))         # the trains of the station next to it have their own
        self.assertFalse(runs(ride(self.ATM, "2027-01-03T23:17")))             # the first one it knows is days later
        self.assertTrue(runs({"tripId": None, "place": None}, ride(self.ATM, "2027-01-01T18:00")))
        with self.assertRaises(Unavailable):
            Routes("x", get=lambda *a, **k: [], now=lambda: self.now).runs("s", date(2027, 1, 1))

    def test_departures_at_christmas(self) -> None:
        def stop(line, mode, feed, start):
            at = datetime.fromisoformat(start).replace(tzinfo=ROME).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            return {"mode": mode, "routeShortName": line, "tripId": f"{feed}{line}{start}", "headsign": "X",
                    "place": {"name": "A", "stopId": f"{feed}A", "tz": "Europe/Rome", "departure": at, "scheduledDeparture": at}}
        data = {"stopTimes": [stop("4", "SUBWAY", self.ATM, "2026-12-25T19:30"), stop("4", "SUBWAY", self.ATM, "2026-12-25T21:16"),
                              stop("S9", "REGIONAL_RAIL", self.TRENORD, "2026-12-25T21:40")]}
        found = Routes("x", get=lambda *a, **k: data, now=lambda: self.now).departures("s", 250, 10)
        self.assertEqual([(d.line, f"{d.when:%H:%M}") for d in found], [("4", "19:30"), ("S9", "21:40")])

    def test_find_isola_fixture(self) -> None:
        data = load_fixture("geocode.json")
        calls = []

        def fake_get(url, service, headers=None, timeout=15):
            calls.append((url, service, headers))
            return data

        routes = Routes("me@example.invalid", get=fake_get, now=lambda: self.now)
        self.assertEqual(routes.name, "Transitous")
        places = routes.find("Isola")

        self.assertEqual(places[0].name, "ISOLA")
        self.assertEqual(places[0].stop_id, "it-Lombardia-ATM_ISOLA")
        self.assertEqual(places[0].area, "Milano")
        self.assertEqual([p.name for p in places][:1], ["ISOLA"])
        self.assertTrue(routes.is_clear("isola", places))
        self.assertEqual(calls[0][2]["User-Agent"], "quando-esco/0.2 (me@example.invalid)")

    def test_find_roma_from_milan_gives_city_first_and_clear(self) -> None:
        data = load_fixture("geocode_roma.json")
        routes = Routes("me@example.invalid", get=lambda *a, **k: data, now=lambda: self.now)
        places = routes.find("Roma", near=MILAN)
        self.assertEqual(places[0].name, "Roma")
        self.assertEqual(places[0].area, "Lazio, Italia")
        self.assertAlmostEqual(places[0].lat, 41.8933, places=3)
        self.assertTrue(routes.is_clear("Roma", places))

    def test_near_stop_wins_over_far_city_with_same_name(self) -> None:
        data = [
            {
                "type": "STOP",
                "name": "ISOLA",
                "id": "it-Lombardia-ATM_ISOLA",
                "lat": 45.4876,
                "lon": 9.1913,
                "areas": [
                    {"name": "Italia", "adminLevel": 2.0},
                    {"name": "Lombardia", "adminLevel": 4.0},
                    {"name": "Milano", "adminLevel": 8.0, "default": True},
                ],
            },
            {
                "type": "PLACE",
                "category": "place_8",
                "name": "Isola",
                "id": "node/999",
                "lat": 39.04,
                "lon": 17.12,
                "areas": [
                    {"name": "Italia", "adminLevel": 2.0},
                    {"name": "Calabria", "adminLevel": 4.0},
                    {"name": "Isola", "adminLevel": 8.0, "default": True},
                ],
            },
        ]
        routes = Routes("me@example.invalid", get=lambda *a, **k: data, now=lambda: self.now)
        places = routes.find("Isola", near=MILAN)
        self.assertEqual(places[0].stop_id, "it-Lombardia-ATM_ISOLA")
        self.assertEqual(places[0].area, "Milano")
        self.assertTrue(routes.is_clear("Isola", places))

    def look(self, text, *rows):
        """rows: (type, name, town, km north of Duomo, region). Returns the names kept and whether the first is clear."""
        data = [{"type": kind, "name": name, "id": f"id{i}", "lat": 45.4642 + km / 111, "lon": 9.19,
                 "areas": [{"name": "Italia", "adminLevel": 2.0}, {"name": region, "adminLevel": 4.0},
                           {"name": town, "adminLevel": 8.0, "default": True}, {"name": "Municipio 1", "adminLevel": 10.0}]}
                for i, (kind, name, town, km, region) in enumerate(rows)]
        routes = Routes("me@example.invalid", get=lambda *a, **k: data, now=lambda: self.now)
        found = routes.find(text, near=MILAN)
        return [f"{p.name}, {p.area}" for p in found], routes.is_clear(text, found)

    def test_find(self) -> None:
        lo = "Lombardia"
        cases = [
            ("the exact name wins over a shop, far places are out when near ones match", "Navigli",
             [("PLACE", "Navigli", "Torino", 126, "Piemonte"), ("PLACE", "Bar Navigli", "Milano", 3, lo), ("PLACE", "Navigli", "Milano", 0, lo)],
             ["Navigli, Milano", "Bar Navigli, Milano"], True),
            ("far matching place found when nothing near matches", "Napoli Centrale",
             [("PLACE", "Bar Sport", "Milano", 1, lo), ("STOP", "Napoli Centrale", "Napoli", 650, "Campania")],
             ["Napoli Centrale, Napoli, Italia"], True),
            ("two towns with that name: ask", "Piazza Dante",
             [("PLACE", "Piazza Dante", "Milano", 0, lo), ("PLACE", "Piazza Dante", "Monza", 15, lo)],
             ["Piazza Dante, Milano", "Piazza Dante, Monza"], False),
            ("unless the town is written", "Piazza Dante Monza",
             [("PLACE", "Piazza Dante", "Milano", 0, lo), ("PLACE", "Piazza Dante", "Monza", 15, lo)],
             ["Piazza Dante, Monza"], True),
            ("a station, its metro stop and the area are one place", "Centrale",
             [("STOP", "Milano Centrale", "Milano", 2, lo), ("STOP", "CENTRALE FS", "Milano", 2.3, lo), ("PLACE", "Centrale", "Milano", 2.2, lo),
              ("PLACE", "Cinema Centrale", "Milano", 0, lo)],
             ["Milano Centrale, Milano", "Cinema Centrale, Milano"], True),
            ("all the words, in any order", "Politecnico Leonardo",
             [("STOP", "p.za leonardo da vinci (politecnico)", "Milano", 0, lo), ("STOP", "Milano Bovisa Politecnico", "Milano", 6, lo)],
             ["p.za leonardo da vinci (politecnico), Milano"], True),
            ("two stations fit: ask", "Politecnico",
             [("STOP", "p.za leonardo da vinci (politecnico)", "Milano", 0, lo), ("STOP", "Milano Bovisa Politecnico", "Milano", 6, lo)],
             ["p.za leonardo da vinci (politecnico), Milano", "Milano Bovisa Politecnico, Milano"], False),
            ("something else entirely among many: ask", "Boh",
             [("PLACE", "Bohème", "Milano", 0, lo), ("PLACE", "Bohemien", "Milano", 5, lo)], ["Bohème, Milano", "Bohemien, Milano"], False),
            ("nothing", "Atlantide", [], [], False),
        ]
        for why, text, rows, names, clear in cases:
            with self.subTest(why):
                self.assertEqual(self.look(text, *rows), (names, clear))

    def test_cities_paris_fixture_and_rules(self) -> None:
        data = copy.deepcopy(load_fixture("cities_paris.json"))
        # Inject a small village first, a nearby duplicate within 30 km of Paris FR, a non-matching name, and an invalid tz.
        data = [
            {
                "type": "PLACE",
                "category": "village",
                "name": "Paris Village",
                "lat": 50.0,
                "lon": 5.0,
                "tz": "Europe/Brussels",
                "areas": [{"name": "Belgio", "adminLevel": 2.0}, {"name": "Vallonia", "adminLevel": 4.0}],
            },
            data[0],  # Paris, France (place_6)
            {
                "type": "PLACE",
                "category": "city",
                "name": "Paris",
                "lat": 48.86,
                "lon": 2.35,
                "tz": "Europe/Paris",
                "areas": [{"name": "Francia", "adminLevel": 2.0}],
            },
            {
                "type": "PLACE",
                "category": "city",
                "name": "Paris",
                "lat": 10.0,
                "lon": 10.0,
                "tz": "Invalid/Timezone",
                "areas": [],
            },
            {
                "type": "PLACE",
                "category": "city",
                "name": "Pariser Platz",
                "lat": 52.5,
                "lon": 13.3,
                "tz": "Europe/Berlin",
                "areas": [],
            },
            *data[1:],
        ]
        routes = Routes("me@example.invalid", get=lambda *a, **k: data, now=lambda: self.now)
        cities = routes.cities("Paris")
        self.assertEqual(len(cities), 1)        # the only big one with that name: no need to ask
        self.assertEqual(cities[0].name, "Paris")
        self.assertEqual(cities[0].tz, "Europe/Paris")
        self.assertEqual(cities[0].area, "Isola di Francia, Francia")

        # Without it they are asked, bigger ones first, and what looks the same is told apart by its area
        small = [item for item in data if item["category"] not in ("place_6", "city")]
        routes = Routes("me@example.invalid", get=lambda *a, **k: small, now=lambda: self.now)
        cities = routes.cities("Paris")
        self.assertEqual(len(cities), 5)
        self.assertEqual(len({c.area for c in cities}), 5)
        self.assertNotIn("Paris Village", [c.name for c in cities])
        self.assertTrue(all(c.tz for c in cities))

        # The region can be added, a word that is nowhere can't
        self.assertEqual([c.tz for c in routes.cities("Paris Texas")], ["America/Chicago"])
        self.assertEqual(routes.cities("Paris Narnia"), [])
        self.assertEqual(routes.cities("Texas"), [])

    def test_the_big_city_wins_over_far_villages(self) -> None:
        def city(kind, lat, lon, *areas):
            return {"type": "PLACE", "category": kind, "name": "Pavia", "lat": lat, "lon": lon, "tz": "Europe/Rome",
                    "areas": [{"name": name, "adminLevel": level} for name, level in areas]}
        data = [city("place_capital_8", 38.9, -8.0, ("Portogallo", 2), ("Évora", 4)), city("place_6", 45.19, 9.16, ("Italia", 2), ("Lombardia", 4))]
        routes = Routes("me@example.invalid", get=lambda *a, **k: data, now=lambda: self.now)
        found = routes.find("Pavia")
        self.assertEqual(found, [Place("Pavia", 45.19, 9.16, "Lombardia, Italia")])
        self.assertTrue(routes.is_clear("Pavia", found))

    def test_city_at_reverse_roma_fixture(self) -> None:
        data = copy.deepcopy(load_fixture("reverse_roma.json"))
        # Prepend an item with an unloadable timezone -> skipped.
        bad = copy.deepcopy(data[0])
        bad["tz"] = "Bad/Zone"
        routes = Routes("me@example.invalid", get=lambda *a, **k: [bad, *data], now=lambda: self.now)
        city = routes.city_at(41.9008772, 12.5019675)
        self.assertEqual(city, City(name="Roma", lat=41.9, lon=12.5, tz="Europe/Rome", area="Lazio, Italia"))

    def test_area_at(self) -> None:
        """The province, for the strikes: always in Italian, whatever the owner's language."""
        asked = []

        def routes(answer):
            return Routes("me@example.invalid", get=lambda url, *a, **k: asked.append(url) or answer, now=lambda: self.now)
        data = load_fixture("reverse_roma.json")
        self.assertEqual(routes(data).area_at(41.9, 12.5), ("Lazio", "Roma Capitale"))
        self.assertIn("language=it", asked[0])
        self.assertEqual(routes([data[0] | {"country": "FR"}]).area_at(48.85, 2.35), ("", ""))
        self.assertIsNone(routes([]).area_at(40.0, 10.0))
        with self.assertRaises(Unavailable):
            routes({"error": "x"}).area_at(41.9, 12.5)

    def test_plan_fixture(self) -> None:
        data = load_fixture("plan.json")
        urls = []

        def fake_get(url, service, headers=None, timeout=15):
            urls.append(url)
            return data

        routes = Routes("me@example.invalid", get=fake_get, now=lambda: self.now)
        duomo = Place("Duomo", 45.4642, 9.19)
        bovisa = Place("Bovisa", 45.5027, 9.1593)
        when = datetime(2026, 12, 24, 20, 50, tzinfo=ROME)

        trips = routes.plan(duomo, bovisa, when, arrive=True)

        self.assertEqual(len(trips), 3)
        first = trips[0]
        self.assertEqual(first.leave, datetime(2026, 12, 24, 20, 23, tzinfo=ROME))
        self.assertEqual(first.arrive, datetime(2026, 12, 24, 20, 43, tzinfo=ROME))
        self.assertEqual(first.legs[0].origin, "Duomo")
        self.assertEqual(first.legs[-1].dest, "Bovisa")
        self.assertEqual(len(first.rides), 2)
        self.assertEqual(first.rides[1].line, "S3")
        self.assertEqual(first.rides[1].train, 883)
        self.assertEqual(station_code(first.rides[1].origin_id), "S01066")
        self.assertIsNone(first.rides[1].delay)

        self.assertIn("arriveBy=true", urls[0])
        self.assertIn("time=2026-12-24T19%3A50%3A00Z", urls[0])

        routes.plan(duomo, bovisa, when, arrive=False, rail_only=True)
        self.assertIn("transitModes=SUBWAY%2CTRAM%2CREGIONAL_RAIL%2CSUBURBAN", urls[1])

    def test_plan_bologna_roma_trenitalia_lines_track_and_reading(self) -> None:
        data = load_fixture("plan_bologna_roma.json")
        routes = Routes("me@example.invalid", get=lambda *a, **k: data, now=lambda: self.now)
        trips = routes.plan(Place("Bologna", 44.5058, 11.343), Place("Roma", 41.9009, 12.502), self.now, arrive=False)
        self.assertEqual(len(trips), 4)

        fr = trips[0].rides[0]
        self.assertEqual(fr.line, "FR 9657")
        self.assertEqual(fr.train, 9657)
        self.assertEqual(station_code(fr.origin_id), "S05043")
        self.assertEqual(station_code(fr.dest_id), "S08409")
        self.assertEqual(fr.track, "18")
        # Scheduled departure 18:37Z -> 19:37+01:00; live startTime 18:47Z -> +10 min.
        self.assertEqual((fr.start.hour, fr.start.minute), (19, 37))
        self.assertEqual(fr.delay, 10)
        self.assertEqual(fr.readings, (Reading("Transitous", 10, False),))

        # Regional train in itinerary 3: REG 4113, NO_RT_DATA -> no reading.
        reg = trips[3].rides[1]
        self.assertEqual(reg.line, "REG 4113")
        self.assertEqual(reg.train, 4113)
        self.assertEqual(reg.readings, ())
        self.assertIsNone(reg.delay)

    def test_plan_roma_bus_boarding_liveness_and_alerts_cleaned(self) -> None:
        data = copy.deepcopy(load_fixture("plan_roma_bus.json"))
        # Inject HTML tags, entities, extra whitespace, >140 chars, and non-overlapping period on itinerary 0 leg 1.
        long_tail = "x" * 150
        data["itineraries"][0]["legs"][1]["alerts"] = [
            {
                "impactPeriod": [{"start": "2028-01-01T00:00:00Z", "end": "2028-01-02T00:00:00Z"}],
                "headerText": "Future alert that must be excluded",
            },
            {
                "headerText": "  <b>PIAZZA &amp; VENEZIA</b>:<br>cantieri   metro C  ",
            },
            {
                "headerText": "<b>PIAZZA &amp; VENEZIA</b>: cantieri metro C",  # duplicate after cleaning
            },
            {
                "impactPeriod": [{"start": "2026-01-01T00:00:00Z", "end": "2027-01-01T00:00:00Z"}],
                "headerText": f"<p>Deviazione linea 70 {long_tail}</p>",
            },
            {
                "headerText": "Third overlapping alert dropped by max-2 cap",
            },
        ]
        routes = Routes("me@example.invalid", get=lambda *a, **k: data, now=lambda: self.now)
        trips = routes.plan(Place("Termini", 41.9009, 12.502), Place("Vaticano", 41.9022, 12.4539), self.now, arrive=False)

        # Itinerary 0 leg 1 boards at TERMINI with NO_RT_DATA -> no reading despite leg["realTime"] == True.
        bus70 = trips[0].rides[0]
        self.assertEqual(bus70.readings, ())
        self.assertIsNone(bus70.delay)
        self.assertEqual(len(bus70.alerts), 2)
        self.assertEqual(bus70.alerts[0], "PIAZZA & VENEZIA: cantieri metro C")
        self.assertLessEqual(len(bus70.alerts[1]), 140)
        self.assertTrue(bus70.alerts[1].endswith("…"))

        # Itinerary 0 leg 3 boards at C.SO VITTORIO EMANUELE with PROPAGATED -> live reading (delay 0), duplicate alert collapsed.
        bus46 = trips[0].rides[1]
        self.assertEqual(bus46.readings, (Reading("Transitous", 0, False),))
        self.assertEqual(bus46.alerts, ("PIAZZA VENEZIA: CANTIERI STAZIONE METRO C", "PIAZZA VENEZIA: MODIFICA PERCORSO"))

        # Itinerary 3 leg 3 in unmodified fixture has a 2026-12-27 alert filtered out by period.
        bus982 = trips[3].rides[1]
        self.assertEqual(len(bus982.alerts), 2)
        self.assertTrue(all("mercato" not in a for a in bus982.alerts))

    def test_cross_timezone_leg_and_cancelled_without_live_delay(self) -> None:
        payload = {
            "itineraries": [
                {
                    "legs": [
                        {
                            "mode": "AIRPLANE",
                            "routeShortName": "",
                            "routeLongName": "Alitalia Express International Service",
                            "scheduledStartTime": "2026-12-24T12:00:00Z",
                            "scheduledEndTime": "2026-12-24T14:30:00Z",
                            "startTime": "2026-12-24T12:00:00Z",
                            "endTime": "2026-12-24T14:30:00Z",
                            "realTime": False,
                            "cancelled": True,
                            "from": {"name": "Fiumicino", "stopId": "fco", "lat": 41.8, "lon": 12.25, "tz": "Europe/Rome"},
                            "to": {"name": "Heathrow", "stopId": "lhr", "lat": 51.47, "lon": -0.45, "tz": "Europe/London"},
                        }
                    ]
                }
            ]
        }
        routes = Routes("me@example.invalid", get=lambda *a, **k: payload, now=lambda: self.now)
        leg = routes.plan(Place("FCO", 41.8, 12.25), Place("LHR", 51.47, -0.45), self.now, arrive=False)[0].legs[0]

        # Local clock kept at each end: 13:00+01:00 in Rome, 14:30+00:00 in London; duration is 2h30m.
        self.assertEqual((leg.start.hour, leg.start.minute, leg.start.utcoffset()), (13, 0, timedelta(hours=1)))
        self.assertEqual((leg.end.hour, leg.end.minute, leg.end.utcoffset()), (14, 30, timedelta(0)))
        self.assertEqual(leg.end - leg.start, timedelta(hours=2, minutes=30))
        self.assertEqual(leg.line, "Alitalia Express Internat")
        # Cancelled and not live -> Reading has delay=None, cancelled=True.
        self.assertEqual(leg.readings, (Reading("Transitous", None, True),))
        self.assertIsNone(leg.delay)
        self.assertTrue(leg.cancelled)

    def test_check_trip_live_fixture_window_and_cache(self) -> None:
        trip_data = load_fixture("trip_live.json")
        calls = 0

        def fake_get(url, service, headers=None, timeout=15):
            nonlocal calls
            calls += 1
            return trip_data

        # Boarding at PLEBISCITO: scheduled 18:51Z, predicted departure 18:41Z (-10 min), PROPAGATED.
        sched_plebiscito = local(datetime(2026, 12, 24, 18, 51, tzinfo=timezone.utc), "Europe/Rome")
        leg_far = Leg(
            "BUS", "70", sched_plebiscito, sched_plebiscito + timedelta(minutes=20),
            "PLEBISCITO", "CLODIO",
            origin_id="it-Lazio-Rome_20153",
            trip_id="20261224_19:35_it-Lazio-Rome_0#5194-17",
        )

        # More than 30 min before start and no existing Transitous reading -> no request.
        early_now = sched_plebiscito - timedelta(minutes=45)
        routes_early = Routes("me@example.invalid", get=fake_get, now=lambda: early_now)
        self.assertIsNone(routes_early.check(leg_far))
        self.assertEqual(calls, 0)

        # Within [-30 min, +5 min] window -> queries /v5/trip and finds -10 min reading.
        near_now = sched_plebiscito - timedelta(minutes=15)
        routes = Routes("me@example.invalid", get=fake_get, now=lambda: near_now)
        res = routes.check(leg_far)
        self.assertEqual(res, {"reading": Reading("Transitous", -10, False)})
        self.assertEqual(calls, 1)

        # Second check on same trip_id (e.g. NO_RT_DATA stop TERMINI at 18:38Z with existing reading) reuses 60s cache.
        sched_termini = local(datetime(2026, 12, 24, 18, 38, tzinfo=timezone.utc), "Europe/Rome")
        leg_termini = Leg(
            "BUS", "70", sched_termini, sched_plebiscito,
            "TERMINI", "PLEBISCITO",
            origin_id="it-Lazio-Rome_78886",
            trip_id="20261224_19:35_it-Lazio-Rome_0#5194-17",
            readings=(Reading("Transitous", 0, False),),
        )
        self.assertIsNone(routes.check(leg_termini))
        self.assertEqual(calls, 1)

        # Cache capped at 50 entries.
        for i in range(55):
            l_i = Leg(
                "BUS", "70", sched_plebiscito, sched_plebiscito + timedelta(minutes=5),
                "PLEBISCITO", "CLODIO",
                origin_id="it-Lazio-Rome_20153",
                trip_id=f"trip-{i}",
            )
            routes.check(l_i)
        self.assertLessEqual(len(routes._trip_cache), 50)

    def test_departures_fixture(self) -> None:
        data = load_fixture("stoptimes.json")
        routes = Routes("me@example.invalid", get=lambda *a, **k: data, now=lambda: self.now)

        deps = routes.departures("it-Lombardia-Trenord_S01066", radius=300, count=20)
        self.assertEqual(len(deps), len(data["stopTimes"]))
        self.assertEqual([d.when for d in deps], sorted(d.when for d in deps))
        self.assertTrue(all(d.delay is None for d in deps))

        rail = [d for d in deps if d.mode == "REGIONAL_RAIL"]
        buses = [d for d in deps if d.mode == "BUS"]
        self.assertEqual(len(rail), 1)
        self.assertEqual(rail[0].train, 871)
        self.assertTrue(all(b.train is None for b in buses))

    def test_departures_live_track_and_skip_repeats(self) -> None:
        def ride(line, trip, name, end, minute, *, live=False, dep_min=None, track=""):
            place = {
                "name": name,
                "stopId": f"it-Lombardia-ATM_{minute}",
                "scheduledDeparture": f"2026-12-24T19:{minute}:00Z",
                "departure": f"2026-12-24T19:{dep_min or minute}:00Z",
                "tz": "America/New_York",
            }
            if track:
                place["track"] = track
            if live:
                place["departureTimestampReason"] = "PREDICTED"
            return {
                "mode": "BUS",
                "routeShortName": line,
                "headsign": end,
                "tripId": trip,
                "tripShortName": "4711",
                "place": place,
                "tripTo": {"name": end},
            }

        answer = {
            "stopTimes": [
                ride("95", "a", "duomo m1", "DUOMO M1", 10),
                ride("47", "b", "duomo m1", "romolo m2", 11, live=True, dep_min=16, track="B"),
                ride("47", "b", "via torino", "romolo m2", 13),
                ride("47", "c", "duomo m1", "romolo m2", 25),
            ]
        }
        found = Routes("t", get=lambda *a, **k: answer, now=lambda: datetime(2026, 12, 24, 20, tzinfo=ROME)).departures("x", 250, 9)
        self.assertEqual([(d.line, d.when.hour, d.when.minute) for d in found], [("47", 14, 11), ("47", 14, 25)])
        self.assertEqual([d.train for d in found], [None, None])
        self.assertEqual(found[0].delay, 5)
        self.assertEqual(found[0].readings, (Reading("Transitous", 5, False),))
        self.assertEqual(found[0].track, "B")

    def test_a_leg_knows_where_it_starts(self) -> None:
        data = json.loads((Path(__file__).parent / "fixtures" / "plan.json").read_text())
        place = Place("Duomo", 45.4642, 9.19)
        now = datetime(2026, 12, 24, 20, tzinfo=ROME)
        ride = Routes("t", get=lambda *a, **k: data, now=lambda: now).plan(place, place, now, True)[0].rides[0]
        self.assertEqual(tuple(round(x, 3) for x in ride.at), (45.465, 9.19))

    def test_last_trip_uses_now_timezone(self) -> None:
        tokyo = ZoneInfo("Asia/Tokyo")  # UTC+9

        def make_itinerary(dep_utc: str, arr_utc: str):
            return {
                "legs": [
                    {
                        "mode": "SUBWAY",
                        "scheduledStartTime": dep_utc,
                        "scheduledEndTime": arr_utc,
                        "routeShortName": "G",
                        "tripShortName": "",
                        "headsign": "Shibuya",
                        "from": {"name": "START", "stopId": "s1", "lat": 35.68, "lon": 139.76, "tz": "Asia/Tokyo"},
                        "to": {"name": "END", "stopId": "s2", "tz": "Asia/Tokyo"},
                    }
                ]
            }

        # Cutoff for 23:00 JST on Dec 24 is 03:00 JST on Dec 25 == 2026-12-24T18:00:00Z.
        payload = {
            "itineraries": [
                make_itinerary("2026-12-24T15:10:00Z", "2026-12-24T15:30:00Z"),  # 00:10 JST
                make_itinerary("2026-12-24T15:45:00Z", "2026-12-24T16:05:00Z"),  # 00:45 JST
            ]
        }
        urls: list[str] = []
        routes = Routes("me@example.invalid", get=lambda u, *a, **k: urls.append(u) or payload, now=lambda: self.now)
        a = Place("Ginza", 35.67, 139.76)
        b = Place("Shibuya", 35.65, 139.70)

        best = routes.last(a, b, datetime(2026, 12, 24, 23, 0, tzinfo=tokyo))
        self.assertIsNotNone(best)
        self.assertEqual((best.leave.hour, best.leave.minute), (0, 45))
        self.assertIn("time=2026-12-24T18%3A00%3A00Z", urls[0])

        none_left = routes.last(a, b, datetime(2026, 12, 25, 1, 0, tzinfo=tokyo))
        self.assertIsNone(none_left)

    def test_malformed_roots_and_items_for_plan_stoptimes_geocode_trip(self) -> None:
        a = Place("A", 45.46, 9.19)
        b = Place("B", 45.50, 9.16)

        # Malformed roots -> Unavailable("Transitous")
        for bad_root in ([], {}, {"itineraries": "not-a-list"}, "html"):
            r = Routes("t", get=lambda *x, d=bad_root, **k: d, now=lambda: self.now)
            with self.assertRaises(Unavailable):
                r.plan(a, b, self.now, arrive=False)

        for bad_st in ([], {}, {"stopTimes": None}):
            r = Routes("t", get=lambda *x, d=bad_st, **k: d, now=lambda: self.now)
            with self.assertRaises(Unavailable):
                r.departures("s1", 200, 5)

        for bad_geo in ({}, "bad", None):
            r = Routes("t", get=lambda *x, d=bad_geo, **k: d, now=lambda: self.now)
            with self.assertRaises(Unavailable):
                r.find("Isola")
            with self.assertRaises(Unavailable):
                r.cities("Roma")
            with self.assertRaises(Unavailable):
                r.city_at(45.46, 9.19)

        for bad_trip in ([], {}, {"legs": "bad"}):
            r = Routes("t", get=lambda *x, d=bad_trip, **k: d, now=lambda: self.now)
            leg = Leg("BUS", "70", self.now, self.now + timedelta(minutes=10), "A", "B", origin_id="s1", trip_id="t1")
            with self.assertRaises(Unavailable):
                r.check(leg)

        # Broken items inside lists are skipped while valid ones survive.
        good_plan = load_fixture("plan.json")
        mixed_plan = {
            "itineraries": [
                "not-a-dict",
                {"legs": [{"mode": "BUS"}]},  # missing from/to/dates
                {"legs": [{"mode": "BUS", "scheduledStartTime": "bad-date", "scheduledEndTime": "bad",
                           "from": {"name": "A", "lat": 1, "lon": 2}, "to": {"name": "B"}}]},
                good_plan["itineraries"][0],
            ]
        }
        r_plan = Routes("t", get=lambda *x, **k: mixed_plan, now=lambda: self.now)
        self.assertEqual(len(r_plan.plan(a, b, self.now, arrive=True)), 1)

        good_st = load_fixture("stoptimes.json")
        mixed_st = {"stopTimes": ["bad", {"mode": "BUS"}, {"mode": "BUS", "place": {"name": "X", "departure": "bad"}}, good_st["stopTimes"][0]]}
        r_st = Routes("t", get=lambda *x, **k: mixed_st, now=lambda: self.now)
        self.assertEqual(len(r_st.departures("s1", 200, 5)), 1)

        good_geo = load_fixture("geocode.json")
        mixed_geo = ["bad", {"name": "NoCoords"}, {"name": "BadCoords", "lat": True, "lon": "x"}, good_geo[0]]
        r_geo = Routes("t", get=lambda *x, **k: mixed_geo, now=lambda: self.now)
        self.assertEqual(len(r_geo.find("Isola")), 1)

    def test_daily_limit_thread_safe(self) -> None:
        clock = [datetime(2026, 12, 24, 18, 0, tzinfo=ROME)]
        lock = __import__("threading").Lock()
        calls = 0

        def fake_get(url, service, headers=None, timeout=15):
            nonlocal calls
            with lock:
                calls += 1
            return []

        routes = Routes("me@example.invalid", get=fake_get, now=lambda: clock[0], daily_limit=40)
        with ThreadPoolExecutor(max_workers=4) as pool:
            outcomes = list(pool.map(lambda _: self._try_find(routes), range(60)))
        self.assertEqual(outcomes.count(True), 40)
        self.assertEqual(outcomes.count(False), 20)
        self.assertEqual(calls, 40)

        # Next day resets the counter.
        clock[0] = clock[0] + timedelta(days=1)
        routes.find("Isola")
        self.assertEqual(calls, 41)

    @staticmethod
    def _try_find(routes: Routes) -> bool:
        try:
            routes.find("Isola")
            return True
        except Unavailable:
            return False


if __name__ == "__main__":
    unittest.main()
