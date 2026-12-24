import http.client
import io
import json
import unittest
import urllib.error
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from quando_esco.model import Place, Unavailable
from quando_esco.routes import Routes, station_code, train_number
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
        self.assertEqual(asked, ["quando-esco/0.1"])      # Python's own is refused by ViaggiaTreno

    def test_an_answer_cut_in_the_middle_is_unavailable(self) -> None:
        class Cut(_FakeResponse):
            def read(self, *a):
                raise http.client.IncompleteRead(b"{")
        with self.assertRaises(Unavailable):
            get_json("http://x", "S", opener=lambda *a, **k: Cut(b""))


class TestRoutes(unittest.TestCase):
    def setUp(self) -> None:
        self.now = datetime(2026, 12, 24, 18, 0, tzinfo=ROME)

    def test_helpers(self) -> None:
        self.assertEqual(train_number("S9 - 24996"), 24996)
        self.assertEqual(train_number("S3 - 883"), 883)
        self.assertIsNone(train_number(""))
        self.assertEqual(station_code("it-Lombardia-Trenord_S01066"), "S01066")
        self.assertEqual(station_code("it-Lombardia-ATM_DUOMO M1"), "")

    def test_find_isola_fixture(self) -> None:
        data = load_fixture("geocode.json")
        calls = []

        def fake_get(url, service, headers=None, timeout=15):
            calls.append((url, service, headers))
            return data

        routes = Routes("me@example.invalid", get=fake_get, now=lambda: self.now)
        places = routes.find("Isola")

        self.assertEqual(places[0].name, "ISOLA")
        self.assertEqual(places[0].stop_id, "it-Lombardia-ATM_ISOLA")
        self.assertEqual(places[0].area, "Milano")
        self.assertEqual([p.name for p in places][:1], ["ISOLA"])
        self.assertTrue(routes.is_clear("isola", places))
        self.assertEqual(calls[0][2]["User-Agent"], "quando-esco/0.1 (me@example.invalid)")

    def look(self, text, *rows):
        """rows: (type, name, town, km north of Duomo, region). Returns the names kept and whether the first is clear."""
        data = [{"type": kind, "name": name, "id": f"id{i}", "lat": 45.4642 + km / 111, "lon": 9.19,
                 "areas": [{"name": region}, {"name": town, "default": True}, {"name": "Municipio 1"}]}
                for i, (kind, name, town, km, region) in enumerate(rows)]
        routes = Routes("me@example.invalid", get=lambda *a, **k: data, now=lambda: self.now)
        found = routes.find(text)
        return [f"{p.name}, {p.area}" for p in found], routes.is_clear(text, found)

    def test_find(self) -> None:
        lo = "Lombardia"
        cases = [
            ("the exact name wins over a shop, other regions are out", "Navigli",
             [("PLACE", "Navigli", "Torino", 0, "Piemonte"), ("PLACE", "Bar Navigli", "Milano", 3, lo), ("PLACE", "Navigli", "Milano", 0, lo)],
             ["Navigli, Milano", "Bar Navigli, Milano"], True),
            ("two towns with that name: ask", "Piazza Dante",
             [("PLACE", "Piazza Dante", "Milano", 0, lo), ("PLACE", "Piazza Dante", "Monza", 15, lo)],
             ["Piazza Dante, Milano", "Piazza Dante, Monza"], False),
            ("unless the town is written", "Piazza Dante Monza",
             [("PLACE", "Piazza Dante", "Milano", 0, lo), ("PLACE", "Piazza Dante", "Monza", 15, lo)],
             ["Piazza Dante, Monza", "Piazza Dante, Milano"], True),
            ("a station, its metro stop and the area are one place", "Centrale",
             [("STOP", "Milano Centrale", "Milano", 2, lo), ("STOP", "CENTRALE FS", "Milano", 2.3, lo), ("PLACE", "Centrale", "Milano", 2.2, lo),
              ("PLACE", "Cinema Centrale", "Milano", 0, lo)],
             ["Milano Centrale, Milano", "Cinema Centrale, Milano"], True),
            ("all the words, in any order", "Politecnico Leonardo",
             [("STOP", "p.za leonardo da vinci (politecnico)", "Milano", 0, lo), ("STOP", "Milano Bovisa Politecnico", "Milano", 6, lo)],
             ["p.za leonardo da vinci (politecnico), Milano", "Milano Bovisa Politecnico, Milano"], True),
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

    def test_departures_skip_rides_that_end_here_and_repeats(self) -> None:
        def ride(line, trip, name, end, minute):
            return {"mode": "BUS", "routeShortName": line, "headsign": end, "tripId": trip, "tripShortName": "4711",
                    "place": {"name": name, "stopId": f"it-Lombardia-ATM_{minute}", "departure": f"2026-12-24T19:{minute}:00Z"},
                    "tripTo": {"name": end}}
        answer = {"stopTimes": [ride("95", "a", "duomo m1", "DUOMO M1", 10), ride("47", "b", "duomo m1", "romolo m2", 11),
                                ride("47", "b", "via torino", "romolo m2", 13), ride("47", "c", "duomo m1", "romolo m2", 25)]}
        found = Routes("t", get=lambda *a, **k: answer, now=lambda: datetime(2026, 12, 24, 20, tzinfo=ROME)).departures("x", 250, 9)
        self.assertEqual([(d.line, d.when.minute) for d in found], [("47", 11), ("47", 25)])
        self.assertEqual([d.train for d in found], [None, None])      # a bus with a number isn't a train

    def test_a_leg_knows_where_it_starts(self) -> None:
        data = json.loads((Path(__file__).parent / "fixtures" / "plan.json").read_text())
        place = Place("Duomo", 45.4642, 9.19)
        now = datetime(2026, 12, 24, 20, tzinfo=ROME)
        ride = Routes("t", get=lambda *a, **k: data, now=lambda: now).plan(place, place, now, True)[0].rides[0]
        self.assertEqual(tuple(round(x, 3) for x in ride.at), (45.465, 9.19))

    def test_last_trip(self) -> None:
        def make_itinerary(dep_utc: str, arr_utc: str):
            return {
                "legs": [
                    {
                        "mode": "SUBWAY",
                        "scheduledStartTime": dep_utc,
                        "scheduledEndTime": arr_utc,
                        "routeShortName": "1",
                        "tripShortName": "",
                        "headsign": "Duomo",
                        "from": {"name": "START", "stopId": "s1", "lat": 45.45, "lon": 9.17},
                        "to": {"name": "END", "stopId": "s2"},
                    }
                ]
            }

        payload = {
            "itineraries": [
                make_itinerary("2026-12-24T23:25:00Z", "2026-12-24T23:45:00Z"),  # 00:25 Rome
                make_itinerary("2026-12-25T00:15:00Z", "2026-12-25T00:35:00Z"),  # 01:15 Rome
                make_itinerary("2026-12-24T23:45:00Z", "2026-12-25T00:05:00Z"),  # 00:45 Rome
            ]
        }
        urls = []

        def fake_get(url, service, headers=None, timeout=15):
            urls.append(url)
            return payload

        routes = Routes("me@example.invalid", get=fake_get, now=lambda: self.now)
        a = Place("Navigli", 45.45, 9.17)
        b = Place("Duomo", 45.4642, 9.19)

        best = routes.last(a, b, datetime(2026, 12, 24, 23, 0, tzinfo=ROME))
        self.assertIsNotNone(best)
        self.assertEqual(best.leave, datetime(2026, 12, 25, 1, 15, tzinfo=ROME))
        self.assertIn("transitModes=", urls[0])
        self.assertIn("arriveBy=true", urls[0])

        none_left = routes.last(a, b, datetime(2026, 12, 25, 1, 30, tzinfo=ROME))
        self.assertIsNone(none_left)

    def test_daily_limit(self) -> None:
        clock = [datetime(2026, 12, 24, 18, 0, tzinfo=ROME)]
        calls = 0

        def fake_get(url, service, headers=None, timeout=15):
            nonlocal calls
            calls += 1
            return []

        routes = Routes("me@example.invalid", get=fake_get, now=lambda: clock[0], daily_limit=500)
        for _ in range(500):
            routes.find("Isola")
        self.assertEqual(calls, 500)

        with self.assertRaises(Unavailable) as ctx:
            routes.find("Isola")
        self.assertEqual(str(ctx.exception), "Transitous")
        self.assertEqual(calls, 500)

        # Next day resets the counter.
        clock[0] = clock[0] + timedelta(days=1)
        routes.find("Isola")
        self.assertEqual(calls, 501)


if __name__ == "__main__":
    unittest.main()
