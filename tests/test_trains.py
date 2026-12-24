from concurrent.futures import ThreadPoolExecutor
import copy
from datetime import datetime, timedelta
import io
import json
from pathlib import Path
import unittest
from zoneinfo import ZoneInfo

from quando_esco.model import Leg, Place, Reading, Unavailable
from quando_esco.routes import Routes
from quando_esco.trains import Trains
from quando_esco.web import get_text

ROME = ZoneInfo("Europe/Rome")
FIXTURES = Path(__file__).parent / "fixtures"


def load_fixture(name: str):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


class _FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class TestTrains(unittest.TestCase):
    def setUp(self) -> None:
        self.now = datetime(2026, 12, 24, 18, 0, tzinfo=ROME)
        self.train_data = load_fixture("train.json")
        self.train_av = load_fixture("train_av.json")
        self.board_data = load_fixture("board.json")
        # 1798132920000 ms == 2026-12-24 18:22:00 Europe/Rome
        self.planned_garibaldi = datetime.fromtimestamp(1798132920000 / 1000, tz=ROME)

    def test_get_text_allows_empty_body(self) -> None:
        res = get_text("https://example.invalid", "ViaggiaTreno", opener=lambda req, timeout: _FakeResponse(b""))
        self.assertEqual(res, "")

    def test_train_fixture_and_stops(self) -> None:
        auto = "24866 - MILANO PORTA GARIBALDI - 24/12/26|24866-S01645-1798066800000\n"
        trains = Trains(
            get=lambda url, service, **k: self.train_data,
            get_text=lambda url, service, **k: auto,
            now=lambda: self.now,
        )
        self.assertEqual(trains.name, "ViaggiaTreno")

        t = trains.train(24866, "S01645", self.planned_garibaldi)
        self.assertIsNotNone(t)
        self.assertEqual(t.number, 24866)
        self.assertEqual(t.delay, 2)
        self.assertFalse(t.cancelled)
        self.assertIsNotNone(t.seen_at)

        s_orig = t.stops["S01645"]
        self.assertTrue(s_orig.passed)
        self.assertFalse(s_orig.cancelled)
        self.assertEqual(s_orig.delay, 3)

        s_next = t.stops["S01326"]
        self.assertFalse(s_next.passed)
        self.assertFalse(s_next.cancelled)
        self.assertEqual(s_next.delay, 2)

        # Last stop uses arrivo_teorico for planned time.
        s_last = t.stops["S01520"]
        self.assertEqual(s_last.planned, datetime.fromtimestamp(1798136640000 / 1000, tz=ROME))

    def test_bologna_av_matched_by_time_and_check_track(self) -> None:
        auto = "9657 - MILANO CENTRALE - 24/12/26|9657-S01700-1798066800000\n"
        plan_data = load_fixture("plan_bologna_roma.json")
        routes = Routes("me@example.invalid", get=lambda *a, **k: plan_data, now=lambda: self.now)
        trip = routes.plan(Place("A", 44.5, 11.34), Place("B", 41.9, 12.5), self.now, arrive=False)[0]
        fr_leg = trip.rides[0]

        trains = Trains(
            get=lambda *a, **k: self.train_av,
            get_text=lambda *a, **k: auto,
            now=lambda: fr_leg.start,
        )
        # Bologna is S05043 on Transitous, S05046 inside train_av.json.
        t = trains.train(9657, "S05043", fr_leg.start)
        self.assertIsNotNone(t)
        matched = t.stop("S05043", fr_leg.start)
        self.assertIsNotNone(matched)
        self.assertEqual(matched.code, "S05046")
        self.assertEqual(matched.track, "18")

        # Arrival at Bologna (18:34Z vs 18:37Z departure, 3 min apart) matches via planned arrival.
        bologna_arr = datetime.fromtimestamp(1798137240000 / 1000, tz=ROME)
        self.assertEqual(t.stop("S05043", bologna_arr).code, "S05046")

        # Milano Centrale has actual track "10" overriding planned "15".
        self.assertEqual(t.stops["S01700"].track, "10")

        res = trains.check(fr_leg)
        self.assertEqual(
            res,
            {
                "reading": Reading("ViaggiaTreno", delay=10, cancelled=False),
                "unlisted": False,
                "track": "18",
            },
        )

    def test_two_stops_within_two_minutes_do_not_match(self) -> None:
        auto = "24866 - MILANO PORTA GARIBALDI - 24/12/26|24866-S01645-1798066800000\n"
        close_data = copy.deepcopy(self.train_data)
        base_ms = 1798133280000
        close_data["fermate"][1]["partenza_teorica"] = base_ms
        close_data["fermate"][1]["arrivo_teorico"] = base_ms
        close_data["fermate"][2]["partenza_teorica"] = base_ms + 60_000
        close_data["fermate"][2]["arrivo_teorico"] = base_ms + 60_000

        trains = Trains(
            get=lambda *a, **k: close_data,
            get_text=lambda *a, **k: auto,
            now=lambda: self.now,
        )
        target = datetime.fromtimestamp((base_ms + 30_000) / 1000, tz=ROME)
        self.assertIsNone(trains.train(24866, "S99999", target))

    def test_check_unlisted_within_90_minutes_only(self) -> None:
        trains = Trains(
            get=lambda *a, **k: None,
            get_text=lambda *a, **k: "",
            now=lambda: self.now,
        )
        soon = Leg(
            "REGIONAL_RAIL", "S3",
            self.now + timedelta(minutes=60), self.now + timedelta(minutes=80),
            "Cadorna", "Bovisa",
            origin_id="it-Lombardia-Trenord_S01066",
            dest_id="it-Lombardia-Trenord_S01642",
            train=883,
        )
        self.assertEqual(trains.check(soon), {"unlisted": True})

        far_future = Leg(
            "REGIONAL_RAIL", "S3",
            self.now + timedelta(minutes=91), self.now + timedelta(minutes=110),
            "Cadorna", "Bovisa",
            origin_id="it-Lombardia-Trenord_S01066",
            dest_id="it-Lombardia-Trenord_S01642",
            train=883,
        )
        self.assertIsNone(trains.check(far_future))

        not_a_train = Leg("BUS", "70", self.now, self.now + timedelta(minutes=10), "A", "B", origin_id="it-Lazio-Rome_1")
        self.assertIsNone(trains.check(not_a_train))

    def test_train_cancelled_unseen_and_stop_cancelled(self) -> None:
        auto = "24866 - MILANO PORTA GARIBALDI - 24/12/26|24866-S01645-1798066800000\n"

        # tipoTreno == "ST" -> cancelled
        cancelled_data = copy.deepcopy(self.train_data)
        cancelled_data["tipoTreno"] = "ST"
        trains = Trains(
            get=lambda *a, **k: cancelled_data,
            get_text=lambda *a, **k: auto,
            now=lambda: self.now,
        )
        t = trains.train(24866, "S01645", self.planned_garibaldi)
        self.assertTrue(t.cancelled)

        # oraUltimoRilevamento is null -> delay is None (never 0)
        unseen_data = copy.deepcopy(self.train_data)
        unseen_data["oraUltimoRilevamento"] = None
        trains = Trains(
            get=lambda *a, **k: unseen_data,
            get_text=lambda *a, **k: auto,
            now=lambda: self.now,
        )
        t = trains.train(24866, "S01645", self.planned_garibaldi)
        self.assertIsNone(t.delay)
        self.assertIsNone(t.seen_at)
        self.assertIsNone(t.stops["S01326"].delay)

        # actualFermataType == 3 -> stop cancelled
        stop_cancel_data = copy.deepcopy(self.train_data)
        stop_cancel_data["fermate"][1]["actualFermataType"] = 3
        trains = Trains(
            get=lambda *a, **k: stop_cancel_data,
            get_text=lambda *a, **k: auto,
            now=lambda: self.now,
        )
        t = trains.train(24866, "S01645", self.planned_garibaldi)
        self.assertTrue(t.stops["S01326"].cancelled)

    def test_midnight_crossing_picks_matching_day(self) -> None:
        planned_0010 = datetime(2026, 12, 25, 0, 10, tzinfo=ROME)
        ms_yesterday_stop = int(planned_0010.timestamp() * 1000)
        ms_today_stop = int((planned_0010 + timedelta(days=1)).timestamp() * 1000)

        auto = (
            "24866 - MILANO PORTA GARIBALDI - 24/12/26|24866-S01645-1798066800000\n"
            "24866 - MILANO PORTA GARIBALDI - 25/12/26|24866-S01645-1798153200000\n"
        )

        yesterday_train = copy.deepcopy(self.train_data)
        yesterday_train["ritardo"] = 7
        yesterday_train["fermate"][1]["partenza_teorica"] = ms_yesterday_stop
        yesterday_train["fermate"][1]["arrivo_teorico"] = ms_yesterday_stop - 60_000

        today_train = copy.deepcopy(self.train_data)
        today_train["ritardo"] = 1
        today_train["fermate"][1]["partenza_teorica"] = ms_today_stop
        today_train["fermate"][1]["arrivo_teorico"] = ms_today_stop - 60_000

        def fake_get(url, service, **k):
            if url.endswith("/1798066800000"):
                return yesterday_train
            if url.endswith("/1798153200000"):
                return today_train
            raise AssertionError(f"unexpected url: {url}")

        trains = Trains(get=fake_get, get_text=lambda *a, **k: auto, now=lambda: planned_0010)
        t = trains.train(24866, "S01326", planned_0010)
        self.assertIsNotNone(t)
        self.assertEqual(t.delay, 7)

    def test_yesterdays_run_that_is_gone_does_not_hide_todays(self) -> None:
        data = json.loads((Path(__file__).parent / "fixtures" / "train.json").read_text())
        lines = "24866 - X - 23/12/26|24866-S01645-1797980400000\n24866 - X - 24/12/26|24866-S01645-1798066800000\n"
        planned = datetime.fromtimestamp(data["orarioPartenza"] / 1000, tz=ROME)

        def get(url, service, **k):
            if url.endswith("1797980400000"):
                raise Unavailable(service)
            return data
        trains = Trains(get=get, get_text=lambda *a, **k: lines, now=lambda: planned)
        self.assertEqual(trains.train(24866, "S01645", planned).number, 24866)
        only_old = Trains(get=get, get_text=lambda *a, **k: lines.splitlines()[0], now=lambda: planned)
        with self.assertRaises(Unavailable):
            only_old.train(24866, "S01645", planned)

    def test_empty_autocomplete_returns_none(self) -> None:
        trains = Trains(
            get=lambda *a, **k: (_ for _ in ()).throw(AssertionError("should not call get")),
            get_text=lambda *a, **k: "",
            now=lambda: self.now,
        )
        self.assertIsNone(trains.train(24866, "S01645", self.planned_garibaldi))

    def test_cache_reuses_answer_for_60_seconds(self) -> None:
        clock = [self.now]
        calls = 0
        auto = "24866 - MILANO PORTA GARIBALDI - 24/12/26|24866-S01645-1798066800000\n"

        def fake_get(url, service, **k):
            nonlocal calls
            calls += 1
            return self.train_data

        trains = Trains(get=fake_get, get_text=lambda *a, **k: auto, now=lambda: clock[0])
        t1 = trains.train(24866, "S01645", self.planned_garibaldi)
        clock[0] = self.now + timedelta(seconds=59)
        t2 = trains.train(24866, "S01645", self.planned_garibaldi)
        self.assertEqual(t1, t2)
        self.assertEqual(calls, 1)

        clock[0] = self.now + timedelta(seconds=61)
        trains.train(24866, "S01645", self.planned_garibaldi)
        self.assertEqual(calls, 2)

    def test_breaker_blocks_for_60s_and_recovers(self) -> None:
        clock = [self.now]
        calls = 0
        down = True

        def fake_get_text(url, service, **k):
            nonlocal calls
            calls += 1
            if down:
                raise Unavailable(service)
            return ""

        trains = Trains(get=lambda *a, **k: self.board_data, get_text=fake_get_text, now=lambda: clock[0])
        with self.assertRaises(Unavailable):
            trains.train(24866, "S01645", self.planned_garibaldi)
        self.assertEqual(calls, 1)

        # Within 60 s: no network requests at all, even across 4 threads.
        clock[0] = self.now + timedelta(seconds=30)
        with ThreadPoolExecutor(max_workers=4) as pool:
            futs = [pool.submit(trains.train, 24866 + i, "S01645", self.planned_garibaldi) for i in range(4)]
            for f in futs:
                with self.assertRaises(Unavailable):
                    f.result()
        self.assertEqual(calls, 1)

        # At 60 s: breaker expires, request succeeds and clears breaker.
        down = False
        clock[0] = self.now + timedelta(seconds=60)
        self.assertIsNone(trains.train(24866, "S01645", self.planned_garibaldi))
        self.assertEqual(calls, 2)

    def test_one_train_without_details_doesnt_silence_the_others(self) -> None:
        clock = [self.now]
        auto = "24866 - MILANO - 24/12/26|24866-S01645-1798066800000\n"

        def nothing(url, service, **k):
            clock[0] += timedelta(seconds=wait)
            raise Unavailable(service)

        for wait, blocked in ((0, False), (15, True)):        # unless it hangs: then waiting for each one would freeze the chat
            with self.subTest(wait=wait):
                texts = []
                trains = Trains(get=nothing, get_text=lambda *a, **k: texts.append(1) or auto, now=lambda: clock[0])
                for number in (24866, 24867):
                    with self.assertRaises(Unavailable):
                        trains.train(number, "S01645", self.planned_garibaldi)
                self.assertEqual(len(texts), 1 if blocked else 2)

    def test_malformed_roots_and_items_for_train_and_board(self) -> None:
        auto = "24866 - MILANO - 24/12/26|24866-S01645-1798066800000\n"

        # HTML returned by autocomplete -> Unavailable (not silently None).
        t_html = Trains(get=lambda *a, **k: {}, get_text=lambda *a, **k: "<html>Error</html>", now=lambda: self.now)
        with self.assertRaises(Unavailable):
            t_html.train(24866, "S01645", self.planned_garibaldi)

        # Malformed train roots -> Unavailable.
        for bad_train in (
            ["list_not_dict"],
            {},
            {"numeroTreno": "not-an-int"},
            {"numeroTreno": 24866, "oraUltimoRilevamento": "bad-ms"},
            {"numeroTreno": 24866, "oraUltimoRilevamento": 1798133280000, "ritardo": "bad"},
            {"numeroTreno": 24866, "fermate": "not-a-list"},
        ):
            with self.subTest(bad_train=bad_train):
                tr = Trains(get=lambda *a, b=bad_train, **k: b, get_text=lambda *a, **k: auto, now=lambda: self.now)
                with self.assertRaises(Unavailable):
                    tr.train(24866, "S01645", self.planned_garibaldi)

        # Broken stop item inside fermate is skipped, valid ones remain.
        mixed_train = copy.deepcopy(self.train_data)
        mixed_train["fermate"] = [
            "not_a_dict",
            {"id": None},
            {"id": "S99999", "partenza_teorica": "not-ms"},
            *mixed_train["fermate"],
        ]
        tr_ok = Trains(get=lambda *a, **k: mixed_train, get_text=lambda *a, **k: auto, now=lambda: self.now)
        parsed = tr_ok.train(24866, "S01645", self.planned_garibaldi)
        self.assertIsNotNone(parsed)
        self.assertNotIn("S99999", parsed.stops)
        self.assertIn("S01645", parsed.stops)

        # Malformed board root (dict instead of list) -> Unavailable.
        tr_bad_board = Trains(get=lambda *a, **k: {"error": 1}, get_text=lambda *a, **k: "", now=lambda: self.now)
        with self.assertRaises(Unavailable):
            tr_bad_board.board("S01700")

        # Broken items inside board list are skipped, valid ones kept.
        mixed_board = [
            "not_a_dict",
            {"orarioPartenza": 1798132020000},
            {"numeroTreno": 111, "orarioPartenza": "bad"},
            {"numeroTreno": 222, "orarioPartenza": 1798132020000, "nonPartito": False, "ritardo": "bad"},
            *copy.deepcopy(self.board_data),
        ]
        tr_board_ok = Trains(get=lambda *a, **k: mixed_board, get_text=lambda *a, **k: "", now=lambda: self.now)
        rows = tr_board_ok.board("S01700")
        self.assertEqual([r.number for r in rows], [9649, 9325])

    def test_board_fixture_track_and_non_partito(self) -> None:
        data = copy.deepcopy(self.board_data)
        data[1]["nonPartito"] = True
        urls = []

        def fake_get(url, service, **k):
            urls.append(url)
            return data

        trains = Trains(get=fake_get, get_text=lambda *a, **k: "", now=lambda: self.now)
        rows = trains.board("S01700")

        self.assertEqual(len(rows), 2)
        self.assertIn("partenze/S01700/Thu%20Dec%2024%202026%2018%3A00%3A00%20GMT%2B0100", urls[0])
        self.assertEqual(rows[0].number, 9649)
        self.assertEqual(rows[0].delay, 11)
        self.assertTrue(rows[0].started)
        self.assertEqual(rows[0].track, "19 AV")
        self.assertEqual(rows[1].number, 9325)
        self.assertIsNone(rows[1].delay)
        self.assertFalse(rows[1].started)
        self.assertEqual(rows[1].track, "18 AV")


if __name__ == "__main__":
    unittest.main()
