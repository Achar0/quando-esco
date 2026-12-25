"""Rain and snow: what the forecast says, and when the bot speaks of it."""
import json
import re
import unittest
from datetime import timedelta
from pathlib import Path

from quando_esco.model import Departure, Trip, Unavailable
from quando_esco.trains import Board
from quando_esco.weather import Weather, Wet, outdoors
from tests import test_app
from tests.helpers import ATM, CADORNA, HOME, ISOLA, Clock, at, strikes, usual_trip, walk, weather
from tests.test_daily import DailyBase
from tests.test_lessons import lesson
from tests.test_watcher import Base as WatcherBase

FORECASTS = {name: json.loads((Path(__file__).parent / "fixtures" / f"forecast_{name}.json").read_text()) for name in ("london", "livigno")}
LONDON, LIVIGNO = (51.5072, -0.1276), (46.5386, 10.1357)


def utc(hour, day=26):
    """The fixtures are in Greenwich's hours, one less than in Rome."""
    return at(0, 0, day) + timedelta(hours=hour + 1)


class ForecastTest(unittest.TestCase):
    """Two real answers of 25 December 2026: a wet evening in London and a night of snow in Livigno."""

    def setUp(self):
        self.clock, self.asked, self.answer = Clock(utc(13)), [], FORECASTS["london"]

        def get_json(url, service, timeout):
            self.asked.append((self.clock.t, url))
            if isinstance(self.answer, Exception):
                raise self.answer
            return self.answer
        self.weather = Weather(self.clock, get_json)

    def around(self, when, place=LONDON):
        return self.weather.worst([(*place, when)])

    def test_the_likeliest_hour_around_that_moment(self):
        """Each number is about the hour before: the one of 18:00 is the rain between 17 and 18."""
        self.assertEqual(self.around(utc(17)), Wet(78))
        self.assertEqual(self.around(utc(19)), Wet(88))
        self.assertIsNone(self.around(utc(15)))

    def test_likely_but_nothing_falls_and_a_few_drops(self):
        self.assertIsNone(self.around(utc(21)))          # 82% and 65%, both with 0.0 mm
        self.assertIsNone(self.around(utc(16)))          # 57% and 0.1 mm

    def test_snow(self):
        self.clock.t, self.answer = utc(0, 25), FORECASTS["livigno"]
        self.assertEqual(self.around(utc(5, 25), LIVIGNO), Wet(100, snow=True))

    def test_a_little_snow_in_the_rain_is_rain(self):
        self.weather = weather(self.clock, at(20, 0, 26), mm=3)
        self.assertEqual(self.around(at(20, 0, 26)), Wet(70))
        hours = self.weather.known[51.5, -0.1][1]
        hours[at(20, 0, 26)] = (70, 3.0, 0.07)
        self.assertEqual(self.around(at(20, 0, 26)), Wet(70))
        hours[at(20, 0, 26)] = (70, 3.0, 1.2)
        self.assertEqual(self.around(at(20, 0, 26)), Wet(70, snow=True))

    def test_the_worst_of_more_moments(self):
        self.assertEqual(self.weather.worst([(*LONDON, utc(15)), (*LONDON, utc(17)), (*LONDON, utc(19)), (*LONDON, utc(22))]), Wet(88))

    def test_the_service_gets_an_area_of_ten_kilometres(self):
        self.weather.worst([(HOME.lat, HOME.lon, utc(17)), (-0.02, -70.18, utc(17))])
        points = [re.search(r"latitude=([^&]*)&longitude=([^&]*)&", url).groups() for _, url in self.asked]
        self.assertEqual(points, [("45.5", "9.2"), ("0.0", "-70.2")])
        self.assertNotIn(str(HOME.lat), self.asked[0][1])

    def test_asked_once_an_hour_for_each_area(self):
        self.around(utc(17)), self.around(utc(19)), self.around(utc(17), (51.46, -0.14))
        self.assertEqual(len(self.asked), 1)
        self.around(utc(17), LIVIGNO)
        self.assertEqual(len(self.asked), 2)
        self.clock.t += timedelta(minutes=61)
        self.around(utc(17))
        self.assertEqual(len(self.asked), 3)

    def test_when_it_doesnt_answer_the_last_forecast_is_good_for_six_hours(self):
        self.around(utc(17))
        self.answer = Unavailable("Open-Meteo")
        self.clock.t += timedelta(hours=3)
        self.assertEqual(self.around(utc(17)), Wet(78))
        self.clock.t += timedelta(hours=4)
        self.assertIsNone(self.around(utc(20)))

    def test_when_it_doesnt_answer_it_is_left_alone_for_a_while(self):
        """Also about other places: a trip through five of them must not wait five times."""
        self.answer = Unavailable("Open-Meteo")
        for place in (LONDON, LIVIGNO, (45.5, 9.2)):
            self.assertIsNone(self.around(utc(17), place))
        self.assertEqual(len(self.asked), 1)
        self.clock.t += timedelta(minutes=11)
        self.answer = FORECASTS["london"]
        self.assertEqual(self.around(utc(17)), Wet(78))

    def test_neither_for_the_past_nor_for_days_nobody_can_tell(self):
        self.assertIsNone(self.around(utc(12)))
        self.assertIsNone(self.around(utc(17, 29)))
        self.assertEqual(self.asked, [])

    def test_an_answer_of_another_kind_is_no_answer(self):
        hourly = FORECASTS["london"]["hourly"]
        for answer in (None, [], "", {}, {"error": True, "reason": "x"}, {"hourly": None}, {"hourly": {**hourly, "time": hourly["time"][:3]}},
                       {"hourly": {**hourly, "precipitation": ["a"] * 12}}, {"hourly": {k: [] for k in hourly}},
                       {"hourly": {**hourly, "precipitation_probability": [None] * 12}}):
            with self.subTest(answer=str(answer)[:60]):
                self.answer = answer
                with self.assertRaises(Unavailable):
                    self.weather.read(*LONDON)

    def test_the_hours_without_a_number_are_skipped(self):
        hourly = json.loads(json.dumps(FORECASTS["london"]["hourly"]))
        hourly["precipitation_probability"][4] = hourly["precipitation"][5] = hourly["snowfall"][6] = None
        self.answer = {"hourly": hourly}
        self.assertEqual(self.around(utc(17)), None)
        self.assertEqual(self.around(utc(20)), Wet(88))

    def test_more_than_certain_is_a_mistake(self):
        self.answer = {"hourly": FORECASTS["london"]["hourly"] | {"precipitation_probability": [10**18] * 12}}
        self.assertEqual(self.around(utc(17)), Wet(100))

    def test_only_a_few_places_are_kept(self):
        for n in range(100):
            self.around(utc(17), (n / 2, 10))
        self.assertLess(len(self.weather.known), 50)


class OutdoorsTest(unittest.TestCase):
    def test_leaving_getting_on_and_arriving(self):
        t = usual_trip(20)
        self.assertEqual(outdoors(t, ISOLA), [(45.4642, 9.19, at(20)), (45.4642, 9.19, at(20, 2)), (45.468, 9.175, at(20, 13)),
                                              (ISOLA.lat, ISOLA.lon, at(20, 24))])

    def test_on_foot(self):
        self.assertEqual(outdoors(Trip((walk(at(20), at(20, 9)),)), ISOLA), [(ISOLA.lat, ISOLA.lon, at(20)), (ISOLA.lat, ISOLA.lon, at(20, 9))])


class ChatTest(test_app.Base):
    """It's 19:30 on the 24th. The trip: out at 20:10, there at 20:34."""

    def trip(self):
        return self.ask("Isola alle 20:40").text

    def test_in_the_answer_about_a_trip(self):
        self.app.weather = weather(self.clock, at(21))
        self.assertIn("☔ <b>Prendi l'ombrello</b>: pioggia probabile (70%).", self.trip())
        self.app.weather = weather(self.clock, at(21), snow=True)
        self.assertIn("❄️ <b>Neve probabile</b> (70%).", self.trip())

    def test_nothing_when_it_stays_dry_or_rains_later(self):
        without = self.trip()
        for wet in ((), (at(18),), (at(23),)):
            with self.subTest(wet=wet):
                self.app.weather = weather(self.clock, *wet)
                self.assertEqual(self.trip(), without)

    def test_the_answer_comes_also_without_a_forecast(self):
        without = self.trip()

        def down(url, service, timeout):
            raise Unavailable(service)
        self.app.weather = Weather(self.clock, down)
        self.assertEqual(self.trip(), without)

    def test_after_the_strikes(self):
        self.app.strikes = strikes(self.clock, ATM | {"inizio": "24/12/2026", "fine": "24/12/2026"})
        self.app.weather = weather(self.clock, at(21))
        text = self.trip()
        self.assertLess(text.index("🪧"), text.index("☔"))

    def test_in_english(self):
        self.store.set("lang", "en")
        self.app.weather = weather(self.clock, at(21))
        self.assertIn("☔ <b>Take an umbrella</b>: rain is likely (70%).", self.ask("Isola at 20:40").text)


class DayTest(DailyBase):
    """Monday 28 December: a lesson from 11:15 to 13:15. Out at 10:30, back from 13:25 to 13:49."""

    def evening(self, *wet, **how):
        self.app.weather = weather(self.clock, *wet, **how)
        self.run_until(at(20, 31, 27))
        return self.said[0].text

    def test_the_evening_before(self):
        self.assertIn("☔ <b>Prendi l'ombrello</b>: pioggia probabile all'andata (70%).", self.evening(at(11, 0, 28)))

    def test_on_the_way_back(self):
        self.assertIn("☔ <b>Prendi l'ombrello</b>: pioggia probabile al ritorno (70%).", self.evening(at(14, 0, 28)))

    def test_both_ways_in_one_line(self):
        text = self.evening(at(11, 0, 28), at(14, 0, 28))
        self.assertIn("☔ <b>Prendi l'ombrello</b>: pioggia probabile all'andata e al ritorno (70%).", text)
        self.assertEqual(text.count("☔"), 1)

    def test_rain_during_the_lesson_doesnt_matter(self):
        self.assertNotIn("☔", self.evening(at(12, 30, 28)))

    def test_ten_minutes_before_leaving_it_also_says_if_it_rains_on_the_way_back(self):
        """The umbrella is at home: at the end of the lessons it's too late to know."""
        self.app.weather = weather(self.clock, at(14, 0, 28))
        self.run_until(at(10, 21, 28))
        self.assertIn("Tra 10 minuti esci", self.said[-1].text)
        self.assertIn("☔ <b>Prendi l'ombrello</b>: pioggia probabile al ritorno (70%).", self.said[-1].text)
        self.assertIn("al ritorno", self.app.text("/viaggio")[0].text)

    def test_on_the_way_back_only_that_way_counts(self):
        self.back = usual_trip(13, 25, 885)
        self.app.weather = weather(self.clock, at(11, 0, 28), at(14, 0, 28))
        self.run_until(at(13, 5, 28))
        self.assertIn("☔ <b>Prendi l'ombrello</b>: pioggia probabile (70%).", self.app.text("/viaggio")[0].text)

    def test_a_day_without_a_way_there_still_says_it(self):
        self.routes.plan = lambda *a, **k: []
        self.assertIn("all'andata e al ritorno", self.evening(at(11, 0, 28), at(14, 0, 28)))

    def test_nobody_knows_when_an_exam_ends(self):
        self.store.save_lessons("file", [lesson("Esame", long=0)])
        self.assertNotIn("☔", self.evening(at(14, 0, 28)))

    def test_the_reminder_comes_even_if_home_or_the_lesson_are_gone_meanwhile(self):
        """It matters more than the umbrella."""
        self.app.weather = weather(self.clock, at(11, 0, 28), at(14, 0, 28))
        self.run_until(at(10, 19, 28))
        self.app.given = None
        self.run_until(at(10, 20, 28))
        self.assertIn("Tra 10 minuti esci", self.said[-1].text)
        self.assertIn("all'andata e al ritorno", self.said[-1].text)
        self.assertEqual(self.log, [])
        self.store.save_lessons("file", [])
        self.assertIn("Esci", self.app.text("/viaggio")[0].text)

    def test_no_more_messages_than_on_a_dry_day(self):
        wet = [at(n, 0, 28) for n in range(24)]
        self.evening(*wet)
        self.run_until(at(16, 0, 28))
        with_rain = len(self.said)
        self.setUp()
        self.run_until(at(16, 0, 28))
        self.assertEqual(with_rain, len(self.said))


class FollowedTest(WatcherBase):
    def test_before_leaving_for_any_trip(self):
        self.follow()
        self.app.weather = weather(self.clock, at(20))
        self.run_until(at(19, 51))
        self.assertIn("Tra 10 minuti esci", self.said[0].text)
        self.assertIn("☔ <b>Prendi l'ombrello</b>: pioggia probabile (70%).", self.said[0].text)


class ReadingTest(WatcherBase):
    """Read now and then even if nobody asks: a forecast that has stopped would look like a dry week."""

    def setUp(self):
        super().setUp()
        self.asked, self.down = [], False
        self.routes.soon = [Departure("S3", "SUBURBAN", "Saronno", at(18, 30), CADORNA, 883)]
        self.trains.boards = {"S01066": [Board(883, "SARONNO", at(18, 30), 0, True)]}
        good = weather(self.clock)

        def get_json(url, service, timeout):
            self.asked.append(self.clock.t)
            if self.down:
                raise Unavailable(service)
            return good.get_json(url, service, timeout)
        self.app.weather = Weather(self.clock, get_json)

    def test_every_three_hours(self):
        self.run_until(at(17, 0, 25), 5)
        self.assertEqual(len(self.asked), 8)
        self.assertEqual(self.said, [])

    def test_silent_for_two_days_is_told_and_the_rest_goes_on(self):
        self.down = True
        self.run_until(at(17, 0, 26), 10)
        self.assertEqual(self.said, [])
        self.run_until(at(20, 0, 26), 10)
        self.assertEqual(len(self.said), 1)
        self.assertIn("Open-Meteo</b> non risponde da due giorni: non so più quando serve l'ombrello", self.said[0].text)
        self.down = False
        self.run_until(at(23, 0, 27), 10)
        self.assertIn("risponde di nuovo", self.said[1].text)
        self.assertEqual(len(self.said), 2)


if __name__ == "__main__":
    unittest.main()
