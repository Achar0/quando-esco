import unittest
from datetime import date, datetime
from time import perf_counter
from zoneinfo import ZoneInfo

from tests.helpers import at
from quando_esco.asking import HOME, Ask, BadDay, BadTime, parse, read
from quando_esco.grammar import GRAMMARS

ROME = ZoneInfo("Europe/Rome")
NOW = datetime(2026, 12, 24, 18, 0, tzinfo=ROME)      # a Thursday
TODAY, TOMORROW, SATURDAY = date(2026, 12, 24), date(2026, 12, 25), date(2026, 12, 26)


def dt(day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 12, day, hour, minute, tzinfo=ROME)


ITALIAN = [
    # an hour, and nothing else said: arrive by then, the next time it comes
    ("Navigli", Ask("Navigli")),
    ("Navigli alle 20", Ask("Navigli", dt(24, 20))),
    ("navigli ore 20", Ask("navigli", dt(24, 20))),
    ("Navigli per le 20", Ask("Navigli", dt(24, 20))),
    ("20:00 Navigli", Ask("Navigli", dt(24, 20))),
    ("alle 20 Navigli", Ask("Navigli", dt(24, 20))),
    ("Navigli entro le 20", Ask("Navigli", dt(24, 20))),
    ("Navigli alle 8", Ask("Navigli", dt(24, 20))),
    ("Navigli alle 17", Ask("Navigli", dt(25, 17))),
    ("Navigli alle 20 e 30", Ask("Navigli", dt(24, 20, 30))),
    ("Navigli alle ore 20,15", Ask("Navigli", dt(24, 20, 15))),
    ("Navigli verso le 21", Ask("Navigli", dt(24, 21))),
    ("Navigli all'una", Ask("Navigli", dt(25, 1))),
    ("Navigli a mezzanotte", Ask("Navigli", dt(25, 0))),
    ("Isola alle 21 e un quarto", Ask("Isola", dt(24, 21, 15))),
    ("Isola alle 21 meno un quarto", Ask("Isola", dt(24, 20, 45))),
    ("Isola alle 9 meno dieci", Ask("Isola", dt(24, 20, 50))),
    ("Isola alle otto", Ask("Isola", dt(24, 20))),
    ("Isola alle nove e mezza", Ask("Isola", dt(24, 21, 30))),
    # parts of the day
    ("Navigli alle 8 di mattina", Ask("Navigli", dt(25, 8), part="am")),
    ("Navigli alle 9 di sera", Ask("Navigli", dt(24, 21), part="pm")),
    ("Navigli stasera alle 9", Ask("Navigli", dt(24, 21), day=TODAY, part="pm")),
    ("Navigli questa sera alle 9", Ask("Navigli", dt(24, 21), day=TODAY, part="pm")),
    ("Isola domani sera alle 8", Ask("Isola", dt(25, 20), day=TOMORROW, part="pm")),
    ("Isola domani mattina alle 8", Ask("Isola", dt(25, 8), day=TOMORROW, part="am")),
    ("Isola domani pomeriggio alle 3", Ask("Isola", dt(25, 15), day=TOMORROW, part="pm")),
    ("Isola sabato sera alle 9", Ask("Isola", dt(26, 21), day=SATURDAY, part="pm")),
    # days
    ("domani alle 9:30 Bovisa", Ask("Bovisa", dt(25, 9, 30), day=TOMORROW)),
    ("Bovisa domani alle 9.30", Ask("Bovisa", dt(25, 9, 30), day=TOMORROW)),
    ("Bovisa domani alle 8", Ask("Bovisa", dt(25, 8), day=TOMORROW)),
    ("Bovisa dopodomani alle 8", Ask("Bovisa", dt(26, 8), day=SATURDAY)),
    ("Navigli domani a mezzogiorno", Ask("Navigli", dt(25, 12), day=TOMORROW)),
    ("sabato alle 21.15 Isola", Ask("Isola", dt(26, 21, 15), day=SATURDAY)),
    ("giovedì alle 21 Isola", Ask("Isola", dt(24, 21), day=TODAY)),
    ("giovedi alle 9 Isola", Ask("Isola", dt(31, 9), day=date(2026, 12, 31))),
    ("oggi Navigli", Ask("Navigli", day=TODAY)),
    # leaving instead of arriving
    ("parto alle 19 per Navigli", Ask("Navigli", dt(24, 19), False)),
    ("Navigli partendo alle 19", Ask("Navigli", dt(24, 19), False)),
    ("Navigli tra 20 minuti", Ask("Navigli", dt(24, 18, 20), False)),
    ("Navigli fra 20 min", Ask("Navigli", dt(24, 18, 20), False)),
    ("Navigli tra mezz'ora", Ask("Navigli", dt(24, 18, 30), False)),
    ("Navigli tra un'ora", Ask("Navigli", dt(24, 19), False)),
    ("Navigli tra 2 ore", Ask("Navigli", dt(24, 20), False)),
    # from ... to ...
    ("da Duomo a Isola alle 21 e mezza", Ask("Isola", dt(24, 21, 30), origin="Duomo")),
    ("da Duomo a Porta Romana", Ask("Porta Romana", origin="Duomo")),
    ("da casa a Isola", Ask("Isola", origin=HOME)),
    ("da Navigli a casa alle 23", Ask(HOME, dt(24, 23), origin="Navigli")),
    # what people put around it
    ("devo andare in zona Navigli alle 20", Ask("Navigli", dt(24, 20))),
    ("devo essere in Bovisa alle 20", Ask("Bovisa", dt(24, 20))),
    ("voglio andare ai Navigli per le 20", Ask("Navigli", dt(24, 20))),
    ("come arrivo ai Navigli alle 20?", Ask("Navigli", dt(24, 20))),
    ("portami a Isola", Ask("Isola")),
    ("ciao, vado a Isola alle 20", Ask("Isola", dt(24, 20))),
    # home
    ("torno a casa", Ask(HOME)),
    ("a casa", Ask(HOME)),
    ("Casa", Ask(HOME)),
    ("torno a casa alle 23", Ask(HOME, dt(24, 23))),
    ("Casa Milan", Ask("Casa Milan")),                 # a real place
    # numbers and words that belong to a name
    ("Piazza 5 Giornate alle 20", Ask("Piazza 5 Giornate", dt(24, 20))),
    ("vado alle Cinque Giornate alle 20", Ask("Cinque Giornate", dt(24, 20))),
    ("Viale Monza 140", Ask("Viale Monza 140")),
    ("Viale Monza 140 alle 20", Ask("Viale Monza 140", dt(24, 20))),
    ("Via Padova", Ask("Via Padova")),
    ("Via Leonardo da Vinci", Ask("Via Leonardo da Vinci")),
    ("Porta Venezia", Ask("Porta Venezia")),
    # a day without an hour: the hour is still missing
    ("Isola domani", Ask("Isola", day=TOMORROW)),
    ("sabato Isola", Ask("Isola", day=SATURDAY)),
    ("stasera Isola", Ask("Isola", day=TODAY, part="pm")),
    # no place: the place is still missing
    ("alle 20", Ask("", dt(24, 20))),
    ("e alle 21?", Ask("", dt(24, 21))),
    ("21", Ask("", dt(24, 21))),
    ("21:30", Ask("", dt(24, 21, 30))),
    ("21.30", Ask("", dt(24, 21, 30))),
    ("domani", Ask("", day=TOMORROW)),
    ("domani alle 9", Ask("", dt(25, 9), day=TOMORROW)),
    ("tra un'ora", Ask("", dt(24, 19), False)),
    # only where it starts
    ("da Duomo", Ask("", origin="Duomo")),
    ("da casa alle 21", Ask("", dt(24, 21), origin=HOME)),
    # the night belongs to the day before it
    ("Isola stasera a mezzanotte", Ask("Isola", dt(25, 0), day=TODAY, part="pm")),
    ("Isola sabato a mezzanotte", Ask("Isola", dt(27, 0), day=SATURDAY)),
    ("torno a casa stasera all'una", Ask(HOME, dt(25, 1), day=TODAY, part="pm")),
    # other ways to say it
    ("esco alle 19 per Isola", Ask("Isola", dt(24, 19), False)),
    ("Isola alle 9 del mattino", Ask("Isola", dt(25, 9), part="am")),
    ("come si arriva a Isola?", Ask("Isola")),
    ("vorrei andare a Isola alle 20", Ask("Isola", dt(24, 20))),
    ("andiamo a Isola alle 20", Ask("Isola", dt(24, 20))),
    ("tornare a casa", Ask(HOME)),
]

ENGLISH = [
    ("Navigli", Ask("Navigli")),
    ("Navigli at 20", Ask("Navigli", dt(24, 20))),
    ("Navigli at 8", Ask("Navigli", dt(24, 20))),
    ("Navigli at 8pm", Ask("Navigli", dt(24, 20), part="pm")),
    ("Navigli 8 pm", Ask("Navigli", dt(24, 20), part="pm")),
    ("Navigli at 8:30pm", Ask("Navigli", dt(24, 20, 30), part="pm")),
    ("Navigli at 8 am", Ask("Navigli", dt(25, 8), part="am")),
    ("Navigli at 12am", Ask("Navigli", dt(25, 0), part="am")),
    ("Navigli at 12pm", Ask("Navigli", dt(25, 12), part="pm")),
    ("20:00 Navigli", Ask("Navigli", dt(24, 20))),
    ("Navigli by 8", Ask("Navigli", dt(24, 20))),
    ("Navigli around 9", Ask("Navigli", dt(24, 21))),
    ("Navigli at half past 8", Ask("Navigli", dt(24, 20, 30))),
    ("Navigli at quarter past 8", Ask("Navigli", dt(24, 20, 15))),
    ("Navigli at a quarter to 9", Ask("Navigli", dt(24, 20, 45))),
    ("Navigli at ten to nine", Ask("Navigli", dt(24, 20, 50))),
    ("Navigli at eight", Ask("Navigli", dt(24, 20))),
    ("Navigli at 9 o'clock", Ask("Navigli", dt(24, 21))),
    ("Navigli at noon", Ask("Navigli", dt(25, 12))),
    ("Navigli at midnight", Ask("Navigli", dt(25, 0))),
    ("Navigli at 9 in the evening", Ask("Navigli", dt(24, 21), part="pm")),
    ("Navigli at 9 in the morning", Ask("Navigli", dt(25, 9), part="am")),
    ("Navigli tonight at 9", Ask("Navigli", dt(24, 21), day=TODAY, part="pm")),
    ("Navigli at 9 tonight", Ask("Navigli", dt(24, 21), day=TODAY, part="pm")),
    ("Navigli this evening at 9", Ask("Navigli", dt(24, 21), day=TODAY, part="pm")),
    ("Bovisa tomorrow at 9:30", Ask("Bovisa", dt(25, 9, 30), day=TOMORROW)),
    ("Bovisa tomorrow morning at 8", Ask("Bovisa", dt(25, 8), day=TOMORROW, part="am")),
    ("Bovisa tomorrow evening at 8", Ask("Bovisa", dt(25, 20), day=TOMORROW, part="pm")),
    ("Isola on Saturday at 21:15", Ask("Isola", dt(26, 21, 15), day=SATURDAY)),
    ("Isola saturday night at 9", Ask("Isola", dt(26, 21), day=SATURDAY, part="pm")),
    ("today Navigli", Ask("Navigli", day=TODAY)),
    ("leaving at 19 for Navigli", Ask("Navigli", dt(24, 19), False)),
    ("Navigli leaving at 7pm", Ask("Navigli", dt(24, 19), False, part="pm")),
    ("Navigli in 20 minutes", Ask("Navigli", dt(24, 18, 20), False)),
    ("Navigli in 20 mins", Ask("Navigli", dt(24, 18, 20), False)),
    ("Navigli in half an hour", Ask("Navigli", dt(24, 18, 30), False)),
    ("Navigli in an hour", Ask("Navigli", dt(24, 19), False)),
    ("Navigli in 2 hours", Ask("Navigli", dt(24, 20), False)),
    ("from Duomo to Isola at 21:30", Ask("Isola", dt(24, 21, 30), origin="Duomo")),
    ("from Duomo to Porta Romana", Ask("Porta Romana", origin="Duomo")),
    ("Isola from Duomo at 9pm", Ask("Isola", dt(24, 21), origin="Duomo", part="pm")),
    ("from home to Isola", Ask("Isola", origin=HOME)),
    ("from Navigli to home at 11pm", Ask(HOME, dt(24, 23), origin="Navigli", part="pm")),
    ("how do I get to Isola at 8pm?", Ask("Isola", dt(24, 20), part="pm")),
    ("I need to be at Bovisa by 8pm", Ask("Bovisa", dt(24, 20), part="pm")),
    ("I want to go to the Navigli", Ask("Navigli")),
    ("take me to Isola", Ask("Isola")),
    ("hi, going to Isola at 8pm", Ask("Isola", dt(24, 20), part="pm")),
    ("home", Ask(HOME)),
    ("go home", Ask(HOME)),
    ("going home at 23", Ask(HOME, dt(24, 23))),
    ("take me home", Ask(HOME)),
    ("Viale Monza 140 at 8pm", Ask("Viale Monza 140", dt(24, 20), part="pm")),
    ("Piazza 5 Giornate at 20", Ask("Piazza 5 Giornate", dt(24, 20))),
    ("Isola tomorrow", Ask("Isola", day=TOMORROW)),
    ("Isola tonight", Ask("Isola", day=TODAY, part="pm")),
    ("at 8pm", Ask("", dt(24, 20), part="pm")),
    ("and at 21?", Ask("", dt(24, 21))),
    ("what about 9pm?", Ask("", dt(24, 21), part="pm")),
    ("21", Ask("", dt(24, 21))),
    ("tomorrow", Ask("", day=TOMORROW)),
    ("in an hour", Ask("", dt(24, 19), False)),
    ("from Duomo", Ask("", origin="Duomo")),
    ("Isola tonight at midnight", Ask("Isola", dt(25, 0), day=TODAY, part="pm")),
    ("home tonight at 1", Ask(HOME, dt(25, 1), day=TODAY, part="pm")),
    ("I leave at 19 for Isola", Ask("Isola", dt(24, 19), False)),
    ("I'm going to Isola at 20", Ask("Isola", dt(24, 20))),
    ("how to get to Isola", Ask("Isola")),
    ("I have to be in Bovisa by 20", Ask("Bovisa", dt(24, 20))),
    ("get me home", Ask(HOME)),
]


class ParseTest(unittest.TestCase):
    def table(self, language, cases):
        for text, expected in cases:
            with self.subTest(text=text):
                self.assertEqual(parse(text, NOW, GRAMMARS[language]), expected)

    def test_italian(self):
        self.table("it", ITALIAN)

    def test_english(self):
        self.table("en", ENGLISH)

    def test_nothing_said(self):
        for text in ("", "  ", "?!", "..."):
            self.assertIsNone(parse(text, NOW, GRAMMARS["it"]))

    def test_impossible_hours(self):
        for language, texts in {"it": ("Navigli alle 25", "Navigli alle 20:75", "alle 24:10", "99:99"),
                                "en": ("Navigli at 25", "Navigli at 13pm", "at 20:75")}.items():
            for text in texts:
                with self.subTest(text=text), self.assertRaises(BadTime):
                    parse(text, NOW, GRAMMARS[language])

    def test_after_midnight(self):
        late = datetime(2026, 12, 24, 23, 30, tzinfo=ROME)
        self.assertEqual(parse("Navigli alle 1", late, GRAMMARS["it"]), Ask("Navigli", dt(25, 1)))

    def test_a_missing_hour_is_read_on_the_day_already_said(self):
        for text, day, part, expected in (("21", TOMORROW, "", dt(25, 21)), ("alle 8", TOMORROW, "", dt(25, 8)),
                                          ("8", TOMORROW, "pm", dt(25, 20)), ("9:30", SATURDAY, "am", dt(26, 9, 30))):
            with self.subTest(text=text):
                got = parse(text, NOW, GRAMMARS["it"], day=day, part=part)
                self.assertEqual((got.dest, got.when), ("", expected))
        # a day in the sentence wins over the one said before
        self.assertEqual(parse("sabato alle 21", NOW, GRAMMARS["it"], day=TOMORROW, part="am").when, dt(26, 21))

    def test_summer_time_keeps_the_hour_on_the_wall(self):
        before = datetime(2027, 3, 27, 18, 0, tzinfo=ROME)       # clocks change on the 28th
        self.assertEqual(parse("Isola domani alle 9", before, GRAMMARS["it"]).when, datetime(2027, 3, 28, 9, 0, tzinfo=ROME))
        self.assertEqual(parse("Isola tra 9 ore", before, GRAMMARS["it"]).when.timestamp(), before.timestamp() + 9 * 3600)

    def test_italian_dates(self):
        jan14 = date(2027, 1, 14)
        mar1 = date(2027, 3, 1)
        mar8 = date(2027, 3, 8)
        cases = [
            ("14 gennaio", Ask("", day=jan14)),
            ("il 14 gennaio", Ask("", day=jan14)),
            ("14 gen", Ask("", day=jan14)),
            ("1° marzo", Ask("", day=mar1)),
            ("il primo marzo", Ask("", day=mar1)),
            ("l'8 marzo", Ask("", day=mar8)),
            ("14 gennaio 2027", Ask("", day=jan14)),
            ("14/1", Ask("", day=jan14)),
            ("14/01/2027", Ask("", day=jan14)),
            ("giovedì 14 gennaio", Ask("", day=jan14)),
            ("il 27", Ask("", day=date(2026, 12, 27))),
            ("il 3", Ask("", day=date(2027, 1, 3))),
            ("24 dicembre", Ask("", day=TODAY)),
            ("Bovisa il 14 gennaio alle 9", Ask("Bovisa", datetime(2027, 1, 14, 9, 0, tzinfo=ROME), True, day=jan14)),
            ("14 gennaio 9:00 Bovisa", Ask("Bovisa", datetime(2027, 1, 14, 9, 0, tzinfo=ROME), True, day=jan14)),
            ("Isola 14/1", Ask("Isola", day=jan14)),
            ("14 gennaio sera alle 8", Ask("", datetime(2027, 1, 14, 20, 0, tzinfo=ROME), day=jan14, part="pm")),
            ("Bovisa 28 marzo alle 9", Ask("Bovisa", datetime(2027, 3, 28, 9, 0, tzinfo=ROME), day=date(2027, 3, 28))),
        ]
        self.table("it", cases)

    def test_english_dates(self):
        jan14 = date(2027, 1, 14)
        cases = [
            ("14 January", Ask("", day=jan14)),
            ("January 14", Ask("", day=jan14)),
            ("14th of January", Ask("", day=jan14)),
            ("Jan 14th", Ask("", day=jan14)),
            ("on the 14th", Ask("", day=jan14)),
            ("14/1", Ask("", day=jan14)),
            ("January 14, 2027", Ask("", day=jan14)),
            ("Thursday 14 January", Ask("", day=jan14)),
            ("Thursday, January 14", Ask("", day=jan14)),
            ("on the 27th", Ask("", day=date(2026, 12, 27))),
            ("on the 3rd", Ask("", day=date(2027, 1, 3))),
            ("Bovisa on 14 January at 9", Ask("Bovisa", datetime(2027, 1, 14, 9, 0, tzinfo=ROME), day=jan14)),
            ("14 January evening at 8", Ask("", datetime(2027, 1, 14, 20, 0, tzinfo=ROME), day=jan14, part="pm")),
            ("Isola 14/1", Ask("Isola", day=jan14)),
            # "may" as a verb must not be treated as the month May
            ("may go to Bovisa at 9", Ask("may go to Bovisa", dt(24, 21))),
        ]
        self.table("en", cases)

    def test_streets_and_times_are_not_dates(self):
        cases = [
            ("via 25 Aprile alle 9", Ask("via 25 Aprile", dt(24, 21))),
            ("piazza 25 aprile", Ask("piazza 25 aprile")),
            ("piazzale 25 aprile", Ask("piazzale 25 aprile")),
            ("viale 25 aprile", Ask("viale 25 aprile")),
            ("largo 25 aprile", Ask("largo 25 aprile")),
            ("corso 25 aprile", Ask("corso 25 aprile")),
            ("ponte 25 aprile", Ask("ponte 25 aprile")),
            ("via 4 Novembre 12", Ask("via 4 Novembre 12")),
            ("via 25 Aprile il 14 gennaio alle 9", Ask("via 25 Aprile", datetime(2027, 1, 14, 9, 0, tzinfo=ROME), day=date(2027, 1, 14))),
            ("14.30", Ask("", dt(25, 14, 30))),
            ("9:30", Ask("", dt(24, 21, 30))),
        ]
        self.table("it", cases)

    def test_bad_dates_and_leap_day(self):
        self.assertTrue(issubclass(BadDay, BadTime))
        for language, texts in {
            "it": ("31/2", "45/1", "14 gennaio 2026", "14 gennaio 2029", "29 febbraio"),
            "en": ("31/2", "45/1", "January 14, 2026", "January 14, 2029", "February 29"),
        }.items():
            for text in texts:
                with self.subTest(language=language, text=text), self.assertRaises(BadDay):
                    parse(text, NOW, GRAMMARS[language])

        # 29 February without a year resolves when the next leap day is within 400 days.
        in_2027 = datetime(2027, 2, 1, 10, 0, tzinfo=ROME)
        self.assertEqual(parse("29 febbraio", in_2027, GRAMMARS["it"]).day, date(2028, 2, 29))
        self.assertEqual(parse("February 29", in_2027, GRAMMARS["en"]).day, date(2028, 2, 29))


class ReadTest(unittest.TestCase):
    """The chosen language first; another one when it explains more of the sentence."""

    def test_the_other_language_is_understood_too(self):
        for text, chosen, expected in (
                ("Navigli at 8pm", "it", Ask("Navigli", dt(24, 20), part="pm")),
                ("from Duomo to Isola", "it", Ask("Isola", origin="Duomo")),
                ("go home", "it", Ask(HOME)),
                ("Isola domani", "en", Ask("Isola", day=TOMORROW)),
                ("torno a casa alle 23", "en", Ask(HOME, dt(24, 23))),
                ("20:00 Navigli tomorrow", "it", Ask("Navigli", dt(25, 20), day=TOMORROW))):
            with self.subTest(text=text):
                self.assertEqual(read(text, NOW, chosen), expected)

    def test_place_names_are_left_alone(self):
        for chosen in ("it", "en"):
            for text in ("Porta Venezia", "Casa Milan", "Viale Monza 140", "Via Leonardo da Vinci", "Lambrate", "Rho Fiera"):
                with self.subTest(text=text, chosen=chosen):
                    self.assertEqual(read(text, NOW, chosen), Ask(text))

    def test_impossible_hours_in_either_language(self):
        for text in ("Navigli alle 25", "Navigli at 25"):
            with self.assertRaises(BadTime):
                read(text, NOW, "it")

    def test_nothing_said(self):
        self.assertIsNone(read(" ", NOW, "en"))

    def test_long_nonsense_is_quick(self):
        for text in ("a " * 2000, "alle " * 800, "da a " * 800, "from to " * 500, "at " * 1300, "9" * 4000, " e" * 2000):
            start = perf_counter()
            for chosen in ("it", "en"):
                try:
                    read(text, NOW, chosen)
                except BadTime:
                    pass
            self.assertLess(perf_counter() - start, 0.5, text[:12])


class NamesWithADateTest(unittest.TestCase):
    def test_a_place_is_not_a_date(self):
        for place in ("Sesto 1° Maggio", "Sesto 1º Maggio", "Sesto primo maggio", "P.za 25 Aprile", "V.le 24 Maggio", "Lungotevere 8 Settembre"):
            with self.subTest(place=place):
                ask = read(f"{place} alle 20", at(18), "it")
                self.assertEqual((ask.dest, ask.day, ask.when), (place, None, at(20)))


if __name__ == "__main__":
    unittest.main()
