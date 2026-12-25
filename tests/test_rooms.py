"""The rooms of the Politecnico: what its page says, and what the bot does with it."""
import random
import unittest
from datetime import date, timedelta
from pathlib import Path

from quando_esco.model import Place, Unavailable
from quando_esco.rooms import Rooms, campus_near
from tests.helpers import BOVISA, HOME, Clock, at, bookings, rooms
from tests.test_daily import DailyBase
from tests.test_lessons import LessonsBase, lesson

PAGE = (Path(__file__).parent / "fixtures" / "aule.html").read_text(encoding="utf-8")
LEONARDO = Place("Edificio 3", 45.4781, 9.2273, "Milano")
MONDAY = date(2026, 12, 28)
USUAL = {"3.1.4": ["11:15-13:15 ANALISI MATEMATICA 1 099001 - ROSSI MARIO"], "3.0.1": ["08:15-12:15 CHIMICA 099002 - VERDI ANNA"], "3.0.2": [],
         "3.1.1": ["14:15-16:15 FISICA 099003 - BIANCHI LUCA"], "21.S.2": ["09:15-10:15 ECONOMIA 099004 - NERI CARLA"]}


class PageTest(unittest.TestCase):
    """A few rows of the real page of 15 December 2026, with invented courses and people."""

    def setUp(self):
        self.asked, self.answer, self.clock = [], PAGE, Clock(at(9, 0, 15))

        def get_text(url, service, timeout):
            self.asked.append(url)
            if isinstance(self.answer, Exception):
                raise self.answer
            return self.answer
        self.rooms = Rooms(self.clock, get_text)
        self.day = date(2026, 12, 15)

    def test_every_room_with_its_building_and_hours(self):
        page = self.rooms.page("MIA", self.day)
        self.assertEqual({name: r.building for name, r in page.rooms.items()}, {
            "2.2.5 - VIRTUAL LAB": "2", "3.0.1": "3", "3.0.2": "3", "3.0.3": "3", "3.1.1": "3", "3.1.4": "3", "3.1.5": "3", "21.S.1": "21", "21.S.2": "21", "T.0.4": "13"})
        self.assertEqual([(b.start, b.end) for b in page.rooms["3.1.1"].bookings],
                         [(at(8, 15, 15), at(10, 15, 15)), (at(10, 15, 15), at(12, 15, 15)), (at(13, 15, 15), at(16, 15, 15)), (at(16, 15, 15), at(18, 15, 15))])
        self.assertEqual((page.opens, page.closes), (at(8, 0, 15), at(21, 0, 15)))           # this one goes on until midnight
        self.assertFalse(page.empty)

    def test_two_bookings_at_the_same_time_take_a_second_row(self):
        """It has no name of its own: it belongs to the room above."""
        found = self.rooms.page("MIA", self.day).rooms["T.0.4"].bookings
        self.assertEqual(len(found), 4)
        self.assertEqual([b.end for b in found if b.start == at(8, 15, 15)], [at(12, 15, 15)] * 2)

    def test_free_for_the_whole_time_and_until_when(self):
        page = self.rooms.page("MIA", self.day)
        free = lambda start, end: {r.name: until for r, until in page.free(start, end)}
        self.assertEqual(free(at(12, 15, 15), at(13, 15, 15)), {"3.1.1": at(13, 15, 15), "3.1.5": at(13, 15, 15), "T.0.4": at(13, 15, 15)})
        self.assertNotIn("3.1.1", free(at(12, 15, 15), at(13, 30, 15)))
        self.assertEqual(free(at(18, 30, 15), at(19, 0, 15))["3.1.1"], page.closes)

    def test_in_the_order_of_the_doors(self):
        self.answer = bookings(self.day, {name: [] for name in ("3.1.11", "3.1.2", "B.4.3", "BELTRAMI", "3.0.1", "21.S.1")})
        self.assertEqual([r.name for r, _ in self.rooms.page("MIA", self.day).free(at(9, 0, 15), at(10, 0, 15))],
                         ["3.0.1", "3.1.2", "3.1.11", "21.S.1", "B.4.3", "BELTRAMI"])

    def test_a_name_with_something_more(self):
        page = self.rooms.page("MIA", self.day)
        self.assertEqual(page.find("2.2.5").name, "2.2.5 - VIRTUAL LAB")
        self.assertEqual(page.find(" 21.s.2 ").name, "21.S.2")
        self.assertIsNone(page.find("3.9.9"))
        self.assertIsNone(page.find(""))

    def test_the_university_only_learns_the_campus_and_the_day(self):
        self.rooms.page("MIA", self.day)
        self.assertRegex(self.asked[0], r"^https://onlineservices\.polimi\.it/.*\?csic=MIA&categoria=D&.*giorno_day=15&giorno_month=12&giorno_year=2026&")

    def test_kept_for_a_quarter_of_an_hour(self):
        self.rooms.page("MIA", self.day), self.rooms.page("MIA", self.day)
        self.assertEqual(len(self.asked), 1)
        self.clock.t += timedelta(minutes=16)
        self.rooms.page("MIA", self.day)
        self.assertEqual(len(self.asked), 2)

    def test_the_page_of_another_day_or_of_another_kind_is_no_answer(self):
        for answer in ("", "<html>Manutenzione</html>", PAGE.replace("15/12/2026", "16/12/2026"), PAGE.replace("innerOrario", "x"), Unavailable("x")):
            with self.subTest(answer=str(answer)[:40]), self.assertRaises(Unavailable):
                self.answer = answer
                self.rooms.page("MIA", self.day)

    def test_a_damaged_page_is_read_or_refused(self):
        dice, read = random.Random(5), 0
        for _ in range(400):
            text = PAGE
            for _ in range(dice.choice((1, 4))):
                i = dice.randrange(len(text))
                text = text[:i] + dice.choice(("", "<td", '"', 'colspan="99999999999999"', "9" * 5000, "</tr>", "\x00")) + text[i + dice.choice((0, 5, 900)):]
            self.answer, self.rooms.pages = text, {}
            try:
                page = self.rooms.page("MIA", self.day)
                page.free(at(12, 0, 15), at(13, 0, 15)), page.held("Fisica", at(12, 0, 15), at(13, 0, 15))
                read += 1
            except Unavailable:
                pass
        self.assertGreater(read, 200)

    def test_only_near_a_campus(self):
        self.assertEqual([campus_near(p) for p in (LEONARDO, BOVISA, HOME, None)], ["MIA", "MIB", None, None])


class DayTest(DailyBase):
    """Monday 28 December: Analisi in 3.1.4 from 11:15 to 13:15."""

    def setUp(self):
        super().setUp()
        self.app.lessons.remember("3", LEONARDO)
        self.app.rooms = rooms(self.clock, MONDAY, USUAL)

    def evening(self):
        self.run_until(at(20, 31, 27))
        return self.said[0].text

    def test_the_lesson_is_there(self):
        text = self.evening()
        self.assertNotIn("⚠️", text)
        self.assertIn("Aule controllate sul sito del Politecnico.", text)

    def test_the_room_is_empty_at_that_hour(self):
        self.app.rooms = rooms(self.clock, MONDAY, USUAL | {"3.1.4": ["08:15-11:15 CHIMICA", "13:15-15:15 CHIMICA"]})
        text = self.evening()
        self.assertIn("⚠️ <b>Analisi 1</b>: alle 11:15 l'aula 3.1.4 risulta libera. La lezione potrebbe essere saltata o spostata.", text)
        self.assertNotIn("Aule controllate", text)

    def test_the_lesson_has_moved(self):
        moved = USUAL | {"3.1.4": [], "21.S.2": ["11:15-13:15 ANALISI MATEMATICA 1 099001 - ROSSI MARIO"]}
        self.app.rooms = rooms(self.clock, MONDAY, moved)
        self.assertIn("⚠️ <b>Analisi 1</b>: alle 11:15 risulta in aula 21.S.2, non in 3.1.4.", self.evening())

    def test_the_same_course_in_two_other_rooms_says_nothing_about_where(self):
        """Big courses are held for more groups at the same hour."""
        two = USUAL | {"3.1.4": [], "21.S.2": ["11:15-13:15 ANALISI MATEMATICA 1 - ROSSI"], "3.0.2": ["11:15-13:15 ANALISI MATEMATICA 1 - VERDI"]}
        self.app.rooms = rooms(self.clock, MONDAY, two)
        self.assertIn("l'aula 3.1.4 risulta libera", self.evening())

    def test_a_day_with_nothing_at_all_is_probably_a_holiday(self):
        self.app.rooms = rooms(self.clock, MONDAY, {name: [] for name in USUAL})
        text = self.evening()
        self.assertIn("⚠️ Quel giorno al Politecnico risulta tutto vuoto: forse non c'è lezione.", text)
        self.assertEqual(text.count("⚠️"), 1)

    def test_a_room_the_page_doesnt_have_isnt_judged(self):
        self.store.save_lessons("file", [lesson(room="3.9.9")])
        text = self.evening()
        self.assertNotIn("⚠️", text)
        self.assertNotIn("Aule controllate", text)

    def test_a_lesson_in_two_rooms(self):
        for first, second, there in ((["11:15-13:15 ANALISI"], [], True), ([], ["11:15-13:15 ANALISI"], True), ([], [], False)):
            with self.subTest(first=first, second=second):
                self.store.save_lessons("file", [lesson(room="3.1.4, 3.1.5")])
                self.app.rooms = rooms(self.clock, MONDAY, USUAL | {"3.1.4": first, "3.1.5": second})
                self.assertEqual("risulta libera" not in self.app.text("/domani")[0].text, there)

    def test_an_exam_without_an_end_and_an_hour_written_a_bit_early(self):
        for hour, minute, there in ((11, 15, True), (11, 0, True), (14, 0, False)):
            with self.subTest(hour=hour, minute=minute):
                self.store.save_lessons("file", [lesson("Esame", hour=hour, minute=minute, long=0)])
                self.assertEqual("risulta libera" not in self.app.text("/domani")[0].text, there)

    def test_without_an_answer_the_plan_comes_anyway(self):
        def down(url, service, timeout):
            raise Unavailable(service)
        self.app.rooms = Rooms(self.clock, down)
        text = self.evening()
        self.assertIn("Esci alle 10:30", text)
        self.assertNotIn("Aule controllate", text)

    def test_away_from_the_campus_nothing_is_asked(self):
        self.app.lessons.remember("3", HOME)
        self.app.rooms = Rooms(self.clock, None)
        self.assertNotIn("Aule controllate", self.evening())

    def test_cancelled_in_the_morning_is_said_before_leaving(self):
        """The one message that saves the trip."""
        self.evening()
        self.app.rooms = rooms(self.clock, MONDAY, USUAL | {"3.1.4": []})
        self.run_until(at(10, 21, 28))
        self.assertIn("Tra 10 minuti esci", self.said[-1].text)
        self.assertIn("l'aula 3.1.4 risulta libera", self.said[-1].text)
        self.assertLess(self.said[-1].text.index("risulta libera"), self.said[-1].text.index("Tra 10 minuti"))

    def test_the_reminder_doesnt_say_what_is_fine(self):
        self.run_until(at(10, 21, 28))
        self.assertNotIn("aul", self.said[-1].text.lower())

    def test_where_to_sit_between_two_lessons(self):
        self.store.save_lessons("file", [lesson(), lesson("Fisica", hour=15, minute=15, room="3.1.1")])
        self.app.rooms = rooms(self.clock, MONDAY, USUAL | {"3.1.2": ["14:15-15:15 X"], "3.2.1": []})
        self.assertIn("📚 Dalle 13:15 alle 15:15 libere nell'edificio 3: 3.0.1, 3.0.2, 3.1.4, 3.2.1.", self.evening())

    def test_a_short_break_is_a_coffee(self):
        self.store.save_lessons("file", [lesson(), lesson("Fisica", hour=13, minute=45, room="3.1.1")])
        self.assertNotIn("📚", self.evening())

    def test_no_more_messages_than_before(self):
        self.app.rooms = rooms(self.clock, MONDAY, {name: [] for name in USUAL})
        self.run_until(at(16, 0, 28))
        with_rooms = len(self.said)
        self.setUp()
        self.app.rooms = None
        self.run_until(at(16, 0, 28))
        self.assertEqual(with_rooms, len(self.said))


class CommandTest(LessonsBase):
    """/aule, at 10:30 on Monday 28 December."""

    def setUp(self):
        super().setUp()
        self.clock.t = at(10, 30, 28)
        self.app.rooms = rooms(self.clock, MONDAY, USUAL | {"5.0.1": [], "5.0.2": [], "5.0.4": [], "5.1.1": []})

    def test_in_the_building_of_the_day(self):
        self.known(_3=LEONARDO)
        self.take(lesson())
        reply = self.ask("/aule")
        self.assertIn("📚 <b>Aule libere adesso</b> · Città Studi, edificio 3", reply.text)
        self.assertRegex(reply.text, r"<b>3\.0\.2</b>  fino a sera\n<b>3\.1\.1</b>  fino alle 14:15\n<b>3\.1\.4</b>  fino alle 11:15")
        self.assertNotIn("3.0.1", reply.text)
        self.assertIn("può essere chiusa a chiave", reply.text)

    def test_another_building_with_a_tap(self):
        self.known(_3=LEONARDO)
        self.take(lesson())
        reply = self.press(self.ask("aule libere"), "Ed. 5 · 4")
        self.assertTrue(reply.edit)
        self.assertIn("edificio 5", reply.text)
        self.assertIn("Ed. 3 · 3", self.labels(reply))

    def test_without_lessons_it_asks_which_campus(self):
        reply = self.ask("dove studio")
        self.assertEqual(self.labels(reply), ["Città Studi", "Bovisa"])
        self.assertIn("edificio 5", self.press(reply, "Città Studi").text)          # the one with more of them

    def test_from_a_shared_position(self):
        self.app.position(45.4779, 9.2271)
        self.assertIn("Città Studi", self.ask("/aule").text)

    def test_closed(self):
        self.app.position(45.4779, 9.2271)
        for t, words in ((at(6, 0, 28), "chiuse"), (at(20, 45, 28), "chiuse")):
            with self.subTest(t=t):
                self.clock.t = t
                self.app.position(45.4779, 9.2271)
                self.assertIn(words, self.ask("/aule").text)
        self.clock.t = at(10, 30, 28)
        self.app.rooms = rooms(self.clock, MONDAY, {name: [] for name in USUAL})
        self.assertIn("risulta tutto vuoto", self.ask("/aule").text)

    def test_when_the_page_doesnt_answer(self):
        self.app.position(45.4779, 9.2271)

        def down(url, service, timeout):
            raise Unavailable(service)
        self.app.rooms = Rooms(self.clock, down)
        reply = self.ask("/aule")
        self.assertIn("Politecnico di Milano non risponde", reply.text)
        self.app.rooms = rooms(self.clock, MONDAY, USUAL)
        self.assertIn("Aule libere", self.press(reply, self.labels(reply)[0]).text)

    def test_old_and_invented_buttons(self):
        for data in ("rooms:XXX:3", "rooms:", "rooms:MIA:99", "rooms:MIA:<b>"):
            with self.subTest(data=data):
                [reply] = self.app.tap(data)
                self.check(reply)
                self.assertNotIn("<b><b>", reply.text)

    def test_in_english(self):
        self.store.set("lang", "en")
        self.app.position(45.4779, 9.2271)
        self.assertIn("Free rooms now", self.ask("free rooms").text)


if __name__ == "__main__":
    unittest.main()
