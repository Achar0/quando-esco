"""Cities, the home of each one, and what the chat says when the sources agree, disagree or are silent."""
import dataclasses
import unittest
from datetime import timedelta
from unittest import mock

from quando_esco.app import App
from quando_esco.hellobus import HelloBus
from quando_esco.model import City, Departure, Place, Reading, Trip, Unavailable
from quando_esco.trains import Board
from tests.helpers import FLORENCE, HOME, HONG_KONG, ISOLA, at, metro, usual_trip, walk
from tests.test_app import Base, live

MILAN_OFFICE = Place("Ufficio", 45.48, 9.2, "Milano")
FLORENCE_DUOMO = Place("Duomo", 43.7731, 11.256, "Firenze")
TUSCAN_HOME = Place("Via Faenza", 43.777, 11.251, "Firenze")


class CityBase(Base):
    def setUp(self):
        super().setUp()
        self.routes.towns = {"firenze": [FLORENCE], "hong kong": [HONG_KONG],
                             "paris": [City("Paris", 48.85, 2.35, "Europe/Paris", "Île-de-France, France"),
                                       City("Paris", 33.66, -95.55, "America/Chicago", "Texas, United States")]}

    def asked(self, kind):
        return [a for a in self.routes.asked if a[0] == kind]


class ChooseTest(CityBase):
    def test_a_name_is_enough(self):
        reply = self.ask("/citta Firenze")
        self.assertIn("vicino a <b>Firenze</b>", reply.text)
        self.assertEqual(self.app.city, FLORENCE)
        self.assertIn("Qui non so dov'è casa", reply.text)

    def test_it_can_be_asked_in_words_and_answered_in_the_next_message(self):
        for text in ("/citta", "città", "cambia città", "change city", "🏙 City"):
            with self.subTest(text=text):
                self.assertIn("Scrivimi la città", self.ask(text).text)
        self.ask("Firenze")
        self.assertEqual(self.app.city.name, "Firenze")

    def test_two_cities_with_the_same_name_are_asked(self):
        reply = self.ask("/citta Paris")
        self.assertEqual(self.labels(reply), ["Paris · Île-de-France, France", "Paris · Texas, United States"])
        self.press(reply, "Paris · Texas, United States")
        self.assertEqual(self.app.city.tz, "America/Chicago")

    def test_a_city_nobody_knows_changes_nothing(self):
        reply = self.ask("/citta Atlantide <b>")
        self.assertIn("«Atlantide &lt;b&gt;»", reply.text)
        self.assertEqual(self.app.city.name, "Milano")
        self.ask("Firenze")                    # still waiting for the name
        self.assertEqual(self.app.city.name, "Firenze")

    def test_a_new_question_isnt_taken_for_a_city(self):
        self.ask("/citta")
        self.assertIn("Isola", self.ask("Isola alle 20:40").text)
        self.assertEqual(self.app.city.name, "Milano")

    def test_an_old_question_about_the_city_is_forgotten(self):
        self.ask("/citta")
        self.clock.t += timedelta(minutes=11)
        self.assertIn("Isola", self.ask("Isola").text)

    def test_staying_is_one_tap(self):
        reply = self.press(self.ask("/citta"), "Resto su Milano")
        self.assertIn("resto su Milano", reply.text)
        self.assertIn("Isola", self.ask("Isola").text)

    def test_going_back_is_one_tap(self):
        self.ask("/citta Firenze")
        self.press(self.ask("/citta"), "Milano")
        self.assertEqual(self.app.city.name, "Milano")
        self.assertEqual(self.app.home, HOME)

    def test_the_service_doesnt_answer(self):
        self.routes.down = Unavailable("Transitous")
        self.assertIn("non risponde", self.ask("/citta Firenze").text)
        self.routes.down = None
        self.ask("Firenze")
        self.assertEqual(self.app.city.name, "Firenze")

    def test_it_survives_a_restart(self):
        self.ask("/citta Firenze")
        again = App(self.store, self.routes, self.trains, HOME, 250, [], self.clock)
        self.assertEqual(again.city, FLORENCE)

    def test_it_says_which_vehicles_have_live_delays(self):
        self.routes.soon = [Departure("14", "BUS", "Careggi", at(19, 40), delay=3, readings=(Reading("Transitous", 3),)),
                            Departure("T1", "TRAM", "Scandicci", at(19, 41)), Departure("REG", "REGIONAL_RAIL", "Pisa", at(19, 50), train=123)]
        text = self.ask("/citta Firenze").text
        self.assertIn("Dal vivo: bus, treni.", text)
        self.assertIn("Solo orario previsto: tram.", text)

    def test_buses_that_only_another_source_sees(self):
        self.routes.soon = [Departure("20", "BUS", "Pilastro", at(19, 40), "it-Emilia-Romagna-TPER-Bologna_303")]
        self.assertIn("Solo orario previsto: bus.", self.ask("/citta Firenze").text)
        app = App(self.store, self.routes, self.trains, HOME, 250, [], self.clock, [HelloBus(get_text=None, now=self.clock)])
        self.assertIn("Dal vivo: bus.", app.text("/citta Firenze")[0].text)

    def test_a_city_without_vehicles_is_admitted(self):
        self.assertIn("forse questa città non è coperta", self.ask("/citta Firenze").text)

    def test_nothing_is_said_about_delays_if_it_couldnt_look(self):
        with mock.patch.object(self.routes, "departures", side_effect=Unavailable("Transitous")):
            text = self.ask("/citta Firenze").text
        self.assertNotIn("non è coperta", text)
        self.assertEqual(self.app.city.name, "Firenze")


class PositionTest(CityBase):
    def test_far_away_it_offers_to_change(self):
        self.routes.town = FLORENCE
        [reply] = self.app.position(43.7731, 11.256)
        self.assertIn("sei a <b>Firenze</b>, e io cerco vicino a <b>Milano</b>", reply.text)
        self.press(reply, "🏙 Passa a Firenze")
        self.assertEqual(self.app.city.name, "Firenze")

    def test_near_it_asks_nothing(self):
        [reply] = self.app.position(45.48, 9.2)
        self.assertIn("Dove vuoi andare", reply.text)
        self.assertEqual(self.asked("city_at"), [])

    def test_in_the_middle_of_the_sea(self):
        [reply] = self.app.position(0, 0)
        self.assertIn("Dove vuoi andare", reply.text)

    def test_it_answers_the_question_about_the_city(self):
        self.routes.town = FLORENCE
        self.ask("/citta")
        self.app.position(43.7731, 11.256)
        self.assertEqual(self.app.city.name, "Firenze")
        self.routes.town = None
        self.ask("/citta")
        [reply] = self.app.position(0, 0)
        self.assertIn("Non riconosco questo posto", reply.text)


class NamesTest(CityBase):
    def test_places_are_looked_for_near_the_city(self):
        self.ask("/citta Firenze")
        self.app.text("Uffizi alle 21")
        self.assertEqual(self.asked("find")[-1], ("find", "Uffizi", (43.7696, 11.2558)))
        self.assertIn("vicino a Firenze", self.ask("Uffizi alle 21").text)

    def test_a_chosen_place_counts_only_in_its_city(self):
        self.routes.places["centro"] = [ISOLA, FLORENCE_DUOMO]
        self.routes.clear = False
        self.press(self.ask("centro alle 20:40"), "Isola · Milano")
        self.assertIn("Isola", self.ask("centro alle 20:40").text)       # remembered
        self.ask("/citta Firenze")
        self.assertIn("Quale «centro»", self.ask("centro alle 20:40").text)

    def test_what_was_learned_before_there_were_cities_still_works_at_home(self):
        self.store.remember("ufficio", MILAN_OFFICE)
        self.assertEqual(self.app.known("ufficio"), MILAN_OFFICE)
        self.ask("/citta Firenze")
        self.assertIsNone(self.app.known("ufficio"))

    def test_a_name_given_by_the_owner_counts_everywhere(self):
        self.store.remember("uni", ISOLA)
        self.store.set("saved", ["uni"])
        self.ask("/citta Firenze")
        self.assertEqual(self.app.known("uni"), ISOLA)
        self.assertNotIn("⭐ uni", self.labels(self.app.text("ciao")[0]))      # but it isn't offered from another city

    def test_every_city_has_its_recent_places(self):
        self.ask("Isola alle 20:40")
        self.assertIn("Isola", self.labels(self.ask("ciao")))
        self.ask("/citta Firenze")
        self.assertNotIn("Isola", self.labels(self.ask("ciao")))
        self.app.move(self.app.first_city)
        self.assertIn("Isola", self.labels(self.ask("ciao")))


class HomeTest(CityBase):
    def setUp(self):
        super().setUp()
        self.routes.places |= {"via faenza": [TUSCAN_HOME], "uffizi": [FLORENCE_DUOMO]}

    def test_the_first_home_isnt_used_in_another_city(self):
        self.ask("/citta Firenze")
        self.assertIsNone(self.app.home)
        self.assertIn("Da dove parti", self.ask("Uffizi alle 21").text)

    def test_going_home_asks_where_it_is_and_then_goes_on(self):
        self.ask("/citta Firenze")
        self.assertIn("Dov'è casa a <b>Firenze</b>", self.ask("da Uffizi a casa").text)
        done, trip = self.app.text("Via Faenza")
        self.assertIn("casa è <b>Via Faenza</b>", done.text)
        self.assertIn("Duomo → Casa", trip.text)

    def test_home_from_the_button_of_a_question(self):
        self.ask("/citta Firenze")
        self.press(self.ask("Uffizi alle 21"), "🏠 Dimmi dov'è casa")
        done, trip = self.app.position(43.777, 11.251)
        self.assertIn("la posizione che mi hai mandato", done.text)
        self.assertIn("Casa → Duomo", trip.text)

    def test_every_city_keeps_its_own(self):
        self.ask("/citta Firenze")
        self.app.text("casa")
        self.app.text("Via Faenza")
        self.assertEqual((self.app.home.lat, self.app.home.name), (43.777, "@home"))
        self.app.move(self.app.first_city)
        self.assertEqual(self.app.home, HOME)
        self.ask("/citta Firenze")
        self.assertEqual(self.app.home.lat, 43.777)

    def test_minutes_on_foot_are_only_of_the_first_home(self):
        self.store.set("walk", 10)
        self.ask("Isola")
        self.assertEqual(self.planned()[2], at(19, 40))
        self.ask("/citta Firenze")
        self.app.text("casa")
        self.app.text("Via Faenza")
        self.ask("Uffizi")
        self.assertEqual(self.planned()[2], at(19, 30))

    def test_a_home_far_from_its_city_is_refused(self):
        self.ask("/citta Firenze")
        self.app.text("casa")
        [reply] = self.app.position(45.48, 9.2)
        self.assertIn("lontano da Firenze", reply.text)
        self.assertIsNone(self.app.home)

    def test_the_card_changes_and_forgets_it(self):
        card = self.ask("/casa")
        self.assertIn("quella con cui mi hai configurato", card.text)
        self.press(card, "📍 Cambia casa")
        self.app.text("Isola")
        self.assertEqual(self.app.home.lat, ISOLA.lat)
        card = self.press(self.ask("/casa"), "🗑 Dimenticala")
        self.assertIn("quella con cui mi hai configurato", card.text)
        self.assertEqual(self.app.home, HOME)

    def test_a_street_number_isnt_an_hour(self):
        self.routes.places["via faenza 20"] = [TUSCAN_HOME]
        self.ask("/citta Firenze")
        self.app.text("casa")
        self.app.text("Via Faenza 20")
        self.assertEqual(self.app.home.lat, 43.777)

    def test_departures_without_a_home(self):
        self.ask("/citta Firenze")
        self.assertIn("Qui non so dov'è casa", self.ask("partenze").text)

    def test_a_bot_set_up_without_a_home(self):
        self.store.set("lang", None)
        app = App(self.store, self.routes, self.trains, None, 250, [], self.clock)
        app.text("/start")
        replies = app.tap("lang:it")
        self.assertIn("Scrivimi la città", replies[-1].text)
        app.text("Firenze")
        self.assertIsNone(app.home)
        self.assertIn("Da dove parti", app.text("Uffizi alle 21")[0].text)
        self.assertIn("non me l'hai ancora detta", app.text("/casa")[0].text)


class ClockTest(CityBase):
    def test_hours_are_the_ones_of_the_city(self):
        self.ask("/citta Hong Kong")
        self.assertEqual(self.app.now().strftime("%d %H:%M"), "25 02:30")
        self.routes.places["central"] = [Place("Central", 22.2819, 114.158)]
        self.app.position(22.29, 114.17)
        self.app.text("Central alle 9")
        self.assertEqual(self.planned()[2].isoformat(), "2026-12-25T09:00:00+08:00")

    def test_a_followed_trip_keeps_its_time_in_another_city(self):
        self.press(self.ask("Isola alle 20:40"), "🔔 Avvisami")
        self.ask("/citta Hong Kong")
        self.assertIn("20:10", self.ask("/viaggio").text)


class SourcesTest(CityBase):
    def trip(self, *readings, delay=None, low=None, **more):
        """A trip whose train already carries what Transitous knows."""
        t = usual_trip(20, 0)
        ride = dataclasses.replace(t.legs[3], readings=tuple(Reading(*r) for r in readings), delay=delay, low=low, **more)
        return Trip((*t.legs[:3], ride, t.legs[4]))

    def test_two_that_agree(self):
        self.routes.trips = [self.trip(("Transitous", 5), delay=5)]
        self.trains.trains[883] = live(6)
        self.assertIn("<b>+6 min</b>, 2 fonti", self.ask("Isola").text)

    def test_two_that_dont_agree(self):
        self.routes.trips = [self.trip(("Transitous", 20), delay=20)]
        self.trains.trains[883] = live(2)
        text = self.ask("Isola").text
        self.assertIn("tra +2 e +20 min", text)
        self.assertIn("Le fonti non dicono la stessa cosa", text)
        self.assertIn("Arrivi alle <b>20:44</b>", text)      # it counts on the worse one

    def test_only_one_says_cancelled(self):
        self.routes.trips = [self.trip(("Transitous", 1), delay=1)]
        self.trains.trains[883] = live(None, cancelled=True)
        text = self.ask("Isola").text
        self.assertIn("forse cancellato", text)
        self.assertNotIn("❌", text)

    def test_the_first_source_is_down_and_the_other_isnt(self):
        self.routes.trips = [self.trip(("Transitous", 7), delay=7)]
        self.trains.trains[883] = Unavailable("ViaggiaTreno")
        self.assertIn("<b>+7 min</b>", self.ask("Isola").text)

    def test_a_train_nobody_has_heard_of(self):
        self.assertIn("ViaggiaTreno non conosce S3", self.ask("Isola").text)

    def test_platform_and_notices(self):
        self.routes.trips = [self.trip(track="5", alerts=("Lavori <in> corso",))]
        text = self.ask("Isola").text
        self.assertIn("Milano Cadorna · binario 5", text)
        self.assertIn("ℹ️ Lavori &lt;in&gt; corso", text)

    def test_it_says_when_nothing_is_live(self):
        self.routes.trips = [Trip((walk(at(20), at(20, 2)), metro(at(20, 2), at(20, 7))))]
        self.assertIn("non ho ritardi dal vivo", self.ask("Isola").text)

    def test_a_bus_with_a_live_delay_can_be_followed_too(self):
        bus = dataclasses.replace(metro(at(20, 2), at(20, 7)), mode="BUS", line="64", trip_id="bus-64", delay=4,
                                  readings=(Reading("Transitous", 4),))
        self.routes.trips = [Trip((walk(at(20), at(20, 2)), bus))]
        card = self.press(self.ask("Isola"), "🔔 Avvisami")
        self.assertIn("e se cambia qualcosa", card.text)
        self.routes.live["bus-64"] = {"reading": Reading("Transitous", 12)}
        self.assertIn("+12 min", self.ask("/viaggio").text)

    def test_departures_compare_the_board_with_the_rest(self):
        self.routes.soon = [Departure("S3", "SUBURBAN", "Saronno", at(19, 50), "it-Lombardia-Trenord_S01066", 883, 15,
                                      readings=(Reading("Transitous", 15),))]
        self.trains.boards["S01066"] = [Board(883, "SARONNO", at(19, 50), 2, True)]
        self.assertIn("19:50 (+2–15)</b>", self.ask("partenze").text)

    def test_too_many_lines_shows_the_first_to_leave_and_says_so(self):
        self.routes.soon = [Departure(str(n), "BUS", "x", at(20, 60 - n)) for n in range(59, 29, -1)]
        text = self.ask("partenze").text
        self.assertIn("Vedi le 14 linee che partono prima", text)
        self.assertLess(text.index("Bus 46"), text.index("Bus 59"))
        self.assertNotIn("Bus 45", text)

    def test_nothing_within_300_metres_looks_further(self):
        self.app.position(45.48, 9.2)
        with mock.patch.object(self.routes, "departures", side_effect=[[], [Departure("1", "TRAM", "Greco", at(19, 40))]]) as asked:
            self.assertIn("Tram 1", self.ask("partenze").text)
        self.assertEqual([call.args[1] for call in asked.call_args_list], [300, 900])


if __name__ == "__main__":
    unittest.main()
