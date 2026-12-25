"""Things that will happen sooner or later: clocks that change, services that answer nonsense, and people who tap anything."""
import copy
import dataclasses
import json
import os
import random
import re
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path
from unittest import mock

from quando_esco.__main__ import now
from quando_esco.agenda import NotACalendar, building
from quando_esco.app import App, pack, unpack
from quando_esco.hellobus import HelloBus
from quando_esco.live import arrival, problem
from quando_esco.model import City, Departure, Leg, Lesson, Place, Reading, Trip, Unavailable, believable, local
from quando_esco.rooms import Rooms
from quando_esco.routes import Routes
from quando_esco.store import Store
from quando_esco.telegram import TEXT_LIMIT
from quando_esco.texts import cut
from quando_esco.trains import Board, Trains
from quando_esco.watcher import Watcher
from quando_esco.weather import Weather
from tests.helpers import BOVISA, FLORENCE, HOME, HONG_KONG, ISOLA, ROME, Clock, FakeRoutes, FakeTrains, at, bookings, train, usual_trip, weather
from tests.test_app import Base, live

FIXTURES = {p.stem: json.loads(p.read_text()) for p in (Path(__file__).parent / "fixtures").glob("*.json")}


class Tags(HTMLParser):
    """Telegram refuses a whole message for one tag that isn't closed."""

    def __init__(self, text):
        super().__init__(convert_charrefs=False)
        self.open, self.wrong = [], []
        self.feed(text)
        self.close()

    def handle_starttag(self, tag, attrs):
        if tag not in ("b", "i", "code") or attrs:
            self.wrong.append(tag)
        self.open.append(tag)

    def handle_endtag(self, tag):
        if not self.open or self.open.pop() != tag:
            self.wrong.append(f"/{tag}")


def telegram_would_take(test, reply):
    text = cut(reply.text, TEXT_LIMIT)
    tags = Tags(text)
    test.assertFalse(tags.wrong or tags.open, text)
    test.assertLessEqual(len(text), 4096)
    test.assertNotRegex(re.sub(r"</?(b|i|code)>", "", text), "[<>]")
    test.assertNotIn("None", text)
    for row in reply.buttons:
        test.assertTrue(row)
        for label, data in row:
            test.assertTrue(label.strip())
            test.assertLessEqual(len(data.encode()), 64)


class ClockChangeTest(Base):
    """On 28 March 2027 there's no 2:30, on 31 October there are two."""

    def test_the_night_with_an_hour_less(self):
        utc = lambda h, m: datetime(2027, 3, 28, h, m, tzinfo=timezone.utc)
        start, end = (t.astimezone(ROME).replace(tzinfo=timezone(timedelta(hours=o))) for t, o in ((utc(0, 30), 1), (utc(1, 30), 2)))
        self.clock.t = datetime(2027, 3, 27, 23, 0, tzinfo=ROME)
        self.routes.trips = [Trip((train(start, end),))]
        text = self.ask("Isola alle 4").text
        self.assertIn("<b>Esci stanotte alle 01:30</b>", text)
        self.assertIn("Arrivi alle <b>03:30</b>", text)
        self.assertIn("60 min", text)

    def test_the_night_with_an_hour_more(self):
        first = datetime(2027, 10, 31, 2, 30, tzinfo=timezone(timedelta(hours=2)))
        second = datetime(2027, 10, 31, 2, 30, tzinfo=timezone(timedelta(hours=1)))
        self.clock.t = datetime(2027, 10, 31, 1, 50, tzinfo=ROME)
        self.routes.trips = [Trip((train(first, second),))]
        text = self.ask("Isola").text
        self.assertIn("(tra 40 min)", text)
        self.assertIn("60 min", text)

    def test_an_hour_that_doesnt_exist(self):
        self.clock.t = datetime(2027, 3, 27, 23, 0, tzinfo=ROME)
        self.assertIn("Isola", self.ask("Isola alle 2:30").text)

    def test_the_reminder_comes_at_the_right_moment(self):
        leave = datetime(2027, 3, 28, 3, 20, tzinfo=timezone(timedelta(hours=2)))        # 80 minutes after 1:00, not 140
        self.clock.t = datetime(2027, 3, 28, 1, 0, tzinfo=ROME)
        self.routes.trips = [Trip((train(leave, leave + timedelta(minutes=9)),))]
        self.press(self.ask("Isola"), "🔔 Avvisami")
        said = []
        watcher = Watcher(self.store, self.routes, self.trains, self.app, said.append, self.clock, lambda *a: None)
        moment = self.clock.t.astimezone(timezone.utc)
        for minute in range(1, 80):
            self.clock.t = (moment + timedelta(minutes=minute)).astimezone(ROME)
            watcher.tick()
            if said:
                break
        self.assertEqual(self.clock.t.strftime("%H:%M"), "03:10")


    def test_the_watcher_doesnt_sleep_through_the_hour_that_comes_twice(self):
        start = datetime(2027, 10, 31, 0, 40, tzinfo=timezone.utc)        # 2:40, twenty minutes before the clocks go back
        self.clock.t = local(start, ROME)
        self.routes.trips = [Trip((train(local(start + timedelta(minutes=40), ROME), local(start + timedelta(minutes=50), ROME)),))]
        self.press(self.ask("Isola"), "🔔 Avvisami")
        watcher = Watcher(self.store, self.routes, self.trains, self.app, lambda r: None, self.clock, lambda *a: None)
        looks = []
        with mock.patch.object(self.trains, "check", side_effect=lambda leg: looks.append(self.clock.t)):
            for minute in range(40):
                self.clock.t = local(start + timedelta(minutes=minute), ROME)
                watcher.tick()
        self.assertGreaterEqual(len(looks), 13)
        self.assertIsInstance(now().tzinfo, timezone)      # what makes it work: the real clock has a fixed offset

    def test_a_clock_with_the_wrong_kind_of_hour(self):
        self.assertEqual(local(datetime(2027, 7, 1, tzinfo=timezone.utc), "Mars/Olympus").hour, 2)      # Rome is the fallback


class CalendarTest(Base):
    def test_new_years_eve(self):
        self.clock.t = datetime(2026, 12, 31, 23, 50, tzinfo=ROME)
        leave = datetime(2027, 1, 1, 0, 20, tzinfo=ROME)
        self.routes.trips = [Trip((train(leave, leave + timedelta(minutes=10)),))]
        self.assertIn("<b>Esci stanotte alle 00:20</b> (tra 30 min)", self.ask("Isola alle 1").text)
        self.assertEqual(self.planned()[2], datetime(2027, 1, 1, 1, 0, tzinfo=ROME))

    def test_a_trip_that_ends_the_day_after(self):
        self.routes.trips = [Trip((train(at(20), at(9, 15, day=25)),))]
        text = self.ask("Isola").text
        self.assertIn("Arrivi domani alle <b>09:15</b>", text)
        self.assertIn("13 h 15 min", text)

    def test_across_time_zones(self):
        london = datetime(2026, 12, 24, 22, 0, tzinfo=timezone.utc)
        self.routes.trips = [Trip((train(at(20).replace(tzinfo=timezone(timedelta(hours=1))), london),))]
        text = self.ask("Isola").text
        self.assertIn("Arrivi alle <b>22:00</b>", text)
        self.assertIn("3 h 0 min", text)
        self.assertIn("Ogni orario è quello del posto", text)

    def test_alle_24_is_midnight(self):
        self.ask("Isola alle 24")
        self.assertEqual(self.planned()[2], at(0, day=25))

    def test_no_way_at_night(self):
        self.routes.trips = []
        self.assertIn("Non trovo mezzi", self.ask("Isola alle 4 di notte").text)


class WrongDayTest(Base):
    """When a timetable ends, the service offers the last trip it knows: even three days before."""

    def setUp(self):
        super().setUp()
        self.routes.every_day = False

    def test_a_trip_of_another_day_is_not_an_answer(self):
        reply = self.ask("Isola giovedì alle 9")
        self.assertIn("Non trovo mezzi", reply.text)
        self.assertIn("non essere ancora usciti", reply.text)
        self.assertNotIn("20:00", reply.text)
        self.assertNotIn("non ci arrivi", reply.text)

    def test_neither_is_the_one_of_the_evening_before(self):
        reply = self.ask("Isola domani alle 9")
        self.assertIn("Non trovo mezzi", reply.text)
        self.assertNotIn("usciti", reply.text)      # tomorrow's timetable is out: at that hour there's simply nothing

    def test_a_bit_too_early_is_still_good(self):
        self.assertIn("Esci alle 20:10", self.ask("Isola alle 23").text)


class DelayTest(Base):
    def test_five_hours_late(self):
        self.trains.trains[883] = live(300)
        self.routes.trips = [usual_trip(20, 0)]
        text = self.ask("Isola").text
        self.assertIn("<b>+300 min</b>", text)
        self.assertIn("Arrivi stanotte alle <b>01:24</b>", text)

    def test_a_delay_of_a_million_minutes_is_a_mistake(self):
        self.assertEqual([believable(n) for n in (None, -3, 300, 10**6, -(10**18))], [None, -3, 300, None, None])

    def test_early_is_not_a_negative_delay(self):
        self.trains.trains[883] = live(-7)
        self.assertNotIn("-7", self.ask("Isola").text)

    def test_every_train_is_cancelled(self):
        self.trains.trains = {883: live(None, cancelled=True), 885: live(None, cancelled=True, number=885, planned=at(20, 23))}
        self.assertIn("è cancellata", self.ask("Isola").text)

    def test_sources_that_keep_changing_their_mind_are_reported_once(self):
        t = usual_trip(20, 0)
        self.routes.trips = [Trip(tuple(leg if leg.train is None else
                                        Leg(**vars(leg) | {"trip_id": "x", "readings": (Reading("Transitous", 0),), "delay": 0}) for leg in t.legs))]
        self.trains.trains[883] = live(0)
        self.press(self.ask("Isola alle 20:40"), "🔔 Avvisami")
        said = []
        watcher = Watcher(self.store, self.routes, self.trains, self.app, said.append, self.clock, lambda *a: None)
        for minute in range(18):
            self.clock.t += timedelta(minutes=1)
            self.trains.trains[883] = live(None, cancelled=minute // 3 % 2 == 0)
            self.routes.live["x"] = {"reading": Reading("Transitous", 0)}
            watcher.tick()
        doubts = [r for r in said if "forse cancellato" in r.text]
        self.assertEqual(len(doubts), 1, [r.text for r in said])


class WordsTest(Base):
    def test_anything_can_be_written(self):
        for text in ("", " ", "🚇" * 200, "a" * 4096, "Isola " * 600, "<b>", "</i>&amp;<script>", "香港 alle 20", "\u202eIsola\u202c alle 21",
                     "\ud83d", "\x00\x01", "'; DROP TABLE kv; --", "%s %d {word} {0}", "/citta " + "x" * 300, "/citta {city}", "/casa -5",
                     "Isola tra 99999999999 minuti", "/", "//", "/@", "alle alle alle", "da a", "-1", "٢١", "Isola alle 25", "\n\n\n"):
            with self.subTest(text=text[:30]):
                for reply in self.app.text(text):
                    telegram_would_take(self, reply)

    def test_names_from_outside_cant_break_a_message(self):
        nasty = "<b>x</i>&" * 40
        self.routes.places["isola"] = [Place(nasty, 45.4876, 9.1913, nasty)]
        ride = Leg("BUS", nasty, at(20), at(20, 10), nasty, nasty, nasty, track=nasty, alerts=(nasty, nasty + "2"), readings=(Reading(nasty, 3),), delay=3)
        self.routes.trips = [Trip((ride,)), Trip((ride, train(at(20, 30), at(20, 40))))]
        reply = self.ask("Isola")
        telegram_would_take(self, reply)
        for label in ("🔀 Altri percorsi", "🔔 Avvisami", "⋯ Altro"):
            telegram_would_take(self, self.press(reply, label))
        self.routes.soon = [Departure(nasty, "BUS", nasty + str(i), at(20), delay=3) for i in range(80)]
        telegram_would_take(self, self.ask("partenze"))

    def test_a_message_too_long_is_cut_between_two_lines(self):
        text = "\n".join(f"<b>riga {i}</b>" for i in range(600))
        short = cut(text, TEXT_LIMIT)
        self.assertLessEqual(len(short), TEXT_LIMIT)
        self.assertTrue(short.endswith("</b>\n…"))


class OldDatabaseTest(Base):
    def test_a_trip_followed_before_the_update(self):
        new = {"trip_id", "track", "readings", "low", "maybe_cancelled", "unlisted", "seen", "alerts"}
        old = [{k: v for k, v in leg.items() if k not in new} for leg in json.loads(json.dumps(pack(usual_trip(20, 0))))]
        self.store.set("follow", {"a": vars(HOME), "b": vars(ISOLA), "trip": old, "when": None, "reminded": False,
                                  "told": {"883": 0}, "problem": ""})
        self.assertEqual(unpack(old), usual_trip(20, 0))
        self.trains.trains[883] = live(6)
        self.assertIn("+6 min", self.ask("/viaggio").text)
        said = []
        self.clock.t = at(19, 40)
        Watcher(self.store, self.routes, self.trains, self.app, said.append, self.clock, lambda *a: None).tick()
        self.assertIn("+6 min", said[0].text)

    def test_everything_new_in_a_leg_survives_the_database(self):
        t = Trip((Leg("BUS", "64", at(20), at(20, 5), "a", "b", readings=(Reading("Transitous", 3), Reading("X", None, True)), low=1, delay=3,
                      maybe_cancelled=True, seen=("20:01",), alerts=("x",), at=(1.0, 2.0), track="5", trip_id="t"),))
        back = unpack(json.loads(json.dumps(pack(t))))
        self.assertEqual(back.legs[0].readings, t.legs[0].readings)
        self.assertEqual((back.legs[0].seen, back.legs[0].alerts, back.leave), (("20:01",), ("x",), at(20)))


def spoil(value, dice):
    """A copy of a real answer with something wrong in it."""
    value = copy.deepcopy(value)
    for _ in range(dice.choice((1, 3, 20))):
        spot = value
        while isinstance(spot, (dict, list)) and spot:
            key = dice.choice(list(spot) if isinstance(spot, dict) else range(len(spot)))
            if dice.random() < 0.25 or not isinstance(spot[key], (dict, list)) or not spot[key]:
                if dice.random() < 0.3:
                    del spot[key]
                else:
                    spot[key] = dice.choice((None, "", "<b>&", -1, 10**18, 1e308, float("inf"), float("nan"), [], {}, [None], True, "2026-13-45T99:99:99Z", "x" * 5000))
                break
            spot = spot[key]
    return value


class SpoiledAnswersTest(unittest.TestCase):
    """Real answers with pieces missing or of the wrong kind. The chat may say that a service doesn't answer, never break."""

    def test_each_source_on_its_own(self):
        """Whatever arrives, a source either answers or says that it can't."""
        dice, clock = random.Random(7), Clock(at(19, 50))
        a, b, answered = Place("a", 45.46, 9.19), Place("b", 45.5, 9.16), 0
        bus = dataclasses.replace(train(at(20), at(20, 9)), trip_id="x", origin_id="it-Lazio-Rome_70199", train=None)
        first = datetime.fromtimestamp(FIXTURES["train"]["fermate"][0]["partenza_teorica"] / 1000, ROME)
        suburban = dataclasses.replace(train(first, first + timedelta(minutes=9), 24866), origin_id="it-Lombardia-Trenord_S01645")
        for _ in range(3000):
            def give(*names):
                return lambda url, service, **k: spoil(FIXTURES[dice.choice(names)], dice)

            line = "24866 - X - 24/12/26|24866-S01645-1798066800000"
            routes = lambda *names: Routes("test", get=give(*names), now=clock)
            rail = Trains(get=give("train", "train_av"), get_text=lambda *a, **k: line, now=clock)
            for ask in (lambda: routes("plan", "plan_roma_bus", "plan_bologna_roma").plan(a, b, at(20), False),
                        lambda: routes("stoptimes").departures("", 300, 80, (45.46, 9.19)), lambda: routes("trip_live").check(bus),
                        lambda: routes("geocode", "geocode_roma").find("Roma"), lambda: routes("cities_paris").cities("Paris"),
                        lambda: routes("reverse_roma").city_at(41.9, 12.5), lambda: routes("reverse_roma").area_at(41.9, 12.5),
                        lambda: rail.check(suburban),
                        lambda: Trains(get=give("board"), now=clock).board("S01066"),
                        lambda: Weather(clock, give("forecast_london", "forecast_livigno")).read(51.5, -0.1)):
                try:
                    answered += bool(ask())
                except Unavailable:
                    pass
        self.assertGreater(answered, 10_000)      # the damage isn't so big that nothing is left to read

    def test_the_chat_survives(self):
        dice = random.Random(24)
        kinds = {"/v5/plan": ["plan", "plan_roma_bus", "plan_bologna_roma"], "/v5/stoptimes": ["stoptimes"], "/v5/trip": ["trip_live"],
                 "/v1/reverse-geocode": ["reverse_roma"], "/v1/geocode": ["geocode", "geocode_roma", "cities_paris"],
                 "andamentoTreno": ["train", "train_av"], "partenze": ["board"], "open-meteo": ["forecast"]}
        answers = {path: [FIXTURES[name] for stem in names for name in FIXTURES if name == stem or name.startswith(stem + "_")]
                   for path, names in kinds.items()}
        for path, found in answers.items():
            self.assertTrue(found, path)

        def get(url, service, headers=None, timeout=15):
            path = next(p for p in answers if p in url)
            good = dice.choice(answers[path])
            if dice.random() < 0.05:
                raise Unavailable(service)
            return dice.choice((None, [], {}, "html", 5)) if dice.random() < 0.05 else spoil(good, dice) if dice.random() < 0.9 else good

        def get_text(url, service, headers=None, timeout=15):
            if "tper" in url:
                return dice.choice(("", "<string>TperHellobus: 20 DaSatellite 99:99 (x), 20 DaSatellite 18:44</string>", "\x00", "HELLOBUS NON DISPONIBILE"))
            return dice.choice(("", "|", "a|b-c-d", "883 - X|883-S01066-1782252000000", "x" * 9999, "883|883-S01066-"))

        for language in ("it", "en"):
            store = Store(":memory:")
            self.addCleanup(store.close)
            store.set("lang", language)
            clock = Clock(at(18))
            for turn in range(250):
                clock.t += timedelta(minutes=2)
                routes, trains = Routes("test", get=get, now=clock, daily_limit=10**6), Trains(get=get, get_text=get_text, now=clock)
                app = App(store, routes, trains, HOME, 250, ["S01066"], clock, [HelloBus(get_text=get_text, now=clock)], weather=Weather(clock, get))
                asked = ("Isola", "da Roma a Bologna alle 21", "partenze", "partenze Cadorna", "/citta Paris", "/citta Roma", "/viaggio")
                replies = app.text(dice.choice(asked))
                for reply in replies + app.position(41.9, 12.5):
                    telegram_would_take(self, reply)
                    for data in [data for row in reply.buttons for _, data in row][:3]:
                        for r in app.tap(data):
                            telegram_would_take(self, r)
                Watcher(store, routes, trains, app, lambda r: telegram_would_take(self, r), clock,
                        lambda *a: self.assertNotIn("failed", " ".join(map(str, a)))).tick()


def made_up(dice, now):
    """Lessons that start in the next two days, in known and unknown places. Sometimes there are none, or it isn't a calendar."""
    if dice.random() < 0.1:
        raise NotACalendar
    found = []
    for _ in range(dice.choice((0, 1, 5, 30))):
        start = (now + timedelta(minutes=dice.randrange(-60, 3000))).replace(second=0)
        room = dice.choice(("", "3.1.4", "21.S.2", "LAB", "<b>&"))
        found.append(Lesson(dice.choice(("Analisi", "Fisica <1>", "", "x" * 80)), start, start + timedelta(minutes=dice.choice((20, 120, 300))),
                            room, building(room) or dice.choice(("Via Roma 5, Milano", "Isola"))))
    return sorted(found, key=lambda x: x.start)


def campus(dice):
    """The university's page of the day that is asked for, with other bookings every time. Sometimes it doesn't answer."""
    def get_text(url, service, timeout):
        if dice.random() < 0.2:
            raise Unavailable(service)
        d, m, y = map(int, re.search(r"giorno_day=(\d+)&giorno_month=(\d+)&giorno_year=(\d+)", url).groups())
        some = lambda: dice.choice(([], ["08:15-19:15 ANALISI"], ["10:15-12:15 FISICA <1>", "14:15-15:15 X"]))
        return bookings(date(y, m, d), {name: some() for name in ("3.1.4", "3.1.5", "21.S.2")})
    return get_text


class MonkeyTest(unittest.TestCase):
    """Any message, any button, new or old, in any order, with the services going up and down and the bot restarting."""

    SAID = ("Isola", "Isola alle 20:40", "Bovisa domani alle 9", "casa", "da Isola a Bovisa", "alle 21", "domani", "21", "da Bovisa", "partenze",
            "partenze Isola", "partenze casa", "/citta", "/citta Firenze", "/citta Hong Kong", "Hong Kong", "Firenze", "Paris", "/casa", "/casa 7", "/posti",
            "/viaggio", "/ritardi", "/impostazioni", "/aiuto", "/start", "/basta", "/lingua", "uni", "uni alle 9", "ciao", "grazie", "Atlantide",
            "🏠 Casa", "🚉 Partenze", "⭐ Posti", "/domani", "/oggi", "/settimana", "/lezioni", "/pausa", "/pausa 27/12", "/aule", "aule libere", "esame", "esame di Fisica",
            "esame domani 9:00 Bovisa", "esame oggi alle 22 aula 3.1.4", "exam 14 January at 9 Isola", "14 gennaio", "il 31 alle 9", "asdf qwer", "alle 25", "tra 10 minuti", "stasera", "cambia città", "🤷", "Via Roma 5")

    def test_nothing_breaks(self):
        for seed in range(6):
            with self.subTest(seed=seed), tempfile.TemporaryDirectory() as folder:
                store = Store(os.path.join(folder, "x.db"))
                self.play(random.Random(seed), store)
                store.close()

    def play(self, dice, store):
        clock, routes = Clock(at(17)), FakeRoutes()
        trains = FakeTrains(clock)
        routes.places = {"isola": [ISOLA], "bovisa": [BOVISA, ISOLA], "via roma 5": [Place("Via Roma", 43.77, 11.25)]}
        routes.towns = {"firenze": [FLORENCE], "hong kong": [HONG_KONG], "paris": [City("Paris", 48.85, 2.35, "Europe/Paris"), FLORENCE]}
        said, seen = [], ["old:1", "follow:x", "", ":", "pick:1:99", "hour::", "go:9:9", "near:home:road", "lang:zz", "set:zz", "home:", "city:0:0", "rooms:MIA:3", "rooms:x"]
        app = watcher = None
        given = dice.choice((HOME, None))
        for step in range(700):
            if app is None or dice.random() < 0.02:
                app = App(store, routes, trains, given, 250, ["S01066"] if given else [], clock)
                sky = weather(clock, *[clock.t.replace(minute=0) + timedelta(hours=n) for n in range(-1, 60) if dice.random() < 0.5], snow=dice.random() < 0.3)
                app.weather, app.rooms = dice.choice((None, sky)), dice.choice((None, Rooms(clock, campus(dice))))
                watcher = Watcher(store, routes, trains, app, said.append, clock,
                                  lambda *a: self.assertNotIn("failed", " ".join(map(str, a))))
            clock.t += timedelta(minutes=dice.choice((0, 0, 0, 1, 3, 12, 45)))
            routes.down = Unavailable("Transitous") if dice.random() < 0.1 else None
            routes.clear, routes.town = dice.random() < 0.6, dice.choice((None, FLORENCE, HONG_KONG))
            soon = clock.t.astimezone(ROME) + timedelta(minutes=dice.choice((1, 5, 30, 200)))
            routes.trips = [Trip(tuple(Leg(**vars(leg) | {"start": leg.start + (soon - at(20)), "end": leg.end + (soon - at(20))})
                                       for leg in usual_trip(20, 0).legs)) for _ in range(dice.choice((0, 1, 3)))]
            routes.last_trip = dice.choice((None, usual_trip(20, 0)))
            routes.soon = [Departure("S3", "SUBURBAN", "Saronno", soon, "it-Lombardia-Trenord_S01066", 883), Departure("14", "TRAM", "x", soon)][:dice.choice((0, 2))]
            trains.trains = {883: dice.choice((None, Unavailable("ViaggiaTreno"), live(dice.choice((0, 4, 90)), planned=soon + timedelta(minutes=13)),
                                               live(None, True, planned=soon + timedelta(minutes=13))))}
            trains.boards = {"S01066": dice.choice(([], [Board(883, "SARONNO", soon, 4, True)], Unavailable("ViaggiaTreno")))}
            act = dice.random()
            app.lessons.read = lambda data, now, tz: made_up(dice, clock.t)
            if act < 0.05:
                replies = app.file(dice.choice((b"x", b"x", b"PK", None)))
            elif act < 0.4:
                replies = app.text(dice.choice(self.SAID))
            elif act < 0.9:
                replies = app.tap(dice.choice(seen[-12:] if dice.random() < 0.7 else seen))
            else:
                replies = app.position(*dice.choice(((45.48, 9.2), (43.77, 11.25), (0, 0), (90, 180), (-90, -180))))
            self.assertTrue(replies, "an answer is always due")
            watcher.tick()
            for reply in replies + said:
                telegram_would_take(self, reply)
                seen += [data for row in reply.buttons for _, data in row]
            said.clear()
            if follow := store.get("follow"):
                self.assertIsInstance(problem(unpack(follow["trip"])), str)
                self.assertTrue(arrival(unpack(follow["trip"])))
            if app.language != "it" and dice.random() < 0.2:
                store.set("lang", "it")


if __name__ == "__main__":
    unittest.main()
