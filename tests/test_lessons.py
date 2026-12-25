import unittest
from dataclasses import replace
from datetime import datetime, timedelta

from quando_esco import agenda
from quando_esco.lessons import split
from quando_esco.model import Lesson, Place, Unavailable
from tests.helpers import BOVISA, ISOLA, ROME, at, usual_trip
from tests.test_app import Base


def lesson(title="Analisi 1", day=28, hour=11, minute=15, long=120, room="3.1.4", spot=None, month=12):
    """28 December 2026 is a Monday."""
    start = datetime(2027 if month < 12 else 2026, month, day, hour, minute, tzinfo=ROME)
    return Lesson(title, start, start + timedelta(minutes=long), room, agenda.building(room) if spot is None else spot)


DENTIST = lesson("Dentista", 29, 9, room="", spot="Via Inventata 3, Milano")


class LessonsBase(Base):
    def setUp(self):
        super().setUp()
        self.calendar = []
        self.app.lessons.read = lambda data, now, tz: self.calendar

    def send(self, *lessons):
        self.calendar = list(lessons)
        [reply] = self.app.file(b"BEGIN:VCALENDAR")
        self.check(reply)
        return reply

    def take(self, *lessons):
        return self.press(self.send(*lessons), "✅ Segui queste")

    def known(self, **spots):
        """Buildings already on the map."""
        for name, place in spots.items():
            self.app.lessons.remember(name.lstrip("_"), place)

    def saved(self):
        return [x.title for x in self.store.lessons()]


class CalendarTest(LessonsBase):
    def test_only_what_is_ticked_is_saved(self):
        reply = self.send(lesson(), lesson(day=29), DENTIST)
        self.assertEqual(self.labels(reply)[:2], ["✅ Analisi 1 · 2", "▫️ Dentista · 1"])      # no room: it may be private
        self.assertEqual(self.saved(), [])
        done = self.press(reply, "✅ Segui queste")
        self.assertIn("1 corso: 2 lezioni, dal lun 28/12 al mar 29/12", done.text)
        self.assertEqual(self.saved(), ["Analisi 1", "Analisi 1"])
        self.assertNotIn("Dentista", str(self.store.lessons()))

    def test_a_tap_changes_the_choice_and_the_next_file_remembers_it(self):
        reply = self.press(self.send(lesson(), lesson("Fisica"), DENTIST), "✅ Fisica · 1")
        self.assertIn("▫️ Fisica · 1", self.labels(reply))
        self.press(reply, "✅ Segui queste")
        self.assertIn("▫️ Fisica · 1", self.labels(self.send(lesson(), lesson("Fisica"))))

    def test_a_calendar_without_rooms_offers_everything_unticked(self):
        self.assertEqual(self.labels(self.send(DENTIST))[0], "▫️ Dentista · 1")

    def test_a_long_list_is_shorter_at_first(self):
        others = [replace(DENTIST, title=f"Impegno {i}") for i in range(20)]
        reply = self.send(lesson(), *others)
        self.assertEqual(len(reply.buttons), 7 + 2)
        self.assertEqual(len(self.press(reply, "Mostra gli altri 14").buttons), 21 + 1)

    def test_a_newer_file_replaces_the_old_one_and_says_what_changed(self):
        self.known(_3=ISOLA)
        self.take(lesson(), lesson(day=29), lesson(day=30))
        self.app.text("esame 14 gennaio 9:00 Bovisa")
        done = self.take(lesson(), lesson(day=29, hour=14), lesson(day=30))
        self.assertIn("➖ <b>Analisi 1</b>, mar 29/12 11:15", done.text)
        self.assertIn("➕ <b>Analisi 1</b>, mar 29/12 14:15", done.text)
        self.assertNotIn("28/12 11:15", done.text)
        self.assertEqual(self.saved(), ["Analisi 1"] * 3 + ["Esame"])                 # what was written by hand stays
        self.assertIn("È tutto come prima", self.take(lesson(), lesson(day=29, hour=14), lesson(day=30)).text)

    def test_a_file_sent_at_noon_doesnt_forget_the_morning(self):
        self.known(_3=ISOLA)
        self.clock.t = at(8, 0, 28)
        self.take(lesson(), lesson(hour=15))
        self.clock.t = at(14, 0, 28)
        self.take(lesson(hour=15))                     # reading starts from now: the lesson of 11:15 isn't in it
        self.assertEqual([x.start.hour for x in self.app.lessons.on(at(8, 0, 28).date())], [11, 15])

    def test_what_isnt_a_calendar(self):
        self.app.lessons.read = agenda.read
        for data, words in ((None, "troppo grande"), (b"PK\x03\x04", ".zip"), (b"<html>", "Non riesco a leggerlo"), (b"", "Non riesco a leggerlo")):
            with self.subTest(data=data):
                self.assertIn(words, self.app.file(data)[0].text)
        self.calendar = []
        self.app.lessons.read = lambda *a: []
        self.assertIn("non ci sono lezioni", self.app.file(b"x")[0].text)

    def test_cancel_and_old_buttons(self):
        reply = self.send(lesson())
        self.assertIn("non lo salvo", self.press(reply, "Annulla").text)
        self.press(reply, "✅ Segui queste")
        again = self.press(reply, "✅ Segui queste")
        self.assertIn("vecchia", again.toast)

    def test_a_real_file_from_beginning_to_end(self):
        self.app.lessons.read = agenda.read
        data = ("BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:x\r\nX-WR-TIMEZONE:Europe/Rome\r\nBEGIN:VEVENT\r\nUID:1\r\nSUMMARY:Analisi 1\r\n"
                "DTSTART;TZID=Europe/Rome:20261228T111500\r\nDTEND;TZID=Europe/Rome:20261228T131500\r\nRRULE:FREQ=WEEKLY;COUNT=3\r\n"
                "DESCRIPTION:Prof: Bianchi\\nAula: 3.1.4\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n").encode()
        self.press(self.app.file(data)[0], "✅ Segui queste")
        self.assertEqual([(x.start.day, x.room, x.spot) for x in self.store.lessons()], [(28, "3.1.4", "3"), (4, "3.1.4", "3"), (11, "3.1.4", "3")])


class BuildingsTest(LessonsBase):
    def test_one_question_for_each_building_and_only_once(self):
        self.take(lesson(), lesson("Fisica", 29, room="3.0.2"), lesson("Logica", 30, room="21.S.2"))
        self.assertIn("Dov'è l'edificio <b>3</b>", self.more[0].text)
        answer = self.app.text("Isola")
        self.assertIn("✅ <b>3</b>: Isola", answer[0].text)
        self.assertIn("Dov'è l'edificio <b>21</b>", answer[1].text)
        self.press(answer[1], "Come 3")
        self.assertIn("Alle 20:30 della sera prima", self.more[0].text)
        self.assertEqual(self.app.lessons.where(lesson(room="21.S.2")), ISOLA)
        self.press(self.send(lesson(), lesson("Logica", 30, room="21.S.2")), "✅ Segui queste")
        self.assertNotIn("Dov'è", self.more[0].text)

    def test_the_position_is_an_answer(self):
        self.take(lesson())
        self.app.position(45.477812, 9.227251)
        place = self.app.lessons.where(lesson())
        self.assertEqual((place.lat, place.lon), (45.47781, 9.22725))
        self.assertIsNone(self.app.spot)                 # the owner isn't there

    def test_more_than_one_place_with_that_name(self):
        self.routes.clear, self.routes.places["isola"] = False, [ISOLA, BOVISA]
        self.take(lesson())
        [reply] = self.app.text("Isola")
        self.press(reply, "Bovisa · Milano")
        self.assertEqual(self.app.lessons.where(lesson()), BOVISA)

    def test_skip(self):
        self.take(lesson(room="LAB"), lesson("Fisica", 29))
        self.assertIn("me lo dici", self.press(self.more[0], "Salta").text)
        self.assertIn("Dov'è l'edificio <b>3</b>", self.more[0].text)
        self.assertIsNone(self.app.lessons.where(lesson(room="LAB")))
        self.assertIn("Non so dov'è: LAB", self.ask("/lezioni").text)

    def test_an_unknown_place_can_be_written_again(self):
        self.take(lesson())
        self.assertIn("Non trovo «Atlantide»", self.ask("Atlantide").text)
        self.assertIn("Isola", self.app.text("Isola")[0].text)

    def test_a_question_in_the_middle_is_a_question(self):
        self.take(lesson())
        self.assertIn("Esci alle 20:10", self.ask("Isola alle 20:40").text)

    def test_an_address_is_searched_only_after_a_tap(self):
        there = lesson(room="", spot="Edificio Nord, Via Inventata 9, Milano")
        self.routes.places["via inventata 9, milano"] = [ISOLA]
        self.press(self.press(self.send(there), "▫️ Analisi 1 · 1"), "✅ Segui queste")
        self.assertFalse([a for a in self.routes.asked if a[0] == "find"])
        self.press(self.more[0], "🔎 Cerca questo indirizzo")
        self.assertEqual(self.app.lessons.where(there), ISOLA)

    def test_a_service_that_is_down(self):
        self.take(lesson())
        self.routes.down = Unavailable("Transitous")
        self.assertIn("non risponde", self.ask("Isola").text)
        self.routes.down = None
        self.assertIn("✅ <b>3</b>", self.app.text("Isola")[0].text)      # still the same question

    def test_change_one_later(self):
        self.known(_3=ISOLA)
        self.take(lesson())
        spots = self.press(self.ask("/lezioni"), "📍 Edifici")
        self.press(spots, "📍 3")
        self.app.text("Bovisa")
        self.assertEqual(self.app.lessons.where(lesson()), BOVISA)


class DayTest(LessonsBase):
    def setUp(self):
        super().setUp()
        self.known(_3=ISOLA)
        self.routes.trips = [usual_trip(10, 30)]       # there at 10:54, or home at 10:54
        self.clock.t = at(18, 0, 27)

    def test_tomorrow(self):
        self.take(lesson())
        reply = self.ask("/domani")
        self.assertIn("Domani, lun 28/12", reply.text)
        self.assertIn("<b>11:15</b>–13:15  Analisi 1 · 3.1.4", reply.text)
        self.assertIn("Esci alle 10:30</b>, arrivi alle 10:54", reply.text)
        self.assertIn("M1 10:32 → 🚆 S3 10:43", reply.text)
        self.assertIn("Per tornare", reply.text)
        plans = [a for a in self.routes.asked if a[0] == "plan"]
        self.assertEqual(plans, [("plan", "@home", "ISOLA", at(11, 10, 28), True), ("plan", "ISOLA", "@home", at(13, 20, 28), False)])
        card = self.press(reply, "🚶 Andata")
        self.assertIn("Milano Cadorna", card.text)
        self.assertIn("🔔 Avvisami", self.labels(card))
        self.assertFalse(card.edit)

    def test_a_plan_made_without_the_timetable_of_that_day(self):
        self.take(lesson())
        self.assertNotIn("non vedo corse", self.ask("/domani").text)
        self.routes.unknown = {at(8, 0, 28).date()}
        self.app.days.clear()
        self.assertIn("⚠️ Alla fermata di casa non vedo corse domani:", self.ask("/domani").text)
        self.routes.trips = []
        text = self.ask("/domani").text
        self.assertIn("Non trovo mezzi per quell'ora", text)            # this one already says why
        self.assertNotIn("non vedo corse", text)

    def test_the_word_alone_still_means_the_same_trip_tomorrow(self):
        self.take(lesson())
        self.clock.t, self.routes.trips = at(19, 30), [usual_trip(20, 0)]
        self.ask("Isola alle 20:40")
        self.ask("domani")
        self.assertEqual(self.planned()[2], at(20, 40, 25))

    def test_no_lessons(self):
        self.assertIn("Non ho lezioni", self.ask("/domani").text)
        self.take(lesson(day=30))
        reply = self.ask("/domani")
        self.assertIn("Niente lezioni domani", reply.text)
        self.assertIn("mer 30/12 11:15", reply.text)
        self.assertIn("Niente lezioni oggi", self.ask("/oggi").text)

    def test_two_buildings_and_no_time_to_change(self):
        near = Place("Logica", ISOLA.lat + 0.005, ISOLA.lon)       # 550 m
        self.known(_21=near, _30=BOVISA)
        self.take(lesson(), lesson("Logica", hour=13, room="21.S.2"), lesson("Fisica", hour=17, room="30.1"))
        text = self.ask("/domani").text
        self.assertIn("Alle 13:15 cambi edificio senza pausa in mezzo: sono circa 10 min a piedi", text)
        self.assertIn("Tra le 15:15 e le 17:15 cambi zona: sono circa 3 km", text)

    def test_a_break_too_short(self):
        self.known(_21=Place("Logica", ISOLA.lat + 0.005, ISOLA.lon))
        self.take(lesson(), lesson("Logica", hour=13, minute=20, room="21.S.2"))
        self.assertIn("Tra le 13:15 e le 13:20 cambi edificio: 10 min a piedi, e ne hai 5", self.ask("/domani").text)
        self.take(lesson(), lesson("Logica", hour=14, room="21.S.2"))
        self.assertNotIn("cambi edificio", self.ask("/domani").text)      # an hour is enough: nothing to say

    def test_a_building_nobody_knows(self):
        self.app.lessons.remember("LAB", None)
        self.take(lesson(hour=8, room="LAB"), lesson())
        text = self.ask("/domani").text
        self.assertIn("Non so dov'è <b>LAB</b>: conto di arrivare vicino a <b>3.1.4</b>", text)
        self.take(lesson(hour=8, room="LAB"))
        reply = self.ask("/domani")
        self.assertIn("Non so dov'è <b>LAB</b>: dimmelo", reply.text)
        self.assertIn("Dov'è <b>LAB</b>", self.press(reply, "📍 Ti dico dov'è").text)

    def test_no_timetable_yet_and_service_down(self):
        self.take(lesson())
        self.routes.every_day = False
        text = self.ask("/domani").text
        self.assertIn("Non trovo mezzi", text)
        self.assertNotIn("Esci alle", text)
        self.routes.down = Unavailable("Transitous")
        self.assertIn("non riesco a leggere gli orari", self.ask("/domani").text)

    def test_the_home_near_the_lesson_not_the_one_of_the_city_chosen_now(self):
        self.take(lesson())
        self.store.set("cities", [{"name": "Firenze", "lat": 43.77, "lon": 11.25, "tz": "Europe/Rome", "area": ""}])
        self.ask("/domani")
        self.assertEqual([a for a in self.routes.asked if a[0] == "plan"][0][1], "@home")

    def test_without_a_home(self):
        self.app.given = None
        self.take(lesson())
        reply = self.ask("/domani")
        self.assertIn("dimmi dov'è casa", reply.text)
        self.assertIn("Dov'è casa", self.press(reply, "🏠 Dimmi dov'è casa").text)

    def test_not_going_and_going_again(self):
        self.take(lesson())
        reply = self.press(self.ask("/domani"), "🚫 Non ci vado")
        self.assertIn("non ti scrivo", reply.text)
        self.assertTrue(self.app.lessons.quiet(at(1, 0, 28).date()))
        self.assertIn("Esci alle", self.press(reply, "↩️ Ci vado").text)
        self.assertFalse(self.app.lessons.quiet(at(1, 0, 28).date()))

    def test_week(self):
        self.take(lesson(), lesson("Fisica", 29), lesson(day=30), lesson("Lontana", 20, month=1))
        text = self.ask("/settimana").text
        self.assertIn("Domani, lun 28/12", text)
        self.assertIn("Fisica", text)
        self.assertNotIn("Lontana", text)
        self.assertFalse([a for a in self.routes.asked if a[0] == "plan"])      # a list: nothing is asked to the service

    def test_pause(self):
        self.take(lesson())
        self.press(self.ask("/pausa"), "1 settimana")
        self.assertEqual(self.store.get("paused"), "2027-01-03")
        self.assertIn("In pausa fino al dom 3/1", self.ask("/lezioni").text)
        self.press(self.ask("/pausa"), "▶️ Riprendi")
        self.assertIsNone(self.store.get("paused"))
        self.assertIn("gio 7/1", self.ask("/pausa fino al 7 gennaio").text)
        self.assertTrue(self.app.lessons.quiet(datetime(2027, 1, 6).date()))
        self.assertFalse(self.app.lessons.quiet(datetime(2027, 1, 7).date()))

    def test_minutes_early_and_forgetting(self):
        self.take(lesson())
        self.press(self.press(self.ask("/lezioni"), "⏱ Anticipo"), "0")
        self.ask("/domani")
        self.assertEqual([a for a in self.routes.asked if a[0] == "plan"][0][3], at(11, 15, 28))
        self.press(self.press(self.ask("/lezioni"), "🗑 Dimentica il calendario"), "Sì, dimenticalo")
        self.assertEqual(self.saved(), [])


class ExamTest(LessonsBase):
    def exam(self, text):
        replies = self.app.text(text)
        for r in replies:
            self.check(r)
        return replies

    def test_everything_at_once(self):
        for text, title in (("esame 14 gennaio 9:00 Bovisa", "Esame"), ("Esame: 14/1 alle 9 a Bovisa", "Esame"), ("exam 14 January at 9 Bovisa", "Exam"),
                            ("esame di Fisica 2 il 14 gennaio alle 9 Bovisa", "Esame di Fisica 2"), ("appello di Logica a Bovisa giovedì 14 gennaio ore 9", "Appello di Logica"),
                            ("esame di analisi alle 9 del 14 gennaio in Bovisa", "Esame di analisi")):
            with self.subTest(text=text):
                self.store.save_lessons("hand", [])
                [reply] = self.exam(text)
                self.assertIn(f"Segnato: <b>{title}</b>, gio 14/1 09:00 · Bovisa", reply.text)
                [x] = self.store.lessons("hand")
                self.assertEqual((x.start, self.app.lessons.where(x)), (datetime(2027, 1, 14, 9, tzinfo=ROME), BOVISA))

    def test_one_question_at_a_time(self):
        self.assertIn("Quando è?", self.exam("esame di Fisica")[0].text)
        self.assertIn("gio 14/1: a che ora è?", self.exam("14 gennaio")[0].text)
        self.assertIn("Dov'è?", self.exam("alle 9")[0].text)
        self.assertIn("Segnato: <b>Esame di Fisica</b>, gio 14/1 09:00 · Bovisa", self.exam("Bovisa")[0].text)
        self.assertFalse([a for a in self.routes.asked if a[0] == "plan"])

    def test_an_exam_left_halfway_doesnt_swallow_the_next_question(self):
        self.exam("esame")
        self.assertIn("Esci alle", self.exam("Isola alle 20:40")[0].text)
        self.assertEqual(self.saved(), [])

    def test_the_day_is_always_asked(self):
        self.assertIn("Quando è?", self.exam("esame alle 9 Bovisa")[0].text)
        self.assertIn("a che ora è?", self.exam("14 gennaio")[0].text)
        self.assertIn("gio 14/1 09:00 · Bovisa", self.exam("9")[0].text)

    def test_an_exam_during_a_pause_says_so(self):
        self.ask("/pausa 20 gennaio")
        self.assertIn("In pausa fino al mer 20/1", self.exam("esame 14 gennaio 9:00 Bovisa")[0].text)
        self.assertNotIn("In pausa", self.exam("esame 21 gennaio 9:00 Bovisa")[0].text)

    def test_which_place(self):
        self.routes.clear, self.routes.places["bovisa"] = False, [ISOLA, BOVISA]
        self.assertIn("Segnato", self.press(self.exam("esame 14 gennaio 9:00 Bovisa")[0], "Bovisa · Milano").text)

    def test_a_room_instead_of_a_place(self):
        replies = self.exam("esame di Fisica 14 gennaio 9:00 aula 3.1.4")
        self.assertIn("· 3.1.4", replies[0].text)
        self.assertIn("Dov'è l'edificio <b>3</b>", replies[1].text)
        self.known(_3=ISOLA)
        self.assertEqual(len(self.exam("esame di Logica 15 gennaio 9:00 aula 3.1.4")), 1)

    def test_impossible_days_and_the_past(self):
        self.assertIn("Quel giorno non esiste", self.exam("esame 31 febbraio 9:00 Bovisa")[0].text)
        self.assertIn("Quell'ora non esiste", self.exam("esame 14 gennaio 27:00 Bovisa")[0].text)
        self.assertIn("già passata", self.exam("esame oggi alle 9:00 Bovisa")[0].text)

    def test_remove(self):
        [reply] = self.exam("esame 14 gennaio 9:00 Bovisa")
        self.assertIn("Tolto", self.press(reply, "🗑 Togli").text)
        self.exam("esame 14 gennaio 9:00 Bovisa")
        self.press(self.press(self.ask("/lezioni"), "🗑 Togli un esame"), "❌ Esame · gio 14/1")
        self.assertEqual(self.saved(), [])

    def test_the_way_back_isnt_guessed(self):
        self.exam("esame domani 9:00 Bovisa")
        self.routes.trips = [usual_trip(8, 20)]
        text = self.ask("/domani").text
        self.assertIn("Esci alle 08:20", text)
        self.assertNotIn("Per tornare", text)

    def test_other_words_are_not_exams(self):
        self.assertIsNone(self.app.lessons.exam("esamificio alle 9"))
        self.assertIsNone(self.app.lessons.exam("Isola alle 21"))

    def test_split(self):
        self.assertEqual(split("di Fisica 14 gennaio 9:00 Bovisa"), ("di Fisica", "14 gennaio 9:00 Bovisa"))
        self.assertEqual(split("14 gennaio 9:00 Bovisa"), ("", "14 gennaio 9:00 Bovisa"))


if __name__ == "__main__":
    unittest.main()
