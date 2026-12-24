import unittest
from datetime import datetime
from zoneinfo import ZoneInfo

from quando_esco.asking import Ask, BadTime, parse

ROME = ZoneInfo("Europe/Rome")
NOW = datetime(2026, 12, 24, 18, 0, tzinfo=ROME)


def dt(day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 12, day, hour, minute, tzinfo=ROME)


class TestAsking(unittest.TestCase):
    def test_table(self) -> None:
        cases = [
            ("Navigli alle 20", Ask("Navigli", dt(24, 20), True, "")),
            ("Navigli", Ask("Navigli", None, True, "")),
            ("navigli ore 20", Ask("navigli", dt(24, 20), True, "")),
            ("Navigli per le 20", Ask("Navigli", dt(24, 20), True, "")),
            ("20:00 Navigli", Ask("Navigli", dt(24, 20), True, "")),
            ("alle 20 Navigli", Ask("Navigli", dt(24, 20), True, "")),
            ("Navigli entro le 20", Ask("Navigli", dt(24, 20), True, "")),
            ("Navigli alle 8", Ask("Navigli", dt(24, 20), True, "")),
            ("Navigli alle 8 di mattina", Ask("Navigli", dt(25, 8), True, "")),
            ("Navigli alle 9 di sera", Ask("Navigli", dt(24, 21), True, "")),
            ("Navigli alle 17", Ask("Navigli", dt(25, 17), True, "")),
            ("domani alle 9:30 Bovisa", Ask("Bovisa", dt(25, 9, 30), True, "")),
            ("Bovisa domani alle 9.30", Ask("Bovisa", dt(25, 9, 30), True, "")),
            ("Bovisa domani alle 8", Ask("Bovisa", dt(25, 8), True, "")),
            ("sabato alle 21.15 Isola", Ask("Isola", dt(26, 21, 15), True, "")),
            ("giovedì alle 21 Isola", Ask("Isola", dt(24, 21), True, "")),
            ("giovedi alle 9 Isola", Ask("Isola", dt(31, 9), True, "")),
            ("da Duomo a Isola alle 21 e mezza", Ask("Isola", dt(24, 21, 30), True, "Duomo")),
            ("Isola alle 21 e un quarto", Ask("Isola", dt(24, 21, 15), True, "")),
            ("da Duomo a Porta Romana", Ask("Porta Romana", None, True, "Duomo")),
            ("parto alle 19 per Navigli", Ask("Navigli", dt(24, 19), False, "")),
            ("Navigli parto alle 19", Ask("Navigli", dt(24, 19), False, "")),
            ("Navigli partendo alle 19", Ask("Navigli", dt(24, 19), False, "")),
            ("Navigli tra 20 minuti", Ask("Navigli", dt(24, 18, 20), False, "")),
            ("Navigli fra 20 min", Ask("Navigli", dt(24, 18, 20), False, "")),
            ("Navigli tra mezz'ora", Ask("Navigli", dt(24, 18, 30), False, "")),
            ("Navigli tra un'ora", Ask("Navigli", dt(24, 19, 0), False, "")),
            ("Navigli stasera alle 9", Ask("Navigli", dt(24, 21), True, "")),
            ("Navigli a mezzanotte", Ask("Navigli", dt(25, 0), True, "")),
            ("Navigli domani a mezzogiorno", Ask("Navigli", dt(25, 12), True, "")),
            ("devo andare in zona Navigli alle 20", Ask("Navigli", dt(24, 20), True, "")),
            ("voglio andare ai Navigli per le 20", Ask("Navigli", dt(24, 20), True, "")),
            ("come arrivo ai Navigli alle 20?", Ask("Navigli", dt(24, 20), True, "")),
            ("torno a casa", Ask("casa", None, True, "")),
            ("a casa", Ask("casa", None, True, "")),
            ("casa", Ask("casa", None, True, "")),
            ("Piazza 5 Giornate alle 20", Ask("Piazza 5 Giornate", dt(24, 20), True, "")),
            ("Viale Monza 140", Ask("Viale Monza 140", None, True, "")),
            ("Viale Monza 140 alle 20", Ask("Viale Monza 140", dt(24, 20), True, "")),
            ("Via Padova", Ask("Via Padova", None, True, "")),
            ("Navigli alle 20 e 30", Ask("Navigli", dt(24, 20, 30), True, "")),
            ("Navigli alle ore 20,15", Ask("Navigli", dt(24, 20, 15), True, "")),
            ("Navigli verso le 21", Ask("Navigli", dt(24, 21), True, "")),
            ("Navigli all'una", Ask("Navigli", dt(25, 1), True, "")),
            ("oggi Navigli", Ask("Navigli", None, True, "")),
        ]
        for text, expected in cases:
            with self.subTest(text=text):
                self.assertEqual(parse(text, NOW), expected)

    def test_no_destination(self) -> None:
        for text in ("alle 20", "", "domani"):
            with self.subTest(text=text):
                self.assertIsNone(parse(text, NOW))

    def test_bad_time(self) -> None:
        for text in ("Navigli alle 25", "Navigli alle 20:75", "Navigli domani", "sabato Navigli", "stasera Navigli"):
            with self.subTest(text=text):
                with self.assertRaises(BadTime):
                    parse(text, NOW)

    def test_late_night_rollover(self) -> None:
        late = datetime(2026, 12, 24, 23, 30, tzinfo=ROME)
        self.assertEqual(parse("Navigli alle 1", late), Ask("Navigli", dt(25, 1), True, ""))


if __name__ == "__main__":
    unittest.main()
