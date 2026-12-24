import os
import tempfile
import unittest
from datetime import timedelta

from quando_esco.app import App, pack, unpack
from quando_esco.model import Departure, Place, Unavailable
from quando_esco.store import Store
from quando_esco.trains import Board, Stop, Train
from tests.helpers import BOVISA, CADORNA, HOME, ISOLA, Clock, FakeRoutes, FakeTrains, at, usual_trip


def live(delay, cancelled=False, number=883, planned=None):
    stop = Stop("S01066", planned or at(20, 13), delay, False, False)
    return Train(number, delay, cancelled, {"S01066": stop}, at(19, 50))


class AppTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store = Store(os.path.join(folder.name, "x.db"))
        self.addCleanup(self.store.close)
        self.routes, self.trains, self.clock = FakeRoutes(), FakeTrains(), Clock(at(19, 30))
        self.routes.places = {"isola": [ISOLA], "bovisa": [BOVISA], "duomo": [HOME]}
        self.routes.trips = [usual_trip(20, 0), usual_trip(20, 10, 885)]
        self.app = App(self.store, self.routes, self.trains, HOME, 250, ["S01066"], self.clock)

    def say(self, text):
        return self.app.text(text)

    def press(self, replies, label):
        data = next(d for _, rows in replies for row in rows for name, d in row if name == label)
        self.assertLessEqual(len(data.encode()), 64)      # Telegram's limit
        return self.app.tap(data)

    def labels(self, replies):
        return [name for _, rows in replies for row in rows for name, _ in row]

    # ---------- questions ----------
    def test_the_best_trip_is_the_one_that_leaves_last_and_still_arrives(self):
        text, _ = self.say("Isola alle 20:40")[0]
        self.assertIn("Esci alle 20:10", text)
        self.assertIn("arrivi alle 20:34", text)
        self.assertIn("Casa → Isola, stasera", text)
        self.assertEqual(self.routes.asked[-1], ("plan", "Casa", "ISOLA", at(20, 40), True))

    def test_delay_unknown_is_said_and_never_called_on_time(self):
        text, _ = self.say("Isola alle 20:40")[0]
        self.assertIn("ritardo non ancora noto", text)
        self.assertNotIn("in orario", text)

    def test_a_late_train_changes_the_choice(self):
        self.trains.trains = {885: live(12, number=885, planned=at(20, 23)), 883: live(0)}
        text, _ = self.say("Isola alle 20:40")[0]
        self.assertIn("Esci alle 20:00", text)
        self.assertIn("in orario", text)

    def test_delays_are_not_asked_for_far_ahead(self):
        self.trains.trains = {883: live(30), 885: live(30)}
        self.clock.t = at(12)
        text, _ = self.say("Isola alle 20:40")[0]
        self.assertNotIn("+30", text)
        self.assertNotIn("non ancora noto", text)

    def test_too_late_for_that_hour_offers_the_first_possible(self):
        self.clock.t = at(20, 5)
        self.routes.trips = [usual_trip(20, 0)]
        first = self.routes.plan
        self.routes.plan = lambda a, b, when, arrive, **k: first(a, b, when, arrive) if arrive else [usual_trip(20, 8)]
        text, _ = self.say("Isola alle 20:25")[0]
        self.assertIn("non ci arrivi", text)
        self.assertIn("Esci alle 20:08", text)

    def test_walk_to_the_home_stop_counts(self):
        self.say("/casa 6")
        text, _ = self.say("Isola alle 20:40")[0]
        self.assertIn("Esci alle 20:04", text)
        self.say("Isola")
        self.assertEqual(self.routes.asked[-1][3:], (at(19, 36), False))
        self.app.position(45.5, 9.2)
        self.say("torno a casa")
        self.assertEqual(self.routes.asked[-1][3], at(19, 30))      # the walk is at the other end

    def test_place_names_cannot_inject_html(self):
        self.routes.places["x"] = [Place("<b>Bar & Co", 45.5, 9.2, "Milano")]
        text, _ = self.say("x alle 20:40")[0]
        self.assertIn("&lt;b&gt;Bar &amp; Co", text)

    def test_wrong_words(self):
        self.assertIn("A che ora?", self.say("Isola alle 25")[0][0])
        self.assertIn("A che ora?", self.say("Isola domani")[0][0])
        self.assertIn("Dove vuoi andare", self.say("")[0][0])
        self.assertIn("Non trovo «Atlantide»", self.say("Atlantide")[0][0])
        self.assertIn("stesso posto", self.say("da Isola a Isola")[0][0])

    def test_service_down(self):
        self.routes.down = Unavailable("Transitous")
        self.assertIn("Transitous non risponde", self.say("Isola")[0][0])
        self.assertIn("Transitous non risponde", self.say("/partenze")[0][0])

    # ---------- unclear places ----------
    def test_an_unclear_place_is_asked_once(self):
        self.routes.clear = False
        self.routes.places["centro"] = [ISOLA, BOVISA]
        replies = self.say("centro alle 20:40")
        self.assertEqual(self.labels(replies), ["Isola · Milano", "Bovisa · Milano"])
        text, _ = self.press(replies, "Bovisa · Milano")[0]
        self.assertIn("Casa → Bovisa", text)
        self.assertIn("Casa → Bovisa", self.say("Centro alle 20:40")[0][0])

    def test_both_places_unclear(self):
        self.routes.clear = False
        replies = self.press(self.say("da Isola a Bovisa alle 20:40"), "Isola · Milano")
        text, _ = self.press(replies, "Bovisa · Milano")[0]
        self.assertIn("Isola → Bovisa", text)

    def test_another_place(self):
        self.routes.places["isola"] = [ISOLA, BOVISA]
        replies = self.press(self.say("Isola alle 20:40"), "Altro posto")
        text, _ = self.press(replies, "Bovisa · Milano")[0]
        self.assertIn("Casa → Bovisa", text)

    # ---------- where you are ----------
    def test_position_is_rounded_and_lasts_half_an_hour(self):
        self.app.position(45.123456, 9.987654)
        spot = self.app.spot[0]
        self.assertEqual((spot.lat, spot.lon), (45.123, 9.988))
        self.assertIn("La tua posizione → Isola", self.say("Isola alle 20:40")[0][0])
        self.clock.t += timedelta(minutes=31)
        self.assertIn("Casa → Isola", self.say("Isola alle 21")[0][0])

    def test_going_home_starts_where_you_went(self):
        self.assertIn("Da dove parti", self.say("torno a casa")[0][0])
        self.say("Isola")                                          # there at 20:24
        text = self.say("torno a casa")[0][0]
        self.assertIn("Isola → Casa", text)
        self.assertIn("contando che ci arrivi alle 20:24", text)
        self.assertEqual(self.routes.asked[-1][3:], (at(20, 24), False))      # not before getting there
        self.say("torno a casa alle 23:50")
        self.assertEqual(self.routes.asked[-1][3:], (at(23, 50), True))
        self.clock.t = at(21)
        self.routes.trips = [usual_trip(21, 5)]
        self.assertIn("l'ultimo posto dove andavi", self.say("torno a casa")[0][0])
        self.assertEqual(self.routes.asked[-1][3:], (at(21), False))
        self.clock.t = at(12, day=25)
        self.assertIn("Da dove parti", self.say("torno a casa")[0][0])

    # ---------- buttons ----------
    def test_other_trips(self):
        first = self.say("Isola alle 20:40")
        text, rows = self.press(first, "Altri percorsi")[0]
        self.assertIn("20:00 → 20:24", text)
        self.assertIn("Esci alle 20:00", self.app.tap(rows[0][0][1])[0][0])

    def test_last_ride_home(self):
        self.routes.last_trip = usual_trip(23, 50)
        text, _ = self.press(self.say("Isola alle 20:40"), "Ultimo per tornare")[0]
        self.assertIn("Isola → Casa", text)
        self.assertIn("23:50", text)
        self.assertEqual(self.routes.asked[-1], ("last", "ISOLA", "Casa", at(20, 40)))
        self.routes.last_trip = None
        self.assertIn("Non trovo un ultimo", self.press(self.say("Isola alle 20:40"), "Ultimo per tornare")[0][0])

    def test_old_buttons_do_nothing(self):
        old = self.say("Isola alle 20:40")
        self.say("Bovisa alle 20:40")
        self.assertIn("vecchia", self.press(old, "Avvisami")[0][0])
        self.assertIsNone(self.store.get("follow"))
        for junk in ("", "follow", "pick:1:0", "show:x:99", "more:", "boh:1"):
            self.assertIn("vecchia", self.app.tap(junk)[0][0])

    def test_follow_and_stop(self):
        text = self.press(self.say("Isola alle 20:40"), "Avvisami")[0][0]
        self.assertIn("alle 20:00, 10 minuti prima", text)
        self.assertEqual(unpack(self.store.get("follow")["trip"]).leave, at(20, 10))
        self.assertIn("non seguo più", self.say("/basta")[0][0])
        self.assertIsNone(self.store.get("follow"))
        self.assertIn("Non sto seguendo", self.say("/basta")[0][0])

    def test_a_trip_survives_the_database(self):
        self.assertEqual(unpack(pack(usual_trip())), usual_trip())

    # ---------- departures and delays ----------
    def test_departures(self):
        self.routes.soon = [Departure("S3", "SUBURBAN", "Saronno", at(19, 25), CADORNA, 881),
                            Departure("S3", "SUBURBAN", "Saronno", at(19, 40), CADORNA, 883),
                            Departure("1", "SUBWAY", "sesto 1 maggio fs", at(19, 33))]
        self.trains.boards = {"S01066": [Board(881, "SARONNO", at(19, 25), 7, True), Board(883, "SARONNO", at(19, 40), None, False)]}
        text, _ = self.say("/partenze")[0]
        self.assertIn("<b>M1</b> Sesto 1 Maggio FS: 19:33", text)
        self.assertIn("19:25 (+7), 19:40", text)            # late, so it can still be caught
        self.trains.boards = {"S01066": Unavailable("ViaggiaTreno")}
        text, _ = self.say("/partenze")[0]
        self.assertNotIn("19:25", text)
        self.assertIn("ora non si leggono", text)

    def test_delays_page(self):
        self.assertIn("appena iniziato", self.say("/ritardi")[0][0])
        for day, delay in ((21, 0), (22, 9), (23, 2)):
            self.store.save_run(at(8, 0, day).date(), 883, "S01066", "S3", "SARONNO", at(8, 0, day), delay)
        text, _ = self.say("/ritardi")[0]
        self.assertIn("<b>S3</b> Saronno: 33% con almeno 5 min di ritardo (su 3)", text)

    def test_the_usual_delay_is_shown(self):
        for day in range(1, 13):
            self.store.save_run(at(8, 0, day).date(), 885, "S01066", "S3", "SARONNO", at(8, 0, day), 4)
        self.assertIn("di solito +4 min", self.say("Isola alle 20:40")[0][0])


if __name__ == "__main__":
    unittest.main()
