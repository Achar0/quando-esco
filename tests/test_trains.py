import copy
import io
import json
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from quando_esco.model import Unavailable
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
        # Train departs yesterday at 23:40 and reaches S01326 at 00:10 today.
        # Today's train reaches S01326 at 00:10 tomorrow (24h later).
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

    def test_board_fixture_and_non_partito(self) -> None:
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
        self.assertEqual(rows[1].number, 9325)
        self.assertIsNone(rows[1].delay)
        self.assertFalse(rows[1].started)


if __name__ == "__main__":
    unittest.main()
