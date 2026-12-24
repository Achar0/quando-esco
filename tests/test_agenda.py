import os
import subprocess
import time
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
from zoneinfo import ZoneInfo

from quando_esco import agenda
from quando_esco.agenda import MAX_BYTES, NotACalendar, building, lessons, read
from quando_esco.model import Lesson

ROME = ZoneInfo("Europe/Rome")
NOW = datetime(2026, 12, 24, 18, 0, tzinfo=ROME)


def make_ics(*events: str, cal_props: str = "") -> bytes:
    header = "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:-//Test//Test//EN\r\n"
    if cal_props:
        header += cal_props.strip() + "\r\n"
    body = "".join(f"BEGIN:VEVENT\r\n{ev.strip()}\r\nEND:VEVENT\r\n" for ev in events)
    return (header + body + "END:VCALENDAR\r\n").encode("utf-8")


class BuildingTest(unittest.TestCase):
    def test_building_codes(self):
        cases = [
            ("3.1.4", "3"),
            ("B.1.2", "B"),
            ("b.1.2", "B"),
            ("21.S.2", "21"),
            ("6.02", "6"),
            ("BL28.1.2", "BL28"),
            ("BL.27.1.2", "BL.27"),
            ("8.0.2, 20.0.4", "8"),
            ("LAB", "LAB"),
            ("Aula Magna", "Aula Magna"),
            ("", ""),
        ]
        for room, expected in cases:
            with self.subTest(room=room):
                self.assertEqual(building(room), expected)


class RoomAndSpotTest(unittest.TestCase):
    def test_real_room_formats(self):
        cases = [
            ("AULA: B.1.2", "", "B.1.2", "B"),
            ("Prof: ROSSI MARIO\\nAula: 3.1.4", "", "3.1.4", "3"),
            ("AULA PRIMO PIANO B.0.2", "", "B.0.2", "B"),
            ("AULA: 8.0.2 / AULA: 20.0.4", "", "8.0.2, 20.0.4", "8"),
            ("Aula: 21.S.2", "", "21.S.2", "21"),
            ("Aula: 6.02", "", "6.02", "6"),
            ("Aula: LAB", "", "LAB", "LAB"),
            ("Aula Magna", "", "Aula Magna", "Aula Magna"),
            ("", "Aula B.2.1", "B.2.1", "B"),
            ("<b>Prof:</b> Bianchi<br>Aula:&nbsp;3.1.4", "", "3.1.4", "3"),
            ("Room: 101", "", "101", "101"),
            ("Room B.2.1", "", "B.2.1", "B"),
        ]
        for idx, (desc, loc, exp_room, exp_spot) in enumerate(cases):
            with self.subTest(desc=desc, loc=loc):
                ev = (
                    f"UID:fmt-{idx}\r\n"
                    f"SUMMARY:Analisi 1\r\n"
                    f"DTSTART;TZID=Europe/Rome:20261225T090000\r\n"
                    f"DTEND;TZID=Europe/Rome:20261225T110000\r\n"
                )
                if desc:
                    ev += f"DESCRIPTION:{desc}\r\n"
                if loc:
                    ev += f"LOCATION:{loc}\r\n"
                got = lessons(make_ics(ev), NOW, "Europe/Rome")
                self.assertEqual(len(got), 1)
                self.assertEqual(got[0].room, exp_room)
                self.assertEqual(got[0].spot, exp_spot)

    def test_location_place_without_room_and_with_room(self):
        ev_place_only = (
            "UID:p1\r\nSUMMARY:Fisica 1\r\n"
            "DTSTART;TZID=Europe/Rome:20261225T090000\r\n"
            "DTEND;TZID=Europe/Rome:20261225T110000\r\n"
            "LOCATION:Via Celoria 18, Milano\r\n"
        )
        ev_both = (
            "UID:p2\r\nSUMMARY:Chimica\r\n"
            "DTSTART;TZID=Europe/Rome:20261225T110000\r\n"
            "DTEND;TZID=Europe/Rome:20261225T130000\r\n"
            "DESCRIPTION:Aula: 3.1.4\r\n"
            "LOCATION:Piazza Inventata 32\r\n"
        )
        got = lessons(make_ics(ev_place_only, ev_both), NOW, "Europe/Rome")
        self.assertEqual(len(got), 2)
        self.assertEqual((got[0].room, got[0].spot), ("", "Via Celoria 18, Milano"))
        self.assertEqual((got[1].room, got[1].spot), ("3.1.4", "Piazza Inventata 32"))

    def test_prose_room_is_ignored(self):
        ev = (
            "UID:prose\r\nSUMMARY:Seminario\r\n"
            "DTSTART;TZID=Europe/Rome:20261225T090000\r\n"
            "DTEND;TZID=Europe/Rome:20261225T110000\r\n"
            "DESCRIPTION:the room was nice\r\n"
        )
        self.assertEqual(lessons(make_ics(ev), NOW, "Europe/Rome"), [])

    def test_title_whitespace_collapsed_and_truncated(self):
        long_title = "   " + "Analisi  Matematica " * 10
        ev = (
            "UID:title\r\n"
            f"SUMMARY:{long_title}\r\n"
            "DTSTART;TZID=Europe/Rome:20261225T090000\r\n"
            "DTEND;TZID=Europe/Rome:20261225T110000\r\n"
            "DESCRIPTION:Aula: 3.1.4\r\n"
        )
        got = lessons(make_ics(ev), NOW, "Europe/Rome")
        self.assertEqual(len(got), 1)
        self.assertLessEqual(len(got[0].title), 80)
        self.assertNotIn("  ", got[0].title)


class RecurrenceAndTimezoneTest(unittest.TestCase):
    def test_weekly_rrule_with_exdate_and_moved_recurrence_id(self):
        # Weekly on Fridays: Dec 25, Jan 1 (excluded), Jan 8 (moved to 14:00), Jan 15.
        series = (
            "UID:weekly-1\r\n"
            "SUMMARY:Analisi 1\r\n"
            "DTSTART;TZID=Europe/Rome:20261225T090000\r\n"
            "DTEND;TZID=Europe/Rome:20261225T110000\r\n"
            "RRULE:FREQ=WEEKLY;COUNT=4\r\n"
            "EXDATE;TZID=Europe/Rome:20270101T090000\r\n"
            "DESCRIPTION:Aula: 3.1.4\r\n"
        )
        moved = (
            "UID:weekly-1\r\n"
            "RECURRENCE-ID;TZID=Europe/Rome:20270108T090000\r\n"
            "SUMMARY:Analisi 1\r\n"
            "DTSTART;TZID=Europe/Rome:20270108T140000\r\n"
            "DTEND;TZID=Europe/Rome:20270108T160000\r\n"
            "DESCRIPTION:Aula: 3.1.4\r\n"
        )
        got = lessons(make_ics(series, moved), NOW, "Europe/Rome")
        cet = timezone(timedelta(hours=1))
        self.assertEqual(
            [item.start for item in got],
            [
                datetime(2026, 12, 25, 9, 0, tzinfo=cet),
                datetime(2027, 1, 8, 14, 0, tzinfo=cet),
                datetime(2027, 1, 15, 9, 0, tzinfo=cet),
            ],
        )

    def test_dst_series_keeps_local_hour_with_fixed_offsets(self):
        # Clocks spring forward in Europe/Rome on 2027-03-28.
        series = (
            "UID:dst-1\r\n"
            "SUMMARY:Geometria\r\n"
            "DTSTART;TZID=Europe/Rome:20270322T081500\r\n"
            "DTEND;TZID=Europe/Rome:20270322T101500\r\n"
            "RRULE:FREQ=WEEKLY;COUNT=2\r\n"
            "DESCRIPTION:Aula: B.1.2\r\n"
        )
        got = lessons(make_ics(series), NOW, "Europe/Rome")
        self.assertEqual(len(got), 2)
        self.assertEqual(got[0].start, datetime(2027, 3, 22, 8, 15, tzinfo=timezone(timedelta(hours=1))))
        self.assertEqual(got[1].start, datetime(2027, 3, 29, 8, 15, tzinfo=timezone(timedelta(hours=2))))
        self.assertIsInstance(got[0].start.tzinfo, timezone)
        self.assertIsInstance(got[1].start.tzinfo, timezone)

    def test_utc_times_use_x_wr_timezone(self):
        ev = (
            "UID:utc-1\r\n"
            "SUMMARY:Informatica\r\n"
            "DTSTART:20261225T080000Z\r\n"
            "DTEND:20261225T100000Z\r\n"
            "DESCRIPTION:Aula: 6.02\r\n"
        )
        got = lessons(make_ics(ev, cal_props="X-WR-TIMEZONE:Europe/Rome"), NOW, "Europe/London")
        self.assertEqual(len(got), 1)
        self.assertEqual(got[0].start, datetime(2026, 12, 25, 9, 0, tzinfo=timezone(timedelta(hours=1))))


class FilteringAndSafetyTest(unittest.TestCase):
    def test_unwanted_events_are_dropped(self):
        events = [
            # All-day
            "UID:allday\r\nSUMMARY:Vacanza\r\nDTSTART;VALUE=DATE:20261225\r\nDTEND;VALUE=DATE:20261226\r\nLOCATION:Aula 3.1.4",
            # Cancelled
            "UID:canc\r\nSUMMARY:Analisi 1\r\nSTATUS:CANCELLED\r\nDTSTART;TZID=Europe/Rome:20261225T090000\r\nDTEND;TZID=Europe/Rome:20261225T110000\r\nLOCATION:Aula 3.1.4",
            # 0-minute
            "UID:zero\r\nSUMMARY:Zero\r\nDTSTART;TZID=Europe/Rome:20261225T090000\r\nDTEND;TZID=Europe/Rome:20261225T090000\r\nLOCATION:Aula 3.1.4",
            # Too long (>14h)
            "UID:long\r\nSUMMARY:Maratona\r\nDTSTART;TZID=Europe/Rome:20261225T080000\r\nDTEND;TZID=Europe/Rome:20261225T230000\r\nLOCATION:Aula 3.1.4",
            # Online via URL
            "UID:zoom\r\nSUMMARY:Tutorato\r\nDTSTART;TZID=Europe/Rome:20261225T090000\r\nDTEND;TZID=Europe/Rome:20261225T110000\r\nLOCATION:https://zoom.us/j/123456",
            # Online via keyword
            "UID:online\r\nSUMMARY:Ricevimento\r\nDTSTART;TZID=Europe/Rome:20261225T090000\r\nDTEND;TZID=Europe/Rome:20261225T110000\r\nDESCRIPTION:Aula: Teams\r\nLOCATION:Online",
            # Private event (no room, no place)
            "UID:priv\r\nSUMMARY:Dentista\r\nDTSTART;TZID=Europe/Rome:20261225T090000\r\nDTEND;TZID=Europe/Rome:20261225T100000",
        ]
        self.assertEqual(lessons(make_ics(*events), NOW, "Europe/Rome"), [])

    def test_past_dropped_and_ongoing_kept(self):
        past = (
            "UID:past\r\nSUMMARY:Passata\r\n"
            "DTSTART;TZID=Europe/Rome:20261224T150000\r\n"
            "DTEND;TZID=Europe/Rome:20261224T170000\r\n"
            "DESCRIPTION:Aula: 3.1.4"
        )
        ongoing = (
            "UID:now\r\nSUMMARY:In corso\r\n"
            "DTSTART;TZID=Europe/Rome:20261224T170000\r\n"
            "DTEND;TZID=Europe/Rome:20261224T190000\r\n"
            "DESCRIPTION:Aula: 3.1.4"
        )
        got = lessons(make_ics(past, ongoing), NOW, "Europe/Rome")
        self.assertEqual([item.title for item in got], ["In corso"])

    def test_hourly_rrule_dropped_quickly(self):
        hourly = (
            "UID:hourly\r\nSUMMARY:Spam\r\n"
            "DTSTART;TZID=Europe/Rome:20261225T080000\r\n"
            "DTEND;TZID=Europe/Rome:20261225T083000\r\n"
            "RRULE:FREQ=HOURLY\r\n"
            "DESCRIPTION:Aula: 3.1.4"
        )
        good = (
            "UID:good\r\nSUMMARY:Analisi 1\r\n"
            "DTSTART;TZID=Europe/Rome:20261225T090000\r\n"
            "DTEND;TZID=Europe/Rome:20261225T110000\r\n"
            "DESCRIPTION:Aula: 3.1.4"
        )
        t0 = time.perf_counter()
        got = lessons(make_ics(hourly, good), NOW, "Europe/Rome")
        self.assertLess(time.perf_counter() - t0, 1.0)
        self.assertEqual([item.title for item in got], ["Analisi 1"])

    def test_invalid_inputs_raise_not_a_calendar(self):
        bad_inputs = [
            b"",
            b"<html><body>Not a calendar</body></html>",
            b"PK\x03\x04\x14\x00\x00\x00zip bytes",
            b"BEGIN:VCALENDAR\r\n" + b"X" * (MAX_BYTES + 1),
            b"BEGIN:VCALENDAR\r\nBROKEN:::LINE\r\n\xff\xfe",
        ]
        for raw in bad_inputs:
            with self.subTest(size=len(raw), head=raw[:20]):
                with self.assertRaises(NotACalendar):
                    lessons(raw, NOW, "Europe/Rome")

    def test_broken_event_beside_good_one(self):
        broken = (
            "UID:bad\r\nSUMMARY:Rotto\r\n"
            "DTSTART:not-a-date\r\n"
            "DTEND:also-bad\r\n"
            "DESCRIPTION:Aula: 3.1.4"
        )
        good = (
            "UID:ok\r\nSUMMARY:Fisica 2\r\n"
            "DTSTART;TZID=Europe/Rome:20261225T100000\r\n"
            "DTEND;TZID=Europe/Rome:20261225T120000\r\n"
            "DESCRIPTION:Aula: 3.1.4"
        )
        got = lessons(make_ics(broken, good), NOW, "Europe/Rome")
        self.assertEqual([item.title for item in got], ["Fisica 2"])

    def test_duplicates_keep_one_preferring_room(self):
        no_room = (
            "UID:dup-1\r\nSUMMARY:Analisi 1\r\n"
            "DTSTART;TZID=Europe/Rome:20261225T090000\r\n"
            "DTEND;TZID=Europe/Rome:20261225T110000\r\n"
            "LOCATION:Campus Nord"
        )
        with_room = (
            "UID:dup-2\r\nSUMMARY:Analisi 1\r\n"
            "DTSTART;TZID=Europe/Rome:20261225T090000\r\n"
            "DTEND;TZID=Europe/Rome:20261225T110000\r\n"
            "DESCRIPTION:Aula: 3.1.4"
        )
        got = lessons(make_ics(no_room, with_room), NOW, "Europe/Rome")
        self.assertEqual(len(got), 1)
        self.assertEqual(got[0].room, "3.1.4")


class SubprocessReadTest(unittest.TestCase):
    def test_read_matches_lessons(self):
        data = make_ics(
            "UID:r1\r\nSUMMARY:Analisi 1\r\n"
            "DTSTART;TZID=Europe/Rome:20261225T090000\r\n"
            "DTEND;TZID=Europe/Rome:20261225T110000\r\n"
            "DESCRIPTION:Aula: B.1.2"
        )
        self.assertEqual(read(data, NOW, "Europe/Rome"), lessons(data, NOW, "Europe/Rome"))

    def test_read_raises_on_timeout(self):
        data = make_ics(
            "UID:r2\r\nSUMMARY:Analisi 1\r\n"
            "DTSTART;TZID=Europe/Rome:20261225T090000\r\n"
            "DTEND;TZID=Europe/Rome:20261225T110000\r\n"
            "DESCRIPTION:Aula: B.1.2"
        )
        with patch.object(agenda.subprocess, "run", side_effect=subprocess.TimeoutExpired("python", 40)):
            with self.assertRaises(NotACalendar):
                read(data, NOW, "Europe/Rome")


class ApartTest(unittest.TestCase):
    def test_the_reader_doesnt_know_the_secrets(self):
        """A file from outside is read by a process that has no token to give away."""
        with patch.dict(os.environ, {"BOT_TOKEN": "secret"}), patch("subprocess.run") as run:
            run.return_value = subprocess.CompletedProcess([], 0, b"[]")
            read(b"BEGIN:VCALENDAR", NOW, "Europe/Rome")
        self.assertNotIn("BOT_TOKEN", run.call_args.kwargs["env"])

    def test_a_file_made_to_explode(self):
        """An event for every minute of the year fits in one line. It must fail quickly, and alone."""
        rule = f"RRULE:FREQ=DAILY;BYHOUR={','.join(map(str, range(24)))};BYMINUTE={','.join(map(str, range(60)))}"
        bomb = make_ics(f"UID:1\r\nSUMMARY:x\r\nDTSTART:20261225T080000Z\r\nDTEND:20261225T090000Z\r\nDESCRIPTION:Aula: 3.1.4\r\n{rule}")
        with patch.object(agenda, "TIME_LIMIT", 20), self.assertRaises(NotACalendar):
            read(bomb, NOW, "Europe/Rome")

    def test_words_that_look_like_a_room(self):
        self.assertEqual(agenda._extract_rooms("Oggi in aula si parla di molte cose"), [])
        self.assertEqual(agenda._extract_rooms("Aula Rogers"), ["Rogers"])


if __name__ == "__main__":
    unittest.main()
