# Going out: implementation plan

> For agentic workers: do the tasks in order, test first, and tick the boxes. Tasks 1-5 don't touch the network: every test uses `tests/fixtures/` or data written in the test.

**Goal:** answer "Navigli alle 20" in a Telegram chat with when to leave, show the next departures near home, follow a trip, and start saving train delays.

**Architecture:** small modules with plain data between them. `routes` and `trains` are the only ones that know the outside services; `app` decides what to answer; `telegram` only carries messages; `watcher` runs once a minute.

**Tech stack:** Python 3.13, standard library only (`urllib`, `sqlite3`, `zoneinfo`, `unittest`). `uv` for running. One Docker container.

**Spec:** [design](2026-12-24-design.md)

## Global constraints

- Messages to the owner are in Italian, code and comments in English. Comments are brief and say why.
- All times inside the program are timezone-aware, in `Europe/Rome`. Never `datetime.now()` inside a function: the time comes in as an argument or a `now` callable.
- **An unknown delay is `None`, never 0.**
- No personal data in the repo: no home stop, no coordinates of the home, no token. Tests use Duomo, Isola, Bovisa, Navigli.
- Every request to Transitous carries `User-Agent: quando-esco/0.1 (<contact>)`. No more than 500 requests to it a day.
- Test command, from the repo root: `uv run python -m unittest discover -s tests -t .`

## Review focus

1. A place with numbers in it ("Piazza 5 Giornate alle 20", "Viale Monza 140"): the number isn't a time.
2. A service that answers with an empty body, HTML or an error: `Unavailable`, never a crash and never "no delay".
3. A train that starts before midnight and is taken after it: the right day's train is read.
4. A button from an old answer: nothing happens except a short explanation.
5. A train that was never detected: "no live data", not "on time".

## Files

| File | Job |
|---|---|
| `quando_esco/model.py` | The plain data |
| `quando_esco/asking.py` | Words to a question |
| `quando_esco/web.py` | One GET that returns JSON or raises `Unavailable` |
| `quando_esco/routes.py` | Transitous: places, trips, departures |
| `quando_esco/trains.py` | ViaggiaTreno: one train, one station board |
| `quando_esco/live.py` | Puts delays on a trip and judges it |
| `quando_esco/store.py` | SQLite: settings, chosen places, delays, followed trip |
| `quando_esco/texts.py`, `app.py`, `telegram.py`, `watcher.py`, `__main__.py` | Messages, answers, chat, timer, start |

---

### Task 1: model and asking

**Files:** create `quando_esco/__init__.py` (empty), `quando_esco/model.py`, `quando_esco/asking.py`, `tests/__init__.py` (empty), `tests/test_asking.py`, `pyproject.toml` (name `quando-esco`, version `0.1.0`, `requires-python = ">=3.13"`, no dependencies, `[tool.uv] package = false`).

**Produces:**

```python
# model.py: all frozen dataclasses
Place(name: str, lat: float, lon: float, area: str = "", stop_id: str = "")
Leg(mode: str, line: str, start: datetime, end: datetime, origin: str, dest: str,
    headsign: str = "", origin_id: str = "", dest_id: str = "", train: int | None = None,
    delay: int | None = None, cancelled: bool = False)      # mode is Transitous' word: "WALK", "SUBWAY", ...
Trip(legs: tuple[Leg, ...])     # properties: leave, arrive (first start, last end), rides (legs that aren't WALK)
Departure(line: str, mode: str, headsign: str, when: datetime, stop_id: str = "", train: int | None = None,
          delay: int | None = None, cancelled: bool = False)
class Unavailable(Exception)    # str(e) is the service's name, for the message

# asking.py
Ask(dest: str, when: datetime | None = None, arrive: bool = True, origin: str = "")   # frozen dataclass
class BadTime(Exception)
def parse(text: str, now: datetime) -> Ask | None
```

`when=None` means "now". `arrive=True`: be there by `when`. `arrive=False`: leave at `when`. `parse` returns `None` when there is no destination and raises `BadTime` for an impossible hour. The case of the place's letters is kept as written.

- [x] **Step 1: write `tests/test_asking.py`** with one subtest per line, `now` = Thursday 2026-12-24 18:00 Europe/Rome:

| Text | dest | when | arrive | origin |
|---|---|---|---|---|
| `Navigli alle 20` | Navigli | 24 Dec 20:00 | True | |
| `Navigli` | Navigli | None | True | |
| `navigli ore 20`, `Navigli per le 20`, `20:00 Navigli`, `alle 20 Navigli`, `Navigli entro le 20` | as written | 24 Dec 20:00 | True | |
| `Navigli alle 8` | Navigli | 24 Dec 20:00 (8:00 is over, 20:00 isn't) | True | |
| `Navigli alle 8 di mattina` | Navigli | 25 Dec 08:00 | True | |
| `Navigli alle 9 di sera` | Navigli | 24 Dec 21:00 | True | |
| `Navigli alle 17` | Navigli | 25 Dec 17:00 (over today) | True | |
| `domani alle 9:30 Bovisa`, `Bovisa domani alle 9.30` | Bovisa | 25 Dec 09:30 | True | |
| `Bovisa domani alle 8` | Bovisa | 25 Dec 08:00 (a day was given: no guess) | True | |
| `sabato alle 21.15 Isola` | Isola | 26 Dec 21:15 | True | |
| `giovedì alle 21 Isola` | Isola | 24 Dec 21:00 (today, still ahead) | True | |
| `giovedi alle 9 Isola` | Isola | 31 Dec 09:00 (over today: next week) | True | |
| `da Duomo a Isola alle 21 e mezza` | Isola | 24 Dec 21:30 | True | Duomo |
| `Isola alle 21 e un quarto` | Isola | 24 Dec 21:15 | True | |
| `da Duomo a Porta Romana` | Porta Romana | None | True | Duomo |
| `parto alle 19 per Navigli`, `Navigli parto alle 19`, `Navigli partendo alle 19` | Navigli | 24 Dec 19:00 | False | |
| `Navigli tra 20 minuti`, `Navigli fra 20 min` | Navigli | 24 Dec 18:20 | False | |
| `Navigli tra mezz'ora` | Navigli | 24 Dec 18:30 | False | |
| `Navigli tra un'ora` | Navigli | 24 Dec 19:00 | False | |
| `Navigli stasera alle 9` | Navigli | 24 Dec 21:00 | True | |
| `Navigli a mezzanotte` | Navigli | 25 Dec 00:00 | True | |
| `Navigli domani a mezzogiorno` | Navigli | 25 Dec 12:00 | True | |
| `devo andare in zona Navigli alle 20`, `voglio andare ai Navigli per le 20`, `come arrivo ai Navigli alle 20?` | Navigli | 24 Dec 20:00 | True | |
| `torno a casa`, `a casa`, `casa` | casa | None | True | |
| `Piazza 5 Giornate alle 20` | Piazza 5 Giornate | 24 Dec 20:00 | True | |
| `Viale Monza 140` | Viale Monza 140 | None | True | |
| `Viale Monza 140 alle 20` | Viale Monza 140 | 24 Dec 20:00 | True | |
| `Via Padova` | Via Padova (only the word "da" alone marks an origin) | None | True | |

Also: `parse("alle 20", now)`, `parse("", now)`, `parse("domani", now)` are `None`; `Navigli alle 25`, `Navigli alle 20:75` raise `BadTime`; at `now` = 23:30 `Navigli alle 1` is 25 Dec 01:00.

- [x] **Step 2: run it, see it fail. Step 3: write `model.py` and `asking.py`. Step 4: run it, see it pass.**

### Task 2: web and routes

**Files:** create `quando_esco/web.py`, `quando_esco/routes.py`, `tests/test_routes.py`.

**Produces:**

```python
# web.py
def get_json(url: str, service: str, headers: dict | None = None, timeout: float = 15, opener=urllib.request.urlopen)
    # parsed JSON. Anything else (HTTP error, timeout, empty or non-JSON body) raises Unavailable(service) from None

# routes.py
MILAN = (45.4642, 9.19)
class Routes:
    def __init__(self, contact: str, get=web.get_json, now=..., near=MILAN, daily_limit: int = 500)
    def find(self, text: str) -> list[Place]                    # best first, at most 4
    def is_clear(self, text: str, places: list[Place]) -> bool  # the first one is surely what was meant
    def plan(self, a: Place, b: Place, when: datetime, arrive: bool, rail_only: bool = False) -> list[Trip]
    def last(self, a: Place, b: Place, now: datetime) -> Trip | None
    def departures(self, stop_id: str, radius: int, count: int) -> list[Departure]
def train_number(short_name: str) -> int | None    # "S9 - 24996" -> 24996, "" -> None
def station_code(stop_id: str) -> str              # "it-Lombardia-Trenord_S01066" -> "S01066", others ""
```

Base address `https://api.transitous.org/api`. Endpoints: `/v1/geocode?text=&language=it&place=lat,lon&placeBias=5`, `/v5/plan?fromPlace=lat,lon&toPlace=lat,lon&time=<UTC, ends in Z>&arriveBy=true|false&numItineraries=5`, `/v5/stoptimes?stopId=&n=&radius=`. `rail_only` adds `transitModes=SUBWAY,TRAM,REGIONAL_RAIL,SUBURBAN`.

- `find`: keep only results whose `areas` contain a name equal to `Lombardia`; `area` is the last area's name. Drop a result when an earlier one has the same name (ignoring case) and is less than 800 m away.
- `is_clear`: one result, or the first one's name equals the text (ignoring case and accents) and no other result has that same name.
- `find` puts an exact name match before the others, otherwise the service's order stays.
- `plan` uses `scheduledStartTime`/`scheduledEndTime`; `train` is `train_number(tripShortName)`; the names `START` and `END` become the names of `a` and `b`. No itinerary: `[]`.
- `last`: `plan(..., arrive=True, rail_only=True)` with `when` = the next 03:00 after `now`; returns the trip with the latest `leave`, only if it is after `now`.
- After `daily_limit` requests on one calendar day every method raises `Unavailable("Transitous")` without calling `get`. The count starts again the next day.

- [x] **Step 1: tests** with a fake `get` that returns the fixtures and records URLs:
  - `find("Isola")` on `geocode.json`: first is `ISOLA` with a `stop_id`; the two places named `Isola` nearby are dropped; `is_clear("isola", result)` is `True`.
  - a result outside Lombardia is dropped; two same-named places 5 km apart both stay and `is_clear` is `False`.
  - `plan(...)` on `plan.json`: 3 trips; the first has `leave` 20:23 and `arrive` 20:43 Rome time, `rides` = 2, second ride `line == "S3"`, `train == 883`, `station_code(origin_id) == "S01066"`; the URL holds `arriveBy=true` and a time ending in `Z`.
  - `departures(...)` on `stoptimes.json`: rail ones have a `train`, buses have `None`, every `delay` is `None`, sorted by `when`.
  - `last`: with trips leaving 00:25, 00:45 and 01:15 returns the 01:15 one; with none after `now` returns `None`.
  - the 501st request raises `Unavailable` and doesn't call `get`; the day after it calls again.
  - `get_json`: an empty body, `<html>`, an HTTP 500 and a timeout all raise `Unavailable`.
- [x] **Step 2: fail. Step 3: write. Step 4: pass.**

### Task 3: trains

**Files:** create `quando_esco/trains.py`, `tests/test_trains.py`.

**Produces:**

```python
Stop(code: str, planned: datetime | None, delay: int | None, passed: bool, cancelled: bool)       # frozen
Train(number: int, delay: int | None, cancelled: bool, stops: dict[str, Stop], seen_at: datetime | None)   # frozen
Board(number: int, line_dest: str, planned: datetime, delay: int | None, started: bool)           # frozen
class Trains:
    def __init__(self, get=web.get_json, get_text=web.get_text, now=...)
    def train(self, number: int, station: str, planned: datetime) -> Train | None
    def board(self, station: str) -> list[Board]
```

Add `get_text` to `web.py` with the same rules, except that an empty body is a valid answer (`""`).

Base address `http://www.viaggiatreno.it/infomobilita/resteasy/viaggiatreno/`.

- `train`: `cercaNumeroTrenoTrenoAutocomplete/<number>` answers lines like `24866 - MILANO PORTA GARIBALDI - 24/12/26|24866-S01645-1798066800000`. The part after `|` is number, origin code and the day's midnight in milliseconds. For each line, `andamentoTreno/<origin>/<number>/<ms>`; keep the one that has `station` among its stops (`fermate[].id`) with a planned departure or arrival within 30 minutes of `planned`. This is what picks the right day after midnight. None fits, or empty text: `None`.
- `delay` is `None` when `oraUltimoRilevamento` is empty: the train was never seen. Otherwise `ritardo`.
- `cancelled`: `tipoTreno == "ST"` or `provvedimento == 1`.
- `Stop.planned` is `partenza_teorica`, or `arrivo_teorico` at the last stop. `Stop.passed`: `actualFermataType` in (1, 2). `Stop.cancelled`: `actualFermataType == 3`. `Stop.delay`: at a passed stop `ritardoPartenza` (`ritardoArrivo` at the last one), otherwise the train's `delay`.
- `board`: `partenze/<station>/<now as "Thu Dec 24 2026 18:00:00 GMT+0100", URL-quoted>`. English day and month names whatever the system language is. `delay` is `None` when `nonPartito` is true or `ritardo` is null.
- An answer is reused for 60 seconds.

- [x] **Step 1: tests:** on `train.json` with station `S01645`: delay 2, stop `S01645` passed with delay 3, stop `S01326` not passed with delay 2; a copy with `tipoTreno: "ST"` is cancelled; a copy with `oraUltimoRilevamento: null` has `delay is None`; a copy where `S01326` has `actualFermataType: 3` has that stop cancelled; two lines for yesterday and today, with `planned` at 00:10, pick the train whose stop time fits; empty text gives `None`; the second call within 60 seconds makes no request; `board.json` gives 2 rows, and a `nonPartito` row has `delay is None`.
- [x] **Step 2: fail. Step 3: write. Step 4: pass.**

### Task 4: live

**Files:** create `quando_esco/live.py`, `tests/test_live.py`.

**Produces:**

```python
def add_delays(trip: Trip, trains) -> Trip          # rides with a train number and a station code get delay and cancelled
def problem(trip: Trip) -> str                      # "", "cancelled" or "missed"
def arrival(trip: Trip) -> datetime                 # with delays
def rank(trips: list[Trip], when: datetime | None, arrive: bool) -> list[Trip]
```

- `add_delays`: `delay` is the stop's delay where you get on; `cancelled` if the train or either of your two stops is. `Unavailable` or `None` from `trains.train` leaves `delay=None`. One failing train doesn't stop the others.
- For all sums a negative or unknown delay counts as 0: a train that is early may still wait, and an unknown one is judged by its timetable.
- `problem`: `"missed"` when a ride's end + its delay + the walk after it is later than the next ride's start + that ride's delay.
- `arrival`: last ride's end + its delay + the walk after it. No rides: `trip.arrive`.
- `rank`: trips with a problem go last. Then, if `arrive`: those that arrive by `when`, latest `leave` first; then the late ones, earliest arrival first. If not `arrive`: earliest arrival first. Ties: fewer rides. Two trips with the same rides (line and start) count once.

- [x] **Step 1: tests** for each rule, with trips built by hand: +12 minutes on the first train breaks a 5-minute change and not a 15-minute one; both trains late by 10 stays fine; `-3` never makes a trip arrive earlier; an on-time trip that leaves later wins; a cancelled one is last even if it is the fastest; `Unavailable` leaves `None`.
- [x] **Step 2: fail. Step 3: write. Step 4: pass.**

### Task 5: store

**Files:** create `quando_esco/store.py`, `tests/test_store.py`.

**Produces:**

```python
class Store:                                        # one connection, one lock: used by two threads
    def __init__(self, path: str)
    def get(self, key: str, default=None)           # any JSON value
    def set(self, key: str, value) -> None
    def remember(self, word: str, place: Place) -> None     # word is compared without case and accents
    def recall(self, word: str) -> Place | None
    def forget(self, word: str) -> None
    def save_run(self, day: date, number: int, station: str, line: str, dest: str, planned: datetime,
                 delay: int | None, cancelled: bool = False) -> None
    def usual(self, number: int, station: str) -> tuple[int, int] | None
    def summary(self, station: str, since: date) -> list[tuple[str, int, int, int, int]]
```

- `save_run`: one row per day, number and station; a later call replaces it, but a `None` delay never erases a known one, and `cancelled` stays true once set.
- `usual`: from the 25th to the 75th percentile (nearest rank) of the last 60 known delays, negative ones counted as 0; `None` with fewer than 10.
- `summary`: per line and destination, sorted: `(line, dest, trains seen, trains 5 or more minutes late, cancelled)`. Rows with an unknown delay and not cancelled don't count.
- The file is created with mode 0600 (`os.fchmod` after opening: some servers ignore the mode at creation).

- [x] **Step 1: tests** for each rule, plus: the file's mode is `0o600`; two threads writing 200 rows each lose none; a second `Store` on the same path reads what the first one wrote.
- [x] **Step 2: fail. Step 3: write. Step 4: pass.**

### Task 6: chat, answers, watcher and container (kept by the architect)

**Files:** `telegram.py`, `app.py`, `texts.py`, `watcher.py`, `__main__.py`, their tests, `Dockerfile`, `compose.yaml`, `.env.example`, README.

- Pairing: at the first start the log shows a link that works once, for 15 minutes. After that only that private chat gets answers.
- A trip answer has the buttons `Altri percorsi`, `Avvisami`, `Ultimo per tornare`, `Altro posto`.
- `Avvisami`: a reminder 10 minutes before leaving, then a message only for a delay that moved by 3 minutes or more, a cancelled train or a lost change. A trip without trains gets only the reminder, and the bot says so.
- A shared position becomes the start of the next question for 30 minutes, rounded to 3 decimals.
- The delays of every train at the home station are saved every 5 minutes from 04:30 to 01:30.
