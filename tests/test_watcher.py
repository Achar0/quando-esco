import os
import tempfile
import unittest
from datetime import timedelta

from quando_esco.app import App
from quando_esco.model import Departure, Trip, Unavailable
from quando_esco.store import Store
from quando_esco.trains import Board, Train
from quando_esco.watcher import Watcher
from tests.helpers import CADORNA, HOME, ISOLA, Clock, FakeRoutes, FakeTrains, at, metro, usual_trip
from tests.test_app import live


class Base(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store = Store(os.path.join(folder.name, "x.db"))
        self.addCleanup(self.store.close)
        self.routes, self.trains, self.clock = FakeRoutes(), None, Clock(at(18, 0))
        self.trains = FakeTrains(self.clock)
        self.routes.places = {"isola": [ISOLA]}
        self.routes.trips = [usual_trip(20, 0)]
        self.app = App(self.store, self.routes, self.trains, HOME, 250, ["S01066"], self.clock)
        self.said, self.log = [], []
        self.watcher = Watcher(self.store, self.routes, self.trains, self.app, self.said.append,
                               self.clock, lambda *a: self.log.append(" ".join(map(str, a))))

    def run_until(self, end, step=1):
        while self.clock.t < end:
            self.clock.t += timedelta(minutes=step)
            self.watcher.tick()

    def follow(self):
        data = self.app.text("Isola alle 20:40")[0].buttons[0][0][1]
        self.assertTrue(data.startswith("follow:"))
        self.app.tap(data)


class FollowTest(Base):
    def test_a_quiet_trip_gets_one_reminder(self):
        self.trains.trains = {883: live(0)}
        self.follow()
        self.run_until(at(21, 30))
        self.assertEqual(len(self.said), 1)
        self.assertIn("Tra 10 minuti esci", self.said[0].text)
        self.assertIn("in orario", self.said[0].text)
        self.assertIsNone(self.store.get("follow"))          # over

    def test_small_changes_stay_quiet_and_big_ones_do_not(self):
        self.trains.trains = {883: live(0)}
        self.follow()
        self.run_until(at(19, 20))
        self.trains.trains = {883: live(2)}
        self.run_until(at(19, 30))
        self.assertEqual(self.said, [])
        self.trains.trains = {883: live(6)}
        self.run_until(at(19, 40))
        self.assertEqual(len(self.said), 1)
        self.assertIn("+6 min", self.said[0].text)
        self.assertIn("Arrivi alle <b>20:30</b>", self.said[0].text)

    def test_slow_drift_is_told_when_it_adds_up(self):
        self.follow()
        for minute, delay in ((20, 1), (30, 2), (40, 3)):
            self.trains.trains = {883: live(delay)}
            self.run_until(at(19, minute))
        self.assertEqual(len(self.said), 1)

    def test_a_cancelled_train_is_told_once_with_an_alternative(self):
        self.trains.trains = {883: live(0), 885: live(0, number=885, planned=at(20, 23))}
        self.follow()
        self.run_until(at(19, 20))
        self.trains.trains[883] = live(None, cancelled=True)
        self.routes.trips = [usual_trip(20, 0), usual_trip(20, 10, 885)]
        self.run_until(at(19, 45))
        self.assertEqual(len(self.said), 2)
        self.assertIn("cancellato", self.said[0].text)
        self.assertIn("Ti propongo questo", self.said[1].text)
        self.assertIn("20:10", self.said[1].text)
        label, data = self.said[1].buttons[0][0]
        self.assertEqual(label, "🔔 Avvisami")
        self.app.tap(data)                                   # the alternative can be followed
        self.assertIn("885", str(self.store.get("follow")["told"]))

    def test_after_leaving_the_alternative_starts_from_the_next_stop(self):
        self.trains.trains = {883: live(0)}
        self.follow()
        self.run_until(at(20, 5))
        self.trains.trains = {883: live(None, cancelled=True)}
        self.run_until(at(20, 9))
        plan = [a for a in self.routes.asked if a[0] == "plan"][-1]
        self.assertEqual(plan[1], "Milano Cadorna")

    def test_every_message_can_be_silenced_on_the_spot(self):
        self.trains.trains = {883: live(0)}
        self.follow()
        self.run_until(at(19, 52))
        self.assertIn("M1", self.said[0].text)                 # the way is repeated: the answer is far up by now
        [reply] = self.app.tap(self.said[0].buttons[0][0][1])
        self.assertEqual((reply.edit, reply.text, list(reply.buttons)), (True, "", []))
        self.assertIsNone(self.store.get("follow"))

    def test_the_reminder_comes_when_the_owner_wants_it_and_in_their_language(self):
        self.store.set("remind", 30)
        self.store.set("lang", "en")
        self.follow()
        self.run_until(at(19, 29))
        self.assertEqual(self.said, [])
        self.run_until(at(19, 31))
        self.assertIn("Leave in 30 minutes", self.said[0].text)

    def test_only_metro_gets_the_reminder_and_no_requests(self):
        self.routes.trips = [Trip((metro(at(20, 0), at(20, 10)),))]
        self.trains.train = lambda *a: self.fail("no train to ask about")
        self.follow()
        self.run_until(at(20, 45))
        self.assertEqual(len(self.said), 1)

    def test_delays_that_cannot_be_read_are_not_on_time(self):
        self.trains.trains = {883: Unavailable("ViaggiaTreno")}
        self.follow()
        self.run_until(at(19, 52))
        self.assertIn("ritardo non ancora noto", self.said[0].text)

    def refuse_for(self, minutes, only=lambda reply: True):
        """Telegram can't be reached for a while."""
        def say(reply):
            if only(reply):
                raise ConnectionError
            self.said.append(reply)
        self.watcher.say = say
        self.run_until(self.clock.t + timedelta(minutes=minutes))
        self.watcher.say = self.said.append

    def test_a_cancelled_train_is_told_even_if_telegram_was_down(self):
        self.trains.trains = {883: live(0), 885: live(0, number=885, planned=at(20, 23))}
        self.follow()
        self.run_until(at(19, 20))
        self.trains.trains[883] = live(None, cancelled=True)
        self.routes.trips = [usual_trip(20, 0), usual_trip(20, 10, 885)]
        self.refuse_for(8)
        self.assertEqual(self.said, [])
        self.run_until(at(19, 45))
        self.assertEqual(len(self.said), 2)
        self.assertIn("cancellato", self.said[0].text)
        self.assertIn("Ti propongo questo", self.said[1].text)

    def test_a_delay_is_told_even_if_telegram_was_down(self):
        self.trains.trains = {883: live(0)}
        self.follow()
        self.run_until(at(19, 20))
        self.trains.trains = {883: live(9)}
        self.refuse_for(8)
        self.run_until(at(19, 45))
        self.assertEqual(len(self.said), 1)
        self.assertIn("+9 min", self.said[0].text)

    def test_the_reminder_isnt_repeated_if_the_next_message_fails(self):
        self.trains.trains = {883: live(0)}
        self.follow()
        self.run_until(at(19, 49))
        self.trains.trains = {883: live(None, cancelled=True)}
        self.watcher.checked = self.clock.t                      # it's found out together with the reminder
        self.refuse_for(3, only=lambda reply: "Tra " not in reply.text)
        self.run_until(at(19, 58))
        self.assertEqual(sum("minuti esci" in r.text for r in self.said), 1)

    def test_no_alternative_because_the_service_is_down(self):
        """It says so, and one tap looks again."""
        self.trains.trains = {883: live(0), 885: live(0, number=885, planned=at(20, 23))}
        self.follow()
        self.run_until(at(19, 20))
        self.trains.trains[883] = live(None, cancelled=True)
        self.routes.down = Unavailable("Transitous")
        self.run_until(at(19, 30))
        self.assertEqual(len(self.said), 2)
        self.assertIn("Transitous", self.said[1].text)
        self.routes.down, self.routes.trips = None, [usual_trip(20, 10, 885)]
        [card] = self.app.tap(self.said[1].buttons[0][0][1])
        self.assertIn("20:10", card.text)

    def test_basta_stops_everything(self):
        self.trains.trains = {883: live(30)}
        self.follow()
        self.app.text("/basta")
        self.run_until(at(20, 10))
        self.assertEqual(self.said, [])


class RecordTest(Base):
    def setUp(self):
        super().setUp()
        self.routes.soon = [Departure("S3", "SUBURBAN", "Saronno", at(18, 30), CADORNA, 883)]

    def rows(self):
        return self.store.summary("S01066", at(0).date())

    def test_the_last_delay_is_kept_with_the_line_name(self):
        for delay in (None, 2, 8):
            self.trains.boards = {"S01066": [Board(883, "SARONNO", at(18, 30), delay, delay is not None)]}
            self.run_until(self.clock.t + timedelta(minutes=6))
        self.assertEqual(self.rows(), [("S3", "SARONNO", 1, 1, 0)])
        self.assertEqual(self.routes.asked, [("departures", CADORNA)])      # once a day, at the station itself

    def test_a_train_nobody_saw_is_checked_once(self):
        asked = []
        self.trains.boards = {"S01066": [Board(883, "SARONNO", at(18, 0), None, False)]}
        self.trains.train = lambda *a: asked.append(a) or Train(883, None, True, {}, None)
        self.run_until(at(18, 50))
        self.assertEqual(len(asked), 1)
        self.assertEqual(self.rows(), [("S3", "SARONNO", 1, 0, 1)])

    def test_quiet_at_night_and_every_five_minutes(self):
        calls = []
        self.trains.board = lambda s: calls.append(self.clock.t) or []
        self.clock.t = at(1, 0, 25)
        self.run_until(at(5, 0, 25))
        self.assertTrue(all(not (at(1, 30, 25) <= c < at(4, 30, 25)) for c in calls))
        self.assertTrue(all(b - a >= timedelta(minutes=5) for a, b in zip(calls, calls[1:])))
        self.assertGreater(len(calls), 8)

    def test_a_service_down_stops_nothing(self):
        self.trains.boards = {"S01066": Unavailable("ViaggiaTreno")}
        self.follow()
        self.run_until(at(19, 52))
        self.assertEqual(len(self.said), 1)
        self.assertIn("record: ViaggiaTreno doesn't answer", self.log)



class SilenceTest(Base):
    """A source that says nothing for two days. The clock starts on Thursday 24 at 18:00."""

    def setUp(self):
        super().setUp()
        self.good = {"S01066": [Board(883, "SARONNO", at(18, 30), 0, True)]}
        self.routes.soon = [Departure("S3", "SUBURBAN", "Saronno", at(18, 30), CADORNA, 883)]
        self.trains.boards = self.good
        self.watcher.tick()

    def test_told_once_after_two_days_and_once_when_it_is_back(self):
        for silence in (Unavailable("ViaggiaTreno"), []):        # out of reach, or an answer that has become useless
            with self.subTest(silence=silence):
                self.said.clear()
                start = self.clock.t
                self.trains.boards = {"S01066": silence}
                self.run_until(start + timedelta(hours=47, minutes=50), 10)
                self.assertEqual(self.said, [])
                self.run_until(start + timedelta(days=4), 10)
                self.assertEqual(len(self.said), 1)
                self.assertIn("ViaggiaTreno</b> non risponde da due giorni: non vedo i ritardi", self.said[0].text)
                self.trains.boards = self.good
                self.run_until(start + timedelta(days=6), 10)
                self.assertEqual(len(self.said), 2)
                self.assertIn("risponde di nuovo", self.said[1].text)
                self.assertEqual(self.store.get("silent"), {})

    def test_a_bad_day_is_not_worth_a_message(self):
        for _ in range(5):
            self.trains.boards = {"S01066": Unavailable("ViaggiaTreno")}
            self.run_until(self.clock.t + timedelta(hours=30), 10)
            self.trains.boards = self.good
            self.run_until(self.clock.t + timedelta(hours=1), 10)
        self.assertEqual(self.said, [])

    def test_never_at_night(self):
        self.run_until(at(23, 0), 10)
        self.trains.boards = {"S01066": Unavailable("ViaggiaTreno")}
        self.run_until(at(8, 50, 27), 10)
        self.assertEqual(self.said, [])
        self.run_until(at(9, 10, 27), 10)
        self.assertEqual(len(self.said), 1)

    def test_the_routes_too_though_they_are_asked_once_a_day(self):
        self.routes.down = Unavailable("Transitous")
        self.run_until(at(23, 0, 28), 10)
        self.assertEqual(len(self.said), 1)
        self.assertIn("Transitous</b> non risponde da due giorni: potrei non trovare i percorsi", self.said[0].text)

    def test_not_lost_if_telegram_is_out_of_reach(self):
        def refuse(reply):
            raise ConnectionError
        self.trains.boards = {"S01066": Unavailable("ViaggiaTreno")}
        self.watcher.say = refuse
        self.run_until(at(20, 0, 26), 10)
        self.watcher.say = self.said.append
        self.run_until(at(20, 10, 26), 10)
        self.assertEqual(len(self.said), 1)


if __name__ == "__main__":
    unittest.main()
