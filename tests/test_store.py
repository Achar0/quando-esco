import os
import stat
import tempfile
import threading
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from quando_esco.model import Place
from quando_esco.store import Store

ROME = ZoneInfo("Europe/Rome")


class TestStore(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = str(Path(self._tmp.name) / "state.db")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_an_unknown_line_name_does_not_erase_a_known_one(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            store = Store(os.path.join(folder, "x.db"))
            when = datetime(2026, 12, 24, 8, 0, tzinfo=ROME)
            store.save_run(when.date(), 883, "S01066", "S3", "SARONNO", when, 1)
            store.save_run(when.date(), 883, "S01066", "", "SARONNO", when, 6)
            self.assertEqual(store.summary("S01066", when.date()), [("S3", "SARONNO", 1, 1, 0)])
            store.close()

    def test_file_mode_is_0600(self) -> None:
        Store(self.db_path)
        mode = stat.S_IMODE(os.stat(self.db_path).st_mode)
        self.assertEqual(mode, 0o600)

    def test_kv_and_persistence_across_instances(self) -> None:
        s1 = Store(self.db_path)
        self.assertIsNone(s1.get("missing"))
        self.assertEqual(s1.get("missing", 42), 42)
        s1.set("chat_id", 123456)
        s1.set("prefs", {"muted": False, "tags": ["a", "b"]})

        s2 = Store(self.db_path)
        self.assertEqual(s2.get("chat_id"), 123456)
        self.assertEqual(s2.get("prefs"), {"muted": False, "tags": ["a", "b"]})

    def test_places_case_and_accent_insensitive(self) -> None:
        s = Store(self.db_path)
        place = Place("Università", 45.478, 9.227, area="Milano", stop_id="it-Lombardia-ATM_PIOLA")
        s.remember("Università", place)

        self.assertEqual(s.recall("universita"), place)
        self.assertEqual(s.recall("UNIVERSITÀ"), place)

        s.forget("universita")
        self.assertIsNone(s.recall("Università"))

    def test_save_run_preserves_known_delay_and_cancelled(self) -> None:
        s = Store(self.db_path)
        day = date(2026, 12, 24)
        planned = datetime(2026, 12, 24, 18, 0, tzinfo=ROME)

        # Save known delay and cancelled=True, then overwrite with None delay and cancelled=False.
        s.save_run(day, 24866, "S01645", "S8", "Lecco", planned, delay=6, cancelled=True)
        s.save_run(day, 24866, "S01645", "S8", "Lecco", planned, delay=None, cancelled=False)

        rows = s.summary("S01645", date(2026, 12, 1))
        self.assertEqual(rows, [("S8", "Lecco", 1, 1, 1)])

    def test_usual_percentiles_min_count_and_window(self) -> None:
        s = Store(self.db_path)
        base_day = date(2026, 1, 1)
        planned = datetime(2026, 1, 1, 8, 0, tzinfo=ROME)

        # Fewer than 10 known delays -> None (unknown delays don't count).
        for i in range(9):
            s.save_run(base_day + timedelta(days=i), 100, "S01645", "S8", "Lecco", planned, delay=i)
        s.save_run(base_day + timedelta(days=9), 100, "S01645", "S8", "Lecco", planned, delay=None)
        self.assertIsNone(s.usual(100, "S01645"))

        # Add 10th known delay (negative, counts as 0).
        # Sorted 10 values: [0, 0, 1, 2, 3, 4, 5, 6, 7, 8] -> 25th=idx 2 (1), 75th=idx 7 (6).
        s.save_run(base_day + timedelta(days=10), 100, "S01645", "S8", "Lecco", planned, delay=-5)
        self.assertEqual(s.usual(100, "S01645"), (1, 6))

        # Add 60 newer runs with delay=10 -> old 10 fall outside the 60-run window.
        for i in range(11, 71):
            s.save_run(base_day + timedelta(days=i), 100, "S01645", "S8", "Lecco", planned, delay=10)
        self.assertEqual(s.usual(100, "S01645"), (10, 10))

    def test_summary_rules(self) -> None:
        s = Store(self.db_path)
        planned = datetime(2026, 12, 24, 8, 0, tzinfo=ROME)

        # Before since -> excluded.
        s.save_run(date(2026, 11, 30), 1, "S01645", "S8", "Lecco", planned, delay=10)
        # Unknown delay and not cancelled -> excluded.
        s.save_run(date(2026, 12, 1), 2, "S01645", "S8", "Lecco", planned, delay=None, cancelled=False)
        # Unknown delay but cancelled -> counted in seen and cancelled.
        s.save_run(date(2026, 12, 2), 3, "S01645", "S8", "Lecco", planned, delay=None, cancelled=True)
        # On time (< 5 min) -> counted in seen only.
        s.save_run(date(2026, 12, 3), 4, "S01645", "S8", "Lecco", planned, delay=4, cancelled=False)
        # Late (>= 5 min) -> counted in seen and late.
        s.save_run(date(2026, 12, 4), 5, "S01645", "S8", "Lecco", planned, delay=5, cancelled=False)
        # Another line/dest for sorting check.
        s.save_run(date(2026, 12, 4), 6, "S01645", "R14", "Bergamo", planned, delay=12, cancelled=False)

        self.assertEqual(
            s.summary("S01645", date(2026, 12, 1)),
            [
                ("R14", "Bergamo", 1, 1, 0),
                ("S8", "Lecco", 3, 1, 1),
            ],
        )

    def test_two_threads_writing_200_rows_each(self) -> None:
        s = Store(self.db_path)
        base_day = date(2026, 1, 1)
        planned = datetime(2026, 1, 1, 8, 0, tzinfo=ROME)
        errors: list[Exception] = []

        def worker(offset: int) -> None:
            try:
                for i in range(200):
                    s.save_run(
                        base_day + timedelta(days=i),
                        offset + i,
                        "S01645",
                        "S8",
                        "Lecco",
                        planned,
                        delay=1,
                    )
            except Exception as exc:
                errors.append(exc)

        t1 = threading.Thread(target=worker, args=(1000,))
        t2 = threading.Thread(target=worker, args=(2000,))
        t1.start()
        t2.start()
        t1.join()
        t2.join()

        self.assertEqual(errors, [])
        self.assertEqual(s.summary("S01645", base_day), [("S8", "Lecco", 400, 0, 0)])


if __name__ == "__main__":
    unittest.main()
