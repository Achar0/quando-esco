"""The file with the next trip, that a display in the house reads."""
import json
import os
import tempfile
from datetime import timedelta

from quando_esco.model import Trip
from quando_esco.panel import Panel
from tests.helpers import HOME, ISOLA, at, metro
from tests.test_app import live
from tests.test_daily import DailyBase
from tests.test_watcher import Base


class PanelBase(Base):
    def setUp(self):
        super().setUp()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.file = os.path.join(folder.name, "share", "next.json")
        self.watcher.panel = Panel(self.app, os.path.dirname(self.file))

    def shown(self):
        with open(self.file, encoding="utf-8") as f:
            return json.load(f)


class FollowedTest(PanelBase):
    def test_nothing_to_leave_for(self):
        self.watcher.tick()
        self.assertEqual(self.shown(), {})

    def test_a_trip_chosen_in_the_chat(self):
        self.follow()
        self.watcher.tick()
        shown = self.shown()
        self.assertEqual((shown["leave"], shown["arrive"]), (at(20, 0).timestamp(), at(20, 24).timestamp()))
        self.assertEqual(shown["title"], "Isola")
        self.assertEqual(shown["way"], "🚇 M1 20:02 → 🚆 S3 20:13")
        self.assertEqual((shown["live"], shown["checked"], shown["trouble"]), ("", 0, ""))      # hours before: only a timetable

    def test_the_delays_come_apart_from_the_timetable_and_with_their_age(self):
        self.trains.trains = {883: live(6)}
        self.follow()
        self.run_until(at(19, 30))
        shown = self.shown()
        self.assertEqual(shown["way"], "🚇 M1 20:02 → 🚆 S3 20:13")
        self.assertEqual(shown["live"], "🚇 M1 20:02 → 🚆 S3 20:13 (+6)")
        self.assertLessEqual(at(19, 30).timestamp() - shown["checked"], 180)
        self.assertEqual(shown["arrive"], at(20, 30).timestamp())

    def test_a_cancelled_train(self):
        self.trains.trains = {883: live(None, cancelled=True)}
        self.follow()
        self.run_until(at(19, 30))
        self.assertEqual(self.shown()["trouble"], "cancelled")
        self.assertIn("❌", self.shown()["live"])

    def test_gone_five_minutes_after_the_time_to_leave(self):
        self.follow()
        self.run_until(at(20, 4))
        self.assertTrue(self.shown())
        self.run_until(at(20, 6))
        self.assertEqual(self.shown(), {})

    def test_gone_when_stopped_in_the_chat(self):
        self.follow()
        self.watcher.tick()
        self.assertTrue(self.shown())
        self.app.tap("stop:0")
        self.watcher.tick()
        self.assertEqual(self.shown(), {})

    def test_the_way_back_isnt_for_the_display(self):
        self.follow()
        f = self.store.get("follow")
        f["a"], f["b"] = f["b"], f["a"]
        self.store.set("follow", f)
        self.watcher.tick()
        self.assertEqual(self.shown(), {})

    def test_the_disk_is_left_alone_when_nothing_changes(self):
        self.follow()
        self.watcher.tick()
        os.utime(self.file, (1, 1))
        self.run_until(at(18, 40))
        self.assertEqual(os.stat(self.file).st_mtime, 1)

    def test_a_folder_that_cannot_be_written_stops_nothing_else(self):
        self.watcher.panel.path = "/proc/nowhere/next.json"
        self.follow()
        self.run_until(at(19, 52))
        self.assertIn("Tra 10 minuti esci", self.said[0].text)


class LessonTest(PanelBase, DailyBase):
    def test_from_the_evening_message_to_the_door(self):
        self.run_until(at(20, 29, 27))
        self.assertEqual(self.shown(), {})
        self.run_until(at(20, 31, 27))
        shown = self.shown()
        self.assertEqual((shown["leave"], shown["title"]), (at(10, 30, 28).timestamp(), "Analisi 1"))
        self.trains.trains = {883: live(0, planned=at(10, 43, 28))}
        self.run_until(at(10, 0, 28), 5)
        self.assertEqual((self.shown()["leave"], self.shown()["title"]), (at(10, 30, 28).timestamp(), "Analisi 1"))
        self.run_until(at(10, 36, 28))
        self.assertEqual(self.shown(), {})

    def test_a_day_off_leaves_the_display_empty(self):
        self.run_until(at(20, 31, 27))
        self.app.tap("dayoff:2026-12-28")
        self.watcher.tick()
        self.assertEqual(self.shown(), {})

    def test_the_first_to_leave_for_comes_first(self):
        """Going out tonight, with a lesson tomorrow."""
        self.run_until(at(20, 31, 27))
        leave = at(21, 0, 27)
        self.app.follow(Trip((metro(leave, leave + timedelta(minutes=10)),)), HOME, ISOLA, None, True, {})
        self.watcher.tick()
        self.assertEqual((self.shown()["leave"], self.shown()["title"]), (leave.timestamp(), "Isola"))
        self.run_until(at(21, 10, 27))
        self.assertEqual((self.shown()["leave"], self.shown()["title"]), (at(10, 30, 28).timestamp(), "Analisi 1"))
