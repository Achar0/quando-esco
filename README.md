# quando-esco

*Quando esco?* ("When do I leave?") is a Telegram bot for getting around by train, metro, tram and bus, in Milan or in **any city you choose**. It tells you when to leave the house, compares more than one source of delays, and writes again if something changes. It speaks **Italian and English**.

> **Status:** it works: trips in any city, delays, lessons and exams. The details are in the [design](docs/2026-12-24-design.md).

## What it does

### Before a lesson or an exam

Send the bot your calendar, as an `.ics` file. It shows the courses it found, you tick the ones to follow, and it asks once where each building is. An exam can simply be written: `esame di Fisica 14 gennaio 9:00 Bovisa`.

At 20:30 the evening before, it writes to you on its own:

> 🎓 **Domani, mar 23/2**
>
> **10:30**–12:30 Analisi 1 · 3.1.4
> **12:30**–14:30 Fisica · 21.S.2
> ⚠️ Alle 12:30 cambi edificio senza pausa in mezzo: sono circa 10 min a piedi.
>
> **Esci alle 9:41**, arrivi alle 10:22
> 🚇 M3 9:47 → 🚇 M2 9:58
>
> **Per tornare** esci alle 14:35, a casa alle 15:20
> 🚆 S5 14:49
>
> `🚶 Andata` `🏠 Ritorno` `🚫 Non ci vado`

Then:

- **Is the lesson really there?** At the Politecnico di Milano, the bot looks at the [public page of the booked rooms](https://onlineservices.polimi.it/spazi/spazi/controller/OccupazioniGiornoEsatto.do). It tells you if your room is empty at that hour, if the course is in another one, or if nothing at all is booked that day. It looks again before the reminder: a lesson cancelled in the morning is the first line you read.
- **Between two lessons**, with at least 45 minutes to spare, it says which rooms of that building are free the whole time.
- **An hour before you leave** it looks again, and tells you only if the time to leave has moved by 3 minutes or more.
- **10 minutes before you leave** you get a reminder, with the delays known by then.
- **Before the end of the last lesson** it watches your train home, and writes only if it's late or cancelled.

`/domani` and `/settimana` show the plan at any time, `/pausa` keeps it quiet for a while. A newer file replaces the old one, and the bot lists what changed.

Timetables are often published only a week or two ahead: when there's none yet for that day, the bot says so instead of guessing.

### When you go out

You write where and when, in plain words:

> **You:** Navigli alle 20
>
> **Bot:** **Esci alle 19:24** (tra 40 min)
> Arrivi alle **19:55**
>
> *Casa → Navigli · 31 min · 1 cambio*
>
> 🚶 4 min a piedi
> 🚇 **M3** verso Comasina
> 19:28 Porta Romana → 19:33 Duomo
> …
>
> `🔔 Avvisami` `🔀 Altri percorsi` `🌙 Ultimo per tornare` `⋯ Altro`

After that, a few words are enough. It remembers what you were talking about:

| You write | It understands |
|---|---|
| `alle 22`, or just `22` | The same trip, at another hour |
| `da Cadorna` | The same trip, from there |
| `e domani?` | The same trip, tomorrow |
| `Isola domani` | The place and the day. It asks the hour, with buttons |
| `torno a casa` | From the last place you went to |
| `partenze Cadorna` | What leaves from there now |
| `uni alle 9` | A place you saved with a name of your own |

You can also send your position with one tap, to start from where you are instead of from home.

### When there's a strike

In Italy, public transport strikes are announced weeks before, on a list that few people read. The bot reads it four times a day, and speaks only of the ones that touch *your* trip: that kind of transport, in that province, at that hour. You find a line in the plan of the evening before, in the reminder and under any trip you ask for:

> 🪧 **Sciopero dei treni** (Trenord): dalle 03:00 di lun 12/1 alle 02:00 di mar 13/1. Garantiti i treni dei pendolari: 6–9 e 18–21, nei giorni feriali.

It never sends a message only for this. `/scioperi`, or `c'è sciopero domani?`, lists the ones ahead near your city.

### When it rains

> ☔ **Prendi l'ombrello**: pioggia probabile al ritorno (70%).

One more line in the same places, when rain or snow is likely *while you're outdoors*: as you leave, at every stop, and as you arrive. Rain during the lesson doesn't count. The reminder before a lesson also looks at the way back, because by then the umbrella would be at home.

### When the metro closes early

On 25 December and 1 May ATM, in Milan, runs only from about 7:00 to 19:30, with no night buses. The published timetables forget it for some lines and show rides until after midnight. The bot leaves those out, looks for a train instead, even half an hour away on foot, and tells you:

> ⚠️ A Natale i mezzi ATM girano solo dalle 7 alle 19:30 circa, e di notte non ci sono bus.

### In another city

`/citta Bologna` moves everything there: the names it looks for, the clock (*alle 20* in Hong Kong is 20:00 in Hong Kong) and your home, one for each city. If you send your position from far away, it offers to change city by itself.

When you choose a city, it tells you which vehicles have live delays there and which only have a timetable.

### Over time

Every day the bot writes down how late your trains really were. After a few weeks it can tell you the usual delay of *your* train, not just today's.

If a source stops answering for two days, it tells you, once: otherwise the history would stop and nobody would notice.

*The messages above are examples: the times are made up.*

## Where the data comes from

All sources are free and need no account. Tried on 24 and 25 December 2026:

| What | Source | Result |
|---|---|---|
| Routes, stops and timetables, in every city it covers | [Transitous](https://transitous.org/) | Works. A timetable can end before the next one is out: if nothing leaves from your home stop on that day, the bot tells you, because the trips it finds are then without metro, trams and buses |
| Live metro, tram and bus | Transitous, where the operator publishes them | Seen in Rome, Turin, Naples, Bari, Florence and Paris. **Timetable only** in Milan, Genoa, Venice, Palermo, London and Hong Kong, and the bot says so |
| Trains in Italy: delays, cancellations and platforms | ViaggiaTreno (unofficial) and Transitous | Work, matched by train number |
| Buses in Bologna | [HelloBus](https://solweb.tper.it/) by TPER | Works: the hour at which the satellite expects the bus at your stop |
| Rain and snow, for the next two days | [Open-Meteo](https://open-meteo.com/) | Works everywhere. The line appears from 50%, and only if some water is expected in that hour |
| Rooms at the Politecnico di Milano | Its public page | Works. It doesn't know holidays, when every room looks free: the bot says so. A free room may still be locked |
| Strikes in Italy | [Ministry of Transport](https://scioperi.mit.gov.it/scioperi) | Works. Written by hand: when the hours aren't simple, the bot shows them as they were written |

When two sources know the same ride, the bot compares them:

- **They agree:** you see the delay and "2 sources".
- **They don't:** you see both numbers and a warning, and it counts on the longer delay for your changes.
- **Only one says cancelled:** a warning, not a cancellation.

The sources that were tried and left out are in the [design](docs/2026-12-24-design-cities-sources.md).

## Run it

You need Docker and a bot from [@BotFather](https://t.me/BotFather).

1. Put [`compose.yaml`](compose.yaml), [`.env.example`](.env.example) and [`set-token.sh`](set-token.sh) in a folder on your server.
2. Copy `.env.example` to `.env` and fill it in. `./set-token.sh` asks for the bot token without showing it.
3. `mkdir data && docker compose up -d`. It runs as user 1000, who must be able to write in `data`.
4. `docker compose logs` shows a link that works once, for 15 minutes. Open it: from then on the bot answers only you.

The image installs one library, [recurring-ical-events](https://github.com/niccokunzmann/python-recurring-ical-events), to read calendars: repeated lessons and the switch to summer time are easy to get wrong. Everything else is Python's standard library.

The bot first asks which language you prefer. From then on its answers, buttons and commands are in that language, but it understands the others too: `Navigli at 8pm` works with a bot that speaks Italian, and so does `/departures`.

| Italiano | English | What it does |
|---|---|---|
| `/partenze` | `/departures` | Next departures near you, or near home |
| `/posti` | `/places` | The places you saved |
| `/domani`, `/oggi` | `/tomorrow`, `/today` | The lessons of the day, and when to leave |
| `/settimana` | `/week` | Lessons and exams of the next seven days |
| `/lezioni` | `/lessons` | Calendar, exams, buildings, how early to be there |
| `/pausa` | `/pause` | No messages about lessons for a while |
| `/viaggio` | `/trip` | The trip it's following |
| `/ritardi` | `/delays` | How the trains at your station did in the last 30 days |
| `/aule` | `/rooms` | Rooms free now at the Politecnico di Milano (Città Studi and Bovisa), and until when |
| `/scioperi` | `/strikes` | The public transport strikes ahead near your city, in Italy |
| `/citta` | `/city` | Change city |
| `/impostazioni` | `/settings` | City, home, language, when to be reminded |
| `/aiuto` | `/help` | What you can ask |

### Show it on a display

The next time to leave home is also in a small file, `data/share/next.json`, for other programs on the same server. My [home page](https://github.com/Achar0/nas-homelab) reads it and passes it to the [display on my desk](https://github.com/Achar0/nas-homelab-desk).

```json
{"leave": 1771836060, "arrive": 1771838520, "title": "Analisi 1", "way": "🚇 M3 09:47 → 🚆 S5 09:58",
 "live": "🚇 M3 09:47 → 🚆 S5 09:58 (+6)", "checked": 1771835400, "trouble": "", "strike": ""}
```

- It holds the trip you are following, or the one written the evening before, until five minutes after the time to leave. Then it's `{}`.
- Times are in seconds since 1970. `way` is the timetable; `live` is the same with the delays read at `checked`, or empty. After ten minutes `live` is old: show `way`.
- `trouble` is `cancelled`, `missed` (a change that no longer works), `doubt` (the sources disagree) or empty.
- `strike` says who is on strike at that hour, as in `Trenord` or `treni`, or is empty.
- The folder is only for the user the bot runs as. Give another container just that folder, read-only: `./data` also holds your calendar.

### Add a language

1. Copy [`quando_esco/lang/en.py`](quando_esco/lang/en.py), translate it and add it to [`lang/__init__.py`](quando_esco/lang/__init__.py).
2. Copy the English grammar in [`quando_esco/grammar.py`](quando_esco/grammar.py) and change its words: hours, days, "from … to …".
3. Run the tests. They fail if a sentence is missing, if a command clashes with another language, or if one of your own examples isn't understood.

Tests: `uv run python -m unittest discover -s tests -t .`. They include damaged answers from the services, random taps on any button, and the two nights when the clocks change.

### Update it

On the server: `docker compose pull && docker compose up -d`. In [Dockge](https://github.com/louislam/dockge) it's the *Update* button. What the bot knows is in `data`, so nothing has to be set up again.

Where a new version comes from:

- **A change:** in a branch, with a pull request. GitHub builds the image and runs the tests inside it. Once merged, it publishes that same image.
- **The libraries, Python and uv:** once a month [Dependabot](.github/dependabot.yml) opens a pull request for each group. Green: merge it. Red: the log of the *Tests* step names what broke.
- **The system under Python:** the image is built again on the second of every month.

To go back, put the first seven characters of an older commit after the colon in `compose.yaml`, as in `ghcr.io/achar0/quando-esco:0123abc`, then `docker compose up -d`. The [list of images](https://github.com/Achar0/quando-esco/pkgs/container/quando-esco) has them all.

If a service changes its answers, nothing here turns red, because the tests use saved ones. The bot says in the chat which source has stopped answering, and `docker compose logs` has the details. The code of each source is in its own file: [`routes.py`](quando_esco/routes.py) for Transitous, [`trains.py`](quando_esco/trains.py) for ViaggiaTreno, [`hellobus.py`](quando_esco/hellobus.py) for Bologna, [`strikes.py`](quando_esco/strikes.py) for the Ministry, [`weather.py`](quando_esco/weather.py) for Open-Meteo, [`rooms.py`](quando_esco/rooms.py) for the Politecnico. The days on which ATM stops early are in [`early.py`](quando_esco/early.py).

## Privacy

- It runs on your own server and answers only your chat.
- Your calendar, your home stop and your trip history stay there. They are never committed to this repo.
- Of a calendar, only the lessons you tick are saved: name, hours and room. The file isn't kept, its links are never opened, and it's read by a separate process with limits on time and memory, that doesn't know the bot's token.
- The route service receives stops and points on the map, never your calendar. An address written in it is searched only if you tap the button for it. A position you share is rounded to about 100 metres first, also when you use it to say where home is.
- The list of strikes is downloaded whole, so the Ministry doesn't learn where you go. To know the province of a stop, the bot asks the route service for a point rounded to about a kilometre, once.
- The weather service gets points rounded to about ten kilometres, never an address.
- The Politecnico only gets the campus and the day, not which rooms or courses are yours. Its page has the names of the teachers: nothing of it is saved.

## Read more

- [Design](docs/2026-12-24-design.md): how it works, the choices made and what is still open
- [Design of the conversation](docs/2026-12-24-design-chat.md): how it talks, and the languages
- [Design of cities and sources](docs/2026-12-24-design-cities-sources.md): any city, and how delays are compared
- [Plan for going out](docs/2026-12-24-plan-going-out.md) and [for lessons](docs/2026-12-24-plan-lessons.md): how the parts were built
- [Similar projects](docs/similar-projects.md): what already exists and what to learn from it

## Licence

[MIT](LICENSE). Not affiliated with ATM, Trenord, Trenitalia, TPER or the Politecnico di Milano.

Weather data by [Open-Meteo.com](https://open-meteo.com/), under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
