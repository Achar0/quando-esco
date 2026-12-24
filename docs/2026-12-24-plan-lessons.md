# Plan: lessons and exams

**Goal:** the owner sends an `.ics` file, or writes `esame 14 gennaio 9:00 Bovisa`. The evening before, the bot says when to leave; that day it reminds them, and it watches the trains.

**Design:** [design](2026-12-24-design.md), steps 1 and 2. It was tried on a real week first, and these points changed:

| Design said | Now | Why |
|---|---|---|
| Arrive 10 minutes early | 5, can be changed | With 10 the bot was much more careful than the owner is |
| Watch every trip from 45 minutes before | The same, but it only matters for trains | Metro, trams and buses in Milan have no live data |
| Ask which period to follow | Follow everything from today on. `/pausa` stops it for a while | One question less. A later file replaces the old one anyway |
| Ask where each building is | The same, and an address found in the calendar is offered as a button | The place search doesn't know most university buildings |

## Rules

- Standard library, plus one library for `.ics` files, pinned with hashes. It runs in its own short process, with a time limit: a strange file can't block the bot or fill its memory.
- Only the chosen lessons are saved: title, hours, room. The file isn't kept, links are never opened, over 5 MB it's refused.
- An address in the calendar goes to the route service only if the owner taps "search this address".
- One message the evening before, one reminder, then only changes. Every message can be silenced with one tap.
- When a timetable isn't out yet, the bot says so. It never offers a trip of another day.
- Test calendars are made up.

## Parts

| File | Job |
|---|---|
| `agenda.py` | `.ics` bytes → list of `Lesson` |
| `grammar.py`, `asking.py` | Dates: `14 gennaio`, `14/1`, `il 27` |
| `lessons.py` | The conversation: courses, buildings, exams, `/domani`, `/settimana`, `/pausa` |
| `daily.py` | Decides when to write: evening plan, check before leaving, way back |
| `store.py` | Table `lessons` |
| `telegram.py` | Receives a file |

## Steps

1. **Wrong day.** A search "be there by 9" must not answer with a trip that arrives more than 4 hours before. Test: only a trip of three days before is found → "no trips", with a note that far timetables may not be out.
2. **Dates** in both languages, not confused with streets (`via 25 Aprile`). Test: every form, impossible dates, dates already gone this year.
3. **Reading the file.** Tests: weekly repeats, cancelled and moved lessons, summer time, room in the description or in the location, two rooms, all-day events, online lessons, damaged and huge files.
4. **Saving.** A new file replaces only what came from the old one: exams written by hand stay.
5. **The conversation.** Tests: choose courses, one question per building, skip, a newer file lists what changed, exams, pause.
6. **The day.** Tests with a fake clock: evening message once, no lessons no message, day skipped, pause, service down at 20:30, bot restarted in between, another trip already followed, way back with and without trains.
7. **Whole program** with a made-up calendar and the real services, then the server.

## What is most likely to go wrong

1. A calendar with private events: they must never be followed without being chosen.
2. The bot restarted between the evening plan and the morning: the reminder must still come, once.
3. Timetables not out: the lesson is still announced, without a made-up trip.
4. A lesson removed or moved after the plan was sent: the old plan must not be used.
5. The clocks change between the evening and the morning.
