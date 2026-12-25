import os
import tempfile
import unittest
from datetime import timedelta

from quando_esco.app import KEEP, App, command, pack, unpack
from quando_esco.lang import en, it
from quando_esco.model import Departure, Place, Unavailable
from quando_esco.store import Store
from quando_esco.trains import Board, Stop, Train
from tests.helpers import BOVISA, CADORNA, HOME, ISOLA, Clock, FakeRoutes, FakeTrains, at, shifted, usual_trip


def live(delay, cancelled=False, number=883, planned=None):
    stop = Stop("S01066", planned or at(20, 13), delay, False, False)
    return Train(number, delay, cancelled, {"S01066": stop}, at(19, 50))


class Base(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store = Store(os.path.join(folder.name, "x.db"))
        self.addCleanup(self.store.close)
        self.store.set("lang", "it")
        self.routes, self.trains, self.clock = FakeRoutes(), None, Clock(at(19, 30))
        self.trains = FakeTrains(self.clock)
        self.routes.places = {"isola": [ISOLA], "bovisa": [BOVISA], "duomo": [HOME]}
        self.routes.trips = [usual_trip(20, 0), usual_trip(20, 10, 885)]
        self.app = App(self.store, self.routes, self.trains, HOME, 250, ["S01066"], self.clock)

    def ask(self, text):
        """One message, one answer."""
        [reply] = self.app.text(text)
        self.check(reply)
        return reply

    def press(self, reply, label):
        """The first answer to a tap; the others end up in self.more."""
        data = next((d for row in reply.buttons for name, d in row if name == label), None)
        self.assertIsNotNone(data, f"no {label!r} in {self.labels(reply)}")
        first, *self.more = self.app.tap(data)
        for r in (first, *self.more):
            self.check(r)
        return first

    def check(self, reply):
        """What Telegram would refuse."""
        for row in reply.buttons:
            self.assertTrue(row)
            for label, data in row:
                self.assertTrue(label)
                self.assertLessEqual(len(data.encode()), 64)
        self.assertLess(len(reply.toast), 200)

    def labels(self, reply):
        return [name for row in reply.buttons for name, _ in row]

    def planned(self):
        """The last request for a route: (from, to, when, arrive by then?)."""
        return [a for a in self.routes.asked if a[0] == "plan"][-1][1:]


class TripTest(Base):
    def test_the_best_trip_is_the_one_that_leaves_last_and_still_arrives(self):
        text = self.ask("Isola alle 20:40").text
        self.assertIn("<b>Esci alle 20:10</b> (tra 40 min)", text)
        self.assertIn("Arrivi alle <b>20:34</b>", text)
        self.assertIn("Casa → Isola · 24 min · 1 cambio", text)
        self.assertEqual(self.planned(), ("@home", "ISOLA", at(20, 40), True))

    def test_the_steps_read_like_a_timetable(self):
        text = self.ask("Isola alle 20:40").text
        steps = text[text.index("🚶"):text.index("⚠️")].strip().splitlines()
        self.assertEqual(steps, ["🚶 2 min a piedi", "🚇 <b>M1</b>", "      20:12  Duomo M1", "      20:17  Cadorna FN M1",
                                 "🚶 2 min a piedi", "🚆 <b>S3</b> · ritardo non ancora noto", "      20:23  Milano Cadorna",
                                 "      20:30  Milano Bovisa Politecnico", "🚶 4 min a piedi"])

    def test_delay_unknown_is_said_and_never_called_on_time(self):
        text = self.ask("Isola alle 20:40").text
        self.assertIn("ritardo non ancora noto", text)
        self.assertNotIn("in orario", text)

    def test_metro_is_never_shown_as_live(self):
        self.assertIn("è solo l'orario previsto", self.ask("Isola alle 20:40").text)

    def test_a_late_train_changes_the_choice(self):
        self.trains.trains = {885: live(12, number=885, planned=at(20, 23)), 883: live(0)}
        text = self.ask("Isola alle 20:40").text
        self.assertIn("Esci alle 20:00", text)
        self.assertIn("in orario", text)

    def test_delays_are_not_asked_for_far_ahead(self):
        self.trains.trains = {883: live(30), 885: live(30)}
        self.clock.t = at(12)
        text = self.ask("Isola alle 20:40").text
        self.assertNotIn("+30", text)
        self.assertNotIn("non ancora noto", text)
        self.assertNotIn("tra 4", text)          # nor "in 490 min"

    def test_too_late_for_that_hour_offers_the_first_possible(self):
        self.clock.t = at(20, 5)
        self.routes.trips = [usual_trip(20, 0)]
        first = self.routes.plan
        self.routes.plan = lambda a, b, when, arrive, **k: first(a, b, when, arrive) if arrive else [usual_trip(20, 8)]
        text = self.ask("Isola alle 20:25").text
        self.assertIn("Per le 20:25 non ci arrivi", text)
        self.assertIn("Esci alle 20:08", text)

    def test_walk_to_the_home_stop_counts(self):
        self.ask("/casa 6")
        self.assertIn("Esci alle 20:04", self.ask("Isola alle 20:40").text)
        self.ask("Isola")
        self.assertEqual(self.planned()[2:], (at(19, 36), False))
        self.app.position(45.5, 9.2)
        self.ask("torno a casa")
        self.assertEqual(self.planned()[2], at(19, 30))      # the walk is at the other end

    def test_place_names_cannot_inject_html(self):
        self.routes.places["x"] = [Place("<b>Bar & Co", 45.5, 9.2, "Milano")]
        reply = self.ask("x alle 20:40")
        self.assertIn("&lt;b&gt;Bar &amp; Co", reply.text)
        self.assertNotIn("<b>Bar", self.press(self.press(reply, it.B_MORE), it.B_SAVE).text.replace("<b>&lt;", ""))
        self.assertNotIn("<x>", self.ask("<x> alle 20:40").text)

    def test_no_trip_offers_another_hour(self):
        self.routes.trips = []
        reply = self.ask("Isola alle 20:40")
        self.assertIn("Non trovo mezzi da Casa a Isola a quell'ora.\n", reply.text)
        self.routes.trips = [usual_trip(22, 0)]
        self.assertIn("Esci alle 22:00", self.press(reply, "23:00").text)

    def test_a_ride_days_later_is_not_an_answer(self):
        """The timetable of a day can be missing: the source then answers with the first day it knows."""
        rides = [usual_trip(23, 0), shifted(usual_trip(23, 0), timedelta(days=3))]
        self.routes.plan = lambda a, b, when, arrive: [t for t in rides if (t.arrive <= when if arrive else t.leave >= when)]
        card = self.ask("Isola")
        self.assertIn("Esci alle 23:00", card.text)
        self.assertRegex(self.ask("Isola alle 23:10").text, "(?s)Per le 23:10 non ci arrivi.*Esci alle 23:00")
        self.clock.t = at(23, 30)
        for question in ("Isola", "Isola alle 23:50"):
            reply = self.ask(question)
            self.assertIn("Non trovo mezzi da Casa a Isola", reply.text)
            self.assertIn("La prima corsa che vedo parte dom 27/12 alle 23:00", reply.text)
        self.assertEqual(self.app.trips(HOME, ISOLA, at(23, 30), False), [])        # nor for the way back from a lesson
        self.assertIn("La prima corsa che vedo", self.press(self.press(card, it.B_MORE), it.B_REFRESH).toast)
        self.clock.t = at(23, 1, 26)
        self.assertIn("Esci domani alle 23:00", self.ask("Isola").text)

    def test_a_timetable_that_is_not_out_yet(self):
        """Without metro and buses there may still be trains: a trip is found, but not the right one."""
        line = "Alla fermata di casa non vedo corse"
        self.assertNotIn(line, self.ask("Isola alle 20:40").text)
        self.routes.unknown = {at(8, 0, 26).date()}
        self.assertIn(f"⚠️ {line} sab 26/12: forse gli orari non sono ancora usciti", self.ask("Isola sabato alle 20:40").text)
        self.assertNotIn(line, self.ask("Isola domani alle 20:40").text)
        card = self.ask("da Isola a casa sabato alle 20:40")
        runs = [x for x in self.routes.asked if x[0] == "runs"]
        self.assertEqual([x[2].day for x in runs], [24, 26, 25])                    # one question for each day
        self.assertEqual(runs[0][1], HOME.stop_id)
        self.routes.trips = []
        gone = self.ask("Isola sabato alle 20:40").text
        self.assertRegex(gone, f"^Non trovo mezzi da Casa a Isola a quell'ora.\n⚠️ {line} sab 26/12")
        self.assertIn(line, self.press(card, it.B_REFRESH).toast)
        self.routes.unknown, self.routes.trips = set(), [usual_trip(20, 0)]
        self.assertIn(line, self.ask("Isola sabato alle 20:40").text)
        self.clock.t += timedelta(hours=2)                                          # it has come out in the meantime
        self.assertNotIn(line, self.ask("Isola sabato alle 20:40").text)
        self.ask("Isola domani alle 20:40")
        self.assertEqual([x[2].day for x in self.routes.asked if x[0] == "runs"], [24, 26, 25, 26])      # one that is out stays out

    def test_a_timetable_is_looked_at_only_when_it_matters(self):
        self.routes.unknown = {at(8).date(), at(8, 0, 25).date()}
        self.routes.places["empoli"], self.routes.places["pisa"] = [Place("Empoli", 43.72, 10.95, "Toscana")], [Place("Pisa", 43.72, 10.4, "Toscana")]
        self.assertNotIn("non vedo corse", self.ask("da Empoli a Pisa alle 20:40").text)      # not where home is
        self.assertIn("non vedo corse:", self.ask("partenze casa").text)
        self.assertIn("non vedo corse:", self.ask("Isola alle 20:40").text)
        self.assertEqual(len([x for x in self.routes.asked if x[0] == "runs"]), 1)
        self.routes.runs = lambda *a: self.fail("asked without a stop")
        self.app.given = Place("@home", 45.4642, 9.19)
        self.ask("Isola domani alle 20:40")

        def down(*a):
            raise Unavailable("Transitous")
        self.app.given, self.routes.runs = HOME, down
        self.assertNotIn("non vedo corse", self.ask("Isola domani alle 20:40").text)          # nobody knows: nothing to say

    def test_an_hour_gone_by_means_now(self):
        self.app.look(HOME, ISOLA, at(19, 0), False)
        self.assertEqual(self.planned()[2:], (at(19, 30), False))

    def test_the_days_atm_stops_early(self):
        self.assertNotIn("ATM", self.ask("Isola alle 20:40").text)
        self.assertNotIn("ATM", self.ask("/partenze").text)
        self.clock.t = at(17, 0, 25)
        card = self.ask("Isola alle 20:40")
        self.assertIn(it.EARLY[12, 25], card.text)
        self.routes.last_trip = shifted(usual_trip(19, 10), timedelta(days=1))
        self.assertIn(it.EARLY[12, 25], self.press(card, it.B_LAST).text)
        self.routes.trips, self.routes.last_trip = [], None
        self.assertIn(it.EARLY[12, 25], self.press(card, it.B_LAST).text)
        self.assertIn(it.EARLY[12, 25], self.press(card.__class__(buttons=[[("x", f"refresh:{self.app.count - 1}")]]), "x").toast)
        self.assertIn(it.EARLY[12, 25], self.ask("Isola alle 20:40").text)
        self.assertEqual(self.ask("/partenze").text, f"{it.NO_DEPARTURES}\n\n{it.EARLY[12, 25]}")
        self.routes.soon = [Departure("S3", "SUBURBAN", "Saronno", at(19, 25, 25), CADORNA, 883)]
        self.assertIn(it.EARLY[12, 25], self.ask("/partenze").text)
        self.routes.places["empoli"] = [Place("Empoli", 43.72, 10.95, "Toscana")]
        self.assertNotIn("ATM", self.ask("partenze Empoli").text)                    # not its business
        self.clock.t = at(1, 0, 26)
        self.assertIn(it.EARLY[12, 25], self.ask("Isola").text)                      # the night after belongs to that day
        self.clock.t = at(7, 0, 26)
        self.assertNotIn("ATM", self.ask("Isola").text)
        self.clock.t = at(12).replace(year=2027, month=5, day=1)
        self.assertIn(it.EARLY[5, 1], self.ask("Isola").text)

    def test_the_usual_delay_is_shown(self):
        for day in range(1, 13):
            self.store.save_run(at(8, 0, day).date(), 885, "S01066", "S3", "SARONNO", at(8, 0, day), 4)
        self.assertIn("di solito +4 min", self.ask("Isola alle 20:40").text)

    def test_a_trip_survives_the_database(self):
        self.assertEqual(unpack(pack(usual_trip())), usual_trip())


class TalkTest(Base):
    """What was already said doesn't have to be said again."""

    def test_only_the_hour_changes_the_last_trip(self):
        self.ask("Isola alle 20:40")
        for text, when in (("alle 22", at(22)), ("e alle 21?", at(21)), ("23", at(23)), ("21:30", at(21, 30)), ("at 10pm", at(22))):
            self.ask(text)
            self.assertEqual(self.planned(), ("@home", "ISOLA", when, True), text)

    def test_only_the_start_changes_the_last_trip(self):
        self.ask("Isola alle 20:40")
        self.assertIn("Bovisa → Isola", self.ask("da Bovisa").text)
        self.assertEqual(self.planned()[2:], (at(20, 40), True))

    def test_the_same_hour_tomorrow(self):
        self.ask("Isola alle 20:40")
        self.routes.trips = [usual_trip(20, 0)]
        self.ask("e domani?")
        self.assertEqual(self.planned()[2], at(20, 40, 25))
        self.ask("alle 9")                                    # still tomorrow
        self.assertEqual(self.planned()[2], at(9, 0, 25))
        self.ask("Bovisa alle 21")                            # a new question is about today
        self.assertEqual(self.planned()[2], at(21))

    def test_a_day_without_an_hour_asks_only_that(self):
        reply = self.ask("Isola domani")
        self.assertIn("<b>Isola</b> domani: a che ora", reply.text)
        self.assertEqual([a for a in self.routes.asked if a[0] == "plan"], [])
        self.routes.trips = [usual_trip(20, 0)]
        card = self.press(reply, "9:00")
        self.assertTrue(card.edit)
        self.assertEqual(self.planned()[2:], (at(9, 0, 25), True))
        self.ask("Bovisa domani")
        self.ask("8 e mezza".replace(" e mezza", ":30"))      # or written
        self.assertEqual(self.planned(), ("@home", "Bovisa", at(8, 30, 25), True))

    def test_in_the_evening_eight_is_twenty(self):
        reply = self.ask("Isola domani sera")
        self.assertEqual(self.labels(reply)[:2], ["17:00", "18:00"])
        self.ask("8")
        self.assertEqual(self.planned()[2], at(20, 0, 25))

    def test_only_an_hour_asks_the_place(self):
        reply = self.ask("alle 20:40")
        self.assertIn("20:40", reply.text)
        self.assertIn("Dove vuoi andare", reply.text)
        self.ask("Isola")
        self.assertEqual(self.planned(), ("@home", "ISOLA", at(20, 40), True))

    def test_an_unknown_place_keeps_the_rest(self):
        self.assertIn("Non trovo «Atlantide»", self.ask("Atlantide alle 20:40").text)
        self.ask("Isola")
        self.assertEqual(self.planned()[1:3], ("ISOLA", at(20, 40)))

    def test_an_unfinished_question_is_forgotten(self):
        self.ask("alle 20:40")
        self.clock.t += timedelta(minutes=11)
        self.ask("Isola")
        self.assertEqual(self.planned()[2:], (at(19, 41), False))
        self.clock.t = at(8, 0, 25)
        self.assertIn("Dove vuoi andare", self.ask("alle 9").text)      # yesterday's trip isn't "the last one" any more

    def test_an_hour_already_gone(self):
        reply = self.ask("Isola oggi alle 9")
        self.assertIn("già passata", reply.text)
        self.assertNotIn("9:00", self.labels(reply))
        self.assertIn(it.B_TOMORROW, self.labels(reply))

    def test_change_the_hour_with_a_tap(self):
        card = self.ask("Isola alle 20:40")
        hours = self.press(self.press(card, it.B_MORE), it.B_HOUR)
        self.assertTrue(hours.edit)
        self.assertEqual(self.labels(hours), ["20:00", "21:00", "22:00", "23:00", it.B_NOW, it.B_TOMORROW, it.B_BACK])
        self.assertIn("Esci alle 20:10", self.press(hours, it.B_BACK).text)
        hours = self.press(self.press(card, it.B_MORE), it.B_HOUR)
        tomorrow = self.press(hours, it.B_TOMORROW)
        self.assertIn("domani", tomorrow.text)
        self.routes.trips = [usual_trip(20, 0)]
        self.press(tomorrow, "14:00")
        self.assertEqual(self.planned()[2:], (at(14, 0, 25), True))
        hours = self.press(self.press(card, it.B_MORE), it.B_HOUR)
        self.press(hours, it.B_NOW)
        self.assertEqual(self.planned()[2:], (at(19, 30), False))

    def test_late_in_the_evening_there_is_still_something_to_tap(self):
        self.clock.t = at(23, 30)
        self.assertEqual(self.labels(self.ask("Isola stasera")), [it.B_NOW, it.B_TOMORROW])

    def test_small_talk(self):
        for text in ("ciao", "Ciao!", "hello", "Buonasera."):
            self.assertIn("Dove andiamo", self.ask(text).text)
        self.assertIn("Di niente", self.ask("grazie mille!").text)
        self.assertEqual(self.routes.asked, [])               # nobody looked for a place called "ciao"
        for text in ("?", "👍", "allora"):
            self.assertIn("Dove vuoi andare", self.ask(text).text)

    def test_wrong_words(self):
        self.assertIn("non esiste", self.ask("Isola alle 25").text)
        self.assertIn("stesso posto", self.ask("da Isola a Isola").text)

    def test_a_service_down_can_be_tried_again_without_writing(self):
        self.routes.down = Unavailable("Transitous")
        reply = self.ask("Isola alle 20:40")
        self.assertIn("Transitous non risponde", reply.text)
        self.assertIn("non risponde", self.press(reply, it.B_RETRY).text)
        self.routes.down = None
        card = self.press(reply, it.B_RETRY)
        self.assertIn("Esci alle 20:10", card.text)
        self.assertTrue(card.edit)


class PlaceTest(Base):
    def test_an_unclear_place_is_asked_once(self):
        self.routes.clear = False
        self.routes.places["centro"] = [ISOLA, BOVISA]
        reply = self.ask("centro alle 20:40")
        self.assertEqual(self.labels(reply), ["Isola · Milano", "Bovisa · Milano"])
        self.assertIn("Casa → Bovisa", self.press(reply, "Bovisa · Milano").text)
        self.assertIn("Casa → Bovisa", self.ask("Centro alle 20:40").text)

    def test_both_places_unclear(self):
        self.routes.clear = False
        reply = self.press(self.ask("da Isola a Bovisa alle 20:40"), "Isola · Milano")
        self.assertIn("Isola → Bovisa", self.press(reply, "Bovisa · Milano").text)

    def test_another_place_with_that_name(self):
        self.routes.places["isola"] = [ISOLA, BOVISA]
        which = self.press(self.press(self.ask("Isola alle 20:40"), it.B_MORE), it.B_WRONG)
        self.assertIn("Casa → Bovisa", self.press(which, "Bovisa · Milano").text)

    def test_position_is_rounded_and_lasts_half_an_hour(self):
        [reply] = self.app.position(45.123456, 9.987654)
        self.assertIn(it.MENU_HOME, self.labels(reply))
        spot = self.app.spot[0]
        self.assertEqual((spot.lat, spot.lon), (45.123, 9.988))
        self.assertIn("La tua posizione → Isola", self.ask("Isola alle 20:40").text)
        self.clock.t += timedelta(minutes=31)
        self.assertIn("Casa → Isola", self.ask("Isola alle 20:40").text)

    def test_going_home_starts_where_you_went(self):
        self.ask("Isola")                                          # there at 20:24
        text = self.ask("torno a casa").text
        self.assertIn("Isola → Casa", text)
        self.assertIn("contando che ci arrivi alle 20:24", text)
        self.assertEqual(self.planned()[2:], (at(20, 24), False))      # not before getting there
        self.ask("torno a casa alle 23:50")
        self.assertEqual(self.planned()[2:], (at(23, 50), True))
        self.clock.t = at(21)
        self.routes.trips = [usual_trip(21, 5)]
        self.assertIn("l'ultimo posto dove andavi", self.ask("🏠 Casa").text)
        self.assertEqual(self.planned()[2:], (at(21), False))
        self.clock.t = at(12, day=25)
        self.assertIn("Da dove parti", self.ask("torno a casa").text)

    def test_where_from_can_be_written_tapped_or_sent(self):
        self.assertIn("Da dove parti", self.ask("torno a casa").text)
        self.assertIn("Isola → Casa", self.ask("Isola").text)
        self.store.set("stay", None)
        reply = self.ask("torno a casa")
        self.assertEqual(self.labels(reply), [])                   # nowhere else has been yet
        [card] = self.app.position(45.5, 9.2)
        self.assertIn("La tua posizione → Casa", card.text)
        self.app.spot = None
        self.ask("Bovisa")
        self.store.set("stay", None)
        reply = self.ask("torno a casa")
        self.assertIn("Bovisa → Casa", self.press(reply, "Bovisa").text)

    def test_save_a_place_and_use_its_name(self):
        card = self.ask("Bovisa alle 20:40")
        question = self.press(self.press(card, it.B_MORE), it.B_SAVE)
        self.assertIn("Come lo chiamo", question.text)
        self.assertIn("non va bene", self.ask("casa").text)        # a word with a meaning
        self.assertIn("non va bene", self.ask("x" * 31).text)
        self.assertIn("uni alle 9", self.ask("Uni").text.lower())
        self.routes.places.clear()
        self.assertIn("Casa → Bovisa", self.ask("uni alle 20:40").text)
        self.assertNotIn(it.B_SAVE, self.labels(self.press(card, it.B_MORE)))       # already saved
        places = self.ask("⭐ Posti")
        self.assertEqual(self.labels(places), ["⭐ Uni", it.B_REMOVE])
        self.assertIn("Casa → Bovisa", self.press(places, "⭐ Uni").text)
        left = self.press(self.press(places, it.B_REMOVE), "❌ Uni")
        self.assertIn("Qui trovi i posti", left.text)
        self.assertEqual(self.labels(left), ["Bovisa"])            # still one of the last ones
        self.assertIn("Non trovo", self.ask("uni alle 20:40").text)

    def test_a_question_instead_of_a_name(self):
        self.press(self.press(self.ask("Bovisa alle 20:40"), it.B_MORE), it.B_SAVE)
        self.assertIn("Casa → Isola", self.ask("Isola alle 20:40").text)
        self.assertEqual(self.app.saved(), [])
        cancel = self.press(self.press(self.ask("Bovisa alle 20:40"), it.B_MORE), it.B_SAVE)
        self.press(cancel, it.B_CANCEL)
        self.assertIn("Casa → Isola", self.ask("Isola").text)
        self.assertEqual(self.app.saved(), [])

    def test_the_last_places_are_offered(self):
        self.ask("Isola")
        self.ask("Bovisa")
        self.ask("Isola")
        reply = self.ask("ciao")
        self.assertEqual(self.labels(reply), ["Isola", "Bovisa"])
        self.assertIn("Casa → Bovisa", self.press(reply, "Bovisa").text)


class ButtonTest(Base):
    def test_few_buttons_and_the_rest_behind_one(self):
        card = self.ask("Isola alle 20:40")
        self.assertEqual(self.labels(card), [it.B_FOLLOW, it.B_OTHERS, it.B_LAST, it.B_MORE])
        self.assertFalse(card.edit)
        more = self.press(card, it.B_MORE)
        self.assertEqual((more.edit, more.text), (True, card.text))
        self.assertEqual(self.labels(more), [it.B_HOUR, it.B_REFRESH, it.B_SAVE, it.B_WRONG, it.B_BACK])
        self.assertEqual(self.labels(self.press(more, it.B_BACK)), self.labels(card))

    def test_other_trips(self):
        others = self.press(self.ask("Isola alle 20:40"), it.B_OTHERS)
        self.assertEqual(self.labels(others), ["20:00 → 20:24 · M1 → S3", it.B_BACK])
        shown = self.press(others, "20:00 → 20:24 · M1 → S3")
        self.assertIn("Esci alle 20:00", shown.text)
        self.assertTrue(others.edit and shown.edit)

    def test_refresh_reads_the_delays_again(self):
        self.trains.trains = {883: live(0), 885: live(0, number=885, planned=at(20, 23))}
        card = self.ask("Isola alle 20:40")
        self.trains.trains[885] = live(4, number=885, planned=at(20, 23))
        self.clock.t = at(19, 40)
        new = self.press(self.press(card, it.B_MORE), it.B_REFRESH)
        self.assertIn("+4 min", new.text)
        self.assertIn("Ritardi letti alle 19:40", new.text)
        self.assertTrue(new.edit and new.toast)
        self.routes.trips = []
        gone = self.press(card.__class__(buttons=[[("x", self.press(card, it.B_MORE).buttons[0][1][1])]]), "x")
        self.assertEqual((gone.text, gone.edit), ("", False))            # the card stays, a short note says why
        self.assertIn("Non trovo mezzi", gone.toast)

    def test_last_ride_home(self):
        self.routes.last_trip = usual_trip(23, 50)
        card = self.ask("Isola alle 20:40")
        last = self.press(card, it.B_LAST)
        self.assertFalse(last.edit)
        self.assertIn("Isola → Casa", last.text)
        self.assertIn("Esci alle 23:50", last.text)
        self.assertEqual(self.routes.asked[-1], ("last", "ISOLA", "@home", at(20, 40)))
        self.press(last, it.B_FOLLOW)                                   # it can be followed
        self.assertEqual(unpack(self.store.get("follow")["trip"]).leave, at(23, 50))
        self.assertIn("23:50", self.press(last, it.B_REFRESH).text)     # and stays the last one
        self.ask("alle 22")
        self.assertEqual(self.planned()[1], "ISOLA")                    # the talk is still about going there
        self.routes.last_trip = None
        self.assertIn("Non trovo un ultimo", self.press(card, it.B_LAST).text)

    def test_buttons_of_older_answers_still_work(self):
        old = self.ask("Isola alle 20:40")
        self.ask("Bovisa alle 20:40")
        self.assertIn("Isola", self.press(old, it.B_OTHERS).text)
        for _ in range(KEEP):
            self.ask("Bovisa alle 20:40")
        gone = self.press(old, it.B_OTHERS)
        self.assertEqual((gone.text, gone.edit, gone.toast), ("", False, it.OLD))

    def test_unknown_taps_change_nothing(self):
        self.ask("Isola alle 20:40")
        n = self.app.question.number
        for junk in ("", "follow", "follow:", "pick:1:0", f"show:{n}:99", "more:", "boh:1", "go:1:0", "go:x:y", "from:1:0", "hour:1:9",
                     "now:1", "day:1:1", "again:", "lang:xx", "walk:99", "remind:7", "first:x", "forget:1:0", "near:9:0", "show:²:²", "lock:1",
                     f"trip{n}:1", "text:1", "__init__:1"):
            with self.subTest(junk=junk):
                self.assertEqual([(r.text, r.toast) for r in self.app.tap(junk)], [("", it.OLD)])
        self.assertIsNone(self.store.get("follow"))

    def test_follow_and_stop(self):
        card = self.ask("Isola alle 20:40")
        followed = self.press(card, it.B_FOLLOW)
        self.assertIn("Ti scrivo alle 20:00, 10 min prima", followed.text)
        self.assertTrue(followed.edit and followed.toast)
        self.assertEqual(unpack(self.store.get("follow")["trip"]).leave, at(20, 10))
        seen = self.ask("/viaggio")
        self.assertIn("Esci alle 20:10", seen.text)
        self.assertTrue(self.press(seen, it.B_REFRESH).edit)
        stopped = self.press(followed, it.B_STOP)
        self.assertIn(it.B_FOLLOW, self.labels(stopped))
        self.assertIsNone(self.store.get("follow"))
        self.press(card, it.B_FOLLOW)
        self.assertIn("non ti avviso più", self.ask("/basta").text)
        self.assertIn("Non sto seguendo", self.ask("/basta").text)
        self.assertIn("Non sto seguendo", self.ask("/viaggio").text)


class SettingsTest(Base):
    def test_the_first_time_it_asks_the_language_then_the_walk(self):
        self.store.set("lang", None)
        hello = self.ask("/start")
        self.assertIn("lingua", hello.text)
        self.assertIn("language", hello.text)
        self.assertTrue(self.press(hello, "English").edit)
        help_, walk = self.more
        self.assertEqual((help_.text, help_.menu), (en.HELP, True))
        self.assertIn("5 min", self.press(walk, "5").text)
        self.assertEqual((self.app.language, self.app.walk), ("en", 5))
        self.assertEqual(self.ask("/start").text, en.HELP)

    def test_change_the_language(self):
        self.store.set("walk", 3)
        choose = self.press(self.ask("/impostazioni"), it.B_LANGUAGE)
        changed = self.press(choose, "English")
        self.assertIn("Language: <b>English</b>", changed.text)
        self.assertTrue(self.more[0].menu)                          # new fixed buttons, new commands
        self.assertIn(("departures", en.COMMANDS["departures"][1]), self.app.commands())
        self.assertEqual(self.app.menu()[0][0], (en.MENU_HOME, False))
        text = self.ask("Isola at 20:40").text
        for piece in ("Leave at 20:07", "in 37 min", "You arrive at <b>20:34</b>", "Home → Isola", "1 change", "delay not known yet"):
            self.assertIn(piece, text)
        self.assertIn("I can't find “Atlantis”", self.ask("Atlantis").text)

    def test_it_understands_both_whatever_it_speaks(self):
        self.assertIn("Esci alle 20:10", self.ask("Isola at 8:40pm").text)
        self.store.set("lang", "en")
        self.assertIn("Leave at 20:10", self.ask("Isola alle 20:40").text)

    def test_commands_work_in_every_language(self):
        for text, what in (("/partenze", "departures"), ("/departures", "departures"), ("/Partenze@quando_esco_bot", "departures"),
                           ("🚉 Partenze", "departures"), ("departures", "departures"), ("⭐ Places", "places"), ("/viaggio", "trip"),
                           ("/settings", "settings"), ("/lingua", "language"), ("/basta", "stop"), ("stop", "stop"), ("aiuto", "help"),
                           ("/start", "hello"), ("/boh", "help"), ("casa", ""), ("🏠 Casa", ""), ("🏠 Home", ""), ("Isola", "")):
            with self.subTest(text=text):
                self.assertEqual(command(text)[0], what)
        self.assertEqual(command("/casa 5"), ("home", "5"))
        self.assertEqual(command("/home 5"), ("home", "5"))
        self.assertEqual(command("partenze Cadorna"), ("departures", "Cadorna"))

    def test_minutes(self):
        changed = self.press(self.press(self.press(self.ask("/impostazioni"), it.B_HOME), it.B_WALK), "7")
        self.assertIn("a 7 min a piedi", changed.text)
        changed = self.press(self.press(self.press(changed, it.B_BACK), it.B_REMIND), "20")
        self.assertIn("<b>20 min</b> prima", changed.text)
        self.assertIn("Ti scrivo alle 19:43, 20 min prima", self.press(self.ask("Isola alle 20:40"), it.B_FOLLOW).text)
        self.ask("/casa 0")
        self.assertEqual(self.app.walk, 0)
        self.assertIn("a 0 min a piedi", self.ask("/casa").text)
        self.assertIn("a 0 min a piedi", self.ask("/casa 999").text)


class ListTest(Base):
    def setUp(self):
        super().setUp()
        self.routes.soon = [Departure("S3", "SUBURBAN", "Saronno", at(19, 25), CADORNA, 881),
                            Departure("S3", "SUBURBAN", "Saronno", at(19, 40), CADORNA, 883),
                            Departure("1", "SUBWAY", "sesto 1 maggio fs", at(19, 33))]
        self.trains.boards = {"S01066": [Board(881, "SARONNO", at(19, 25), 7, True), Board(883, "SARONNO", at(19, 40), None, False)]}

    def test_departures(self):
        reply = self.ask("/partenze")
        self.assertIn("vicino a casa", reply.text)
        self.assertIn("🚇 <b>M1</b> Sesto 1 Maggio FS\n      <b>19:33</b>", reply.text)
        self.assertIn("🚆 <b>S3</b> Saronno\n      <b>19:25 (+7)</b> · 19:40", reply.text)      # late, so it can still be caught
        self.trains.boards = {"S01066": Unavailable("ViaggiaTreno")}
        again = self.press(reply, it.B_REFRESH)
        self.assertTrue(again.edit)
        self.assertNotIn("19:25", again.text)
        self.assertIn("ora non risponde", again.text)

    def test_a_train_nobody_has_seen_is_not_called_on_time(self):
        self.assertIn("Senza segno è solo l'orario previsto", self.ask("/partenze").text)
        self.trains.boards = {"S01066": [Board(883, "SARONNO", at(19, 40), 1, True)]}
        self.assertIn("19:40 ✓", self.ask("/partenze").text)

    def test_trams_and_buses_are_behind_a_button(self):
        self.assertEqual(self.labels(self.ask("/partenze")), [it.B_REFRESH])       # none here
        self.routes.soon.append(Departure("14", "TRAM", "Cenisio M5", at(19, 50)))
        for reply in (self.ask("/partenze"), self.ask("partenze Bovisa")):
            self.assertNotIn("Tram 14", reply.text)
            road = self.press(reply, it.B_ROAD)
            self.assertIn("🚋 <b>Tram 14</b>", road.text)
            self.assertNotIn("M1", road.text)
            self.assertIn("Tram 14", self.press(road, it.B_REFRESH).text)
            self.assertIn("M1", self.press(road, it.B_RAIL).text)

    def test_departures_somewhere_else(self):
        self.assertIn("vicino a Isola", self.ask("partenze Isola").text)
        self.assertIn(("departures", ISOLA.stop_id), self.routes.asked)
        self.ask("departures from Bovisa")
        self.assertEqual(self.routes.asked[-1], ("departures", (BOVISA.lat, BOVISA.lon)))      # no stop: around the point
        self.assertIn("Non trovo", self.ask("partenze Atlantide").text)
        self.assertIn("vicino a casa", self.ask("partenze casa").text)
        self.app.position(45.5, 9.2)
        reply = self.ask("🚉 Partenze")
        self.assertIn("vicino a te", reply.text)
        self.clock.t += timedelta(hours=1)
        self.press(reply, it.B_REFRESH)
        self.assertEqual(self.routes.asked[-1], ("departures", (45.5, 9.2)))

    def test_departures_when_the_service_is_down(self):
        self.routes.down = Unavailable("Transitous")
        reply = self.ask("/partenze")
        self.assertIn("Transitous non risponde", reply.text)
        self.assertIn("non risponde", self.ask("partenze Isola").text)
        self.routes.down = None
        self.assertIn("vicino a casa", self.press(reply, it.B_RETRY).text)

    def test_delays_page(self):
        self.assertIn("appena iniziato", self.ask("/ritardi").text)
        for day, delay in ((21, 0), (22, 9), (23, 2)):
            self.store.save_run(at(8, 0, day).date(), 883, "S01066", "S3", "SARONNO", at(8, 0, day), delay)
        self.assertIn("🟡 <b>S3</b> Saronno\n      33% con almeno 5 min di ritardo, su 3", self.ask("/ritardi").text)


if __name__ == "__main__":
    unittest.main()
