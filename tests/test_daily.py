"""When it writes about lessons, minute by minute, with a pretend clock."""
import unittest
from datetime import timedelta

from quando_esco.app import App
from quando_esco.lessons import FOREVER
from quando_esco.model import Trip, Unavailable
from quando_esco.watcher import Watcher
from tests.helpers import BOVISA, HOME, ISOLA, at, metro, shifted, usual_trip
from tests.test_app import live
from tests.test_lessons import lesson
from tests.test_watcher import Base


class DailyBase(Base):
    """Monday 28 December: a lesson from 11:15 to 13:15. Tomorrow is always the day after the clock's."""

    def setUp(self):
        super().setUp()
        self.app.lessons.remember("3", ISOLA)
        self.go, self.back = usual_trip(10, 30), usual_trip(13, 25, 885)
        self.routes.trips = []
        self.routes.plan = self.plan
        self.store.save_lessons("file", [lesson()])
        self.clock.t = at(20, 0, 27)
        self.asked = []

    def plan(self, a, b, when, arrive, rail_only=False):
        """One trip there and one back, every day."""
        self.asked.append((self.clock.t, a.name))
        if self.routes.down:
            raise self.routes.down
        t = self.go if arrive else self.back if when.hour >= 13 else self.go
        return [shifted(t, timedelta(days=when.day - 24))]

    def texts(self):
        return [r.text for r in self.said]

    def restart(self):
        self.app = App(self.store, self.routes, self.trains, HOME, 250, ["S01066"], self.clock)
        self.watcher = Watcher(self.store, self.routes, self.trains, self.app, self.said.append, self.clock,
                               lambda *a: self.log.append(" ".join(map(str, a))))


class EveningTest(DailyBase):
    def test_the_plan_comes_once_at_half_past_eight(self):
        self.run_until(at(20, 29, 27))
        self.assertEqual(self.said, [])
        self.run_until(at(23, 59, 27))
        self.assertEqual(len(self.said), 1)
        self.assertIn("Domani, lun 28/12", self.said[0].text)
        self.assertIn("Esci alle 10:30", self.said[0].text)
        self.assertIn("Ti scrivo 10 min prima", self.said[0].text)
        self.assertLessEqual(len(self.asked), 2)

    def test_no_lessons_no_message(self):
        self.store.save_lessons("file", [lesson(day=30)])
        self.run_until(at(23, 0, 27), 5)
        self.assertEqual((self.said, self.asked), ([], []))

    def test_silence_when_asked(self):
        for key, value in (("off", ["2026-12-28"]), ("paused", "2026-12-29"), ("paused", FOREVER)):
            with self.subTest(key=key, value=value):
                self.store.set("off", []), self.store.set("paused", None)
                self.store.set(key, value)
                self.clock.t = at(20, 0, 27)
                self.run_until(at(14, 0, 28), 5)
                self.assertEqual((self.said, self.asked), ([], []))

    def test_a_pause_that_ends_tomorrow(self):
        self.store.set("paused", "2026-12-28")
        self.run_until(at(21, 0, 27))
        self.assertEqual(len(self.said), 1)

    def test_a_service_down_is_tried_again_for_a_while(self):
        self.routes.down = Unavailable("Transitous")
        self.run_until(at(20, 41, 27))
        self.assertEqual(self.said, [])
        self.routes.down = None
        self.run_until(at(20, 50, 27))
        self.assertIn("Esci alle 10:30", self.said[0].text)
        self.assertEqual(len(self.said), 1)

    def test_down_for_the_whole_evening(self):
        self.routes.down = Unavailable("Transitous")
        self.run_until(at(23, 0, 27))
        self.assertEqual(len(self.said), 1)                      # the lesson is announced all the same
        self.assertIn("Analisi 1", self.said[0].text)
        self.assertIn("non riesco a leggere gli orari", self.said[0].text)
        self.assertLess(len(self.asked), 6)
        self.routes.down = None
        self.run_until(at(10, 25, 28))
        self.assertIn("Tra 10 minuti esci", self.said[-1].text)      # and the morning works

    def test_the_timetable_comes_out_during_the_night(self):
        go, self.go = self.go, shifted(self.go, timedelta(days=-3))
        self.run_until(at(23, 0, 27))
        self.assertIn("Non trovo mezzi", self.said[0].text)
        self.go = go
        self.run_until(at(10, 25, 28))
        self.assertEqual(len(self.said), 2)
        self.assertIn("Tra 10 minuti esci", self.said[1].text)

    def test_a_lesson_moved_after_the_message(self):
        self.run_until(at(21, 0, 27))
        self.store.save_lessons("file", [lesson(minute=30)])
        self.run_until(at(22, 0, 27))
        self.assertEqual(len(self.said), 2)
        self.assertIn("11:30", self.said[1].text)

    def test_a_restart_doesnt_repeat_it(self):
        self.run_until(at(21, 0, 27))
        self.restart()
        self.run_until(at(22, 0, 27))
        self.assertEqual(len(self.said), 1)

    def test_telegram_is_down_too(self):
        """The message isn't lost: it's sent later."""
        def refuse(reply):
            raise ConnectionError
        self.watcher.daily.say = refuse
        self.run_until(at(20, 40, 27))
        self.watcher.daily.say = self.said.append
        self.run_until(at(20, 50, 27))
        self.assertEqual(len(self.said), 1)
        self.assertLessEqual(len(self.asked), 8)


    def test_an_evening_lesson_while_the_service_is_down(self):
        """Two things to look for at the same time: each one waits its own ten minutes."""
        self.store.save_lessons("file", [lesson(day=27, hour=22), lesson()])
        self.routes.down = Unavailable("Transitous")
        self.run_until(at(21, 40, 27))
        self.assertLessEqual(len(self.asked), 10 + 4)            # in 100 minutes: today every ten, tomorrow four times
        self.assertEqual(sum("Domani" in t for t in self.texts()), 1, self.texts())


class MorningTest(DailyBase):
    def evening(self):
        self.run_until(at(21, 0, 27), 5)
        self.said.clear(), self.asked.clear()

    def test_a_normal_day_is_one_reminder(self):
        self.trains.trains = {883: live(0, planned=at(10, 43, 28)), 885: live(0, number=885, planned=at(13, 38, 28))}
        self.evening()
        self.run_until(at(20, 0, 28))
        self.assertEqual(len(self.said), 1, self.texts())
        self.assertIn("🎓 <b>11:15</b>–13:15  Analisi 1 · 3.1.4", self.said[0].text)
        self.assertIn("Tra 10 minuti esci", self.said[0].text)
        self.assertIsNone(self.store.get("follow"))
        self.assertEqual(len(self.asked), 2)                     # an hour before leaving, and before going back

    def test_the_train_is_late(self):
        self.trains.trains = {883: live(12, planned=at(10, 43, 28))}
        self.evening()
        self.run_until(at(10, 0, 28))
        self.assertIn("+12 min", self.said[0].text)
        self.assertIn("Analisi 1", self.said[0].text)

    def test_the_time_to_leave_moves(self):
        self.evening()
        self.go = usual_trip(10, 22)
        self.run_until(at(9, 35, 28))
        self.assertEqual(len(self.said), 1)
        self.assertIn("esci alle 10:22</b>, non alle 10:30", self.said[0].text)
        self.run_until(at(10, 13, 28))
        self.assertIn("Tra 10 minuti esci", self.said[1].text)

    def test_a_minute_more_or_less_isnt_worth_it(self):
        self.evening()
        self.go = usual_trip(10, 28)
        self.run_until(at(10, 10, 28))
        self.assertEqual(self.said, [])

    def test_the_service_is_down_in_the_morning(self):
        self.evening()
        self.routes.down = Unavailable("Transitous")
        self.run_until(at(10, 25, 28))
        self.assertIn("Tra 10 minuti esci</b>, alle 10:30", self.said[0].text)

    def test_the_bot_was_off_in_the_evening(self):
        self.clock.t = at(7, 0, 28)
        self.run_until(at(10, 25, 28))
        self.assertEqual(len(self.said), 1)
        self.assertIn("Tra 10 minuti esci", self.said[0].text)
        self.assertEqual(len(self.asked), 2)

    def test_a_restart_in_the_morning(self):
        self.evening()
        for hour, minute in ((9, 0), (9, 45), (10, 15), (10, 40)):
            self.run_until(at(hour, minute, 28))
            self.restart()
        self.run_until(at(12, 0, 28))
        self.assertEqual(len(self.said), 1, self.texts())

    def test_stop_means_stop(self):
        self.evening()
        self.run_until(at(10, 21, 28))
        self.app.tap(self.said[0].buttons[0][0][1])
        self.said.clear()
        self.trains.trains = {883: live(40, planned=at(10, 43, 28))}
        self.run_until(at(12, 0, 28))
        self.assertEqual(self.said, [])

    def test_not_going_after_all(self):
        self.evening()
        self.run_until(at(9, 40, 28))
        self.assertTrue(self.store.get("follow"))
        self.app.tap("dayoff:2026-12-28")
        self.run_until(at(14, 0, 28))
        self.assertEqual(self.said, [])
        self.assertIsNone(self.store.get("follow"))

    def test_the_lesson_disappears_while_its_trip_is_followed(self):
        self.evening()
        self.run_until(at(9, 40, 28))
        self.store.save_lessons("file", [lesson(day=30)])
        self.run_until(at(14, 0, 28))
        self.assertEqual(self.said, [])

    def test_a_trip_of_the_owner_is_never_replaced(self):
        self.evening()
        self.clock.t = at(9, 0, 28)
        self.app.follow(shifted(usual_trip(11, 30), timedelta(days=4)), HOME, BOVISA, None, False, {})
        self.run_until(at(9, 45, 28))
        self.assertEqual(len(self.said), 1)                      # said at once, because there won't be a reminder
        self.assertIn("Esci alle 10:30", self.said[0].text)
        self.assertEqual(self.store.get("follow")["b"]["name"], "Bovisa")

    def telegram_is_down(self, start, end):
        """From one minute to the other nothing can be sent."""
        def refuse(reply):
            raise ConnectionError
        self.run_until(start)
        self.watcher.say = self.watcher.daily.say = refuse
        self.run_until(end)
        self.watcher.say = self.watcher.daily.say = self.said.append

    def test_telegram_is_down_when_the_time_to_leave_moves(self):
        """The reminder comes all the same, with the new time."""
        self.evening()
        self.go = usual_trip(10, 22)
        self.telegram_is_down(at(9, 29, 28), at(9, 33, 28))
        self.run_until(at(10, 13, 28))
        self.assertEqual(len(self.said), 1, self.texts())
        self.assertIn("Tra 10 minuti esci</b>, alle 10:22", self.said[0].text)

    def test_telegram_is_down_while_another_trip_is_followed(self):
        """There won't be a reminder: this message is the only one, so it's tried again."""
        self.evening()
        self.clock.t = at(9, 0, 28)
        self.app.follow(shifted(usual_trip(11, 30), timedelta(days=4)), HOME, BOVISA, None, False, {})
        self.telegram_is_down(at(9, 29, 28), at(9, 45, 28))
        self.run_until(at(10, 5, 28))
        self.assertEqual(len(self.said), 1, self.texts())
        self.assertIn("Esci alle 10:30", self.said[0].text)
        self.assertLessEqual(len(self.asked), 4)                 # and the timetable isn't asked every minute

    def test_an_exam_tomorrow(self):
        self.store.save_lessons("file", [])
        self.app.text("esame domani 11:15 Isola")
        self.evening()
        self.run_until(at(20, 0, 28))
        self.assertEqual(len(self.said), 1)
        self.assertEqual({name for _, name in self.asked}, {"@home"})

    def test_an_exam_written_an_hour_before(self):
        self.store.save_lessons("file", [])
        self.clock.t = at(10, 5, 28)
        self.app.text("esame oggi alle 11:15 Isola")
        self.run_until(at(10, 25, 28))
        self.assertEqual(len([t for t in self.texts() if "minuti esci" in t]), 1)


class GoingBackTest(DailyBase):
    def test_only_a_late_train_is_worth_a_message(self):
        self.trains.trains = {883: live(0, planned=at(10, 43, 28)), 885: live(9, number=885, planned=at(13, 38, 28))}
        self.clock.t = at(12, 0, 28)
        self.run_until(at(13, 10, 28))
        self.assertEqual(len(self.said), 1)
        self.assertIn("🏠 Ritorno", self.said[0].text)
        self.assertIn("+9 min", self.said[0].text)

    def test_on_time_is_silence(self):
        self.trains.trains = {885: live(1, number=885, planned=at(13, 38, 28))}
        self.clock.t = at(12, 0, 28)
        self.run_until(at(14, 30, 28))
        self.assertEqual(self.said, [])

    def test_without_trains_nothing_is_followed(self):
        start = at(13, 25)
        self.back = Trip((metro(start, start + timedelta(minutes=20)),))
        self.clock.t = at(12, 0, 28)
        self.run_until(at(13, 14, 28))
        self.assertIsNone(self.store.get("follow"))
        self.assertEqual(len(self.asked), 1)

    def test_a_day_with_two_lessons_goes_back_once(self):
        self.store.save_lessons("file", [lesson(), lesson("Fisica", hour=14)])
        self.clock.t = at(12, 0, 28)
        self.run_until(at(15, 0, 28))
        self.assertEqual(self.asked, [])
        self.run_until(at(16, 0, 28))
        self.assertEqual(len(self.asked), 1)


class OtherClocksTest(DailyBase):
    def test_the_night_the_clocks_change(self):
        """27 March 2027 is a Saturday: on Sunday at 8:15 it's an hour earlier than it seems."""
        self.store.save_lessons("file", [lesson(day=28, month=3, hour=11)])
        self.clock.t = at(20, 0, 27).replace(year=2027, month=3)
        self.routes.plan = lambda a, b, when, arrive, rail_only=False: [
            shifted(self.go if arrive else self.back, at(0).replace(year=2027, month=3, day=28) - at(0))]
        for _ in range(16 * 60):
            self.clock.t = (self.clock.t.astimezone(None) + timedelta(minutes=1)).astimezone(self.clock.t.tzinfo)
            self.watcher.tick()
        self.assertEqual(len(self.said), 2, self.texts())
        self.assertIn("Esci alle 10:30", self.said[0].text)
        self.assertIn("Tra 10 minuti esci", self.said[1].text)


if __name__ == "__main__":
    unittest.main()
