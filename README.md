# quando-esco

*Quando esco?* ("When do I leave?") is a Telegram bot for getting around by train, metro, tram and bus, in Milan or in **any city you choose**. It tells you when to leave the house, compares more than one source of delays, and writes again if something changes. It speaks **Italian and English**.

> **Status:** going out works, in any city (trip questions, departures, following a trip, saving delays). Lessons from an `.ics` file come next. The details are in the [design](docs/2026-12-24-design.md).

## What it does

### Before a lesson *(coming next)*

You send the bot your timetable once, as an `.ics` file. It works out each day's trips and writes to you on its own.

> **Domani:** Analisi alle 8:30.
> Esci alle **7:20** · S5 delle 7:32 · arrivo 8:14
> *Di solito questo treno fa 3–6 minuti di ritardo.*

If something changes in the morning, you get a second message:

> ⚠️ L'S5 delle 7:32 ha **+12 min**. Prendi la M2 delle 7:29: arrivi alle 8:19.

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

### In another city

`/citta Bologna` moves everything there: the names it looks for, the clock (*alle 20* in Hong Kong is 20:00 in Hong Kong) and your home, one for each city. If you send your position from far away, it offers to change city by itself.

When you choose a city, it tells you which vehicles have live delays there and which only have a timetable.

### Over time

Every day the bot writes down how late your trains really were. After a few weeks it can tell you the usual delay of *your* train, not just today's.

*The messages above are examples: the times are made up.*

## Where the data comes from

All sources are free and need no account. Tried on 24 December 2026:

| What | Source | Result |
|---|---|---|
| Routes, stops and timetables, in every city it covers | [Transitous](https://transitous.org/) | Works |
| Live metro, tram and bus | Transitous, where the operator publishes them | Seen in Rome, Turin, Naples, Bari, Florence and Paris. **Timetable only** in Milan, Genoa, Venice, Palermo, London and Hong Kong, and the bot says so |
| Trains in Italy: delays, cancellations and platforms | ViaggiaTreno (unofficial) and Transitous | Work, matched by train number |
| Buses in Bologna | [HelloBus](https://solweb.tper.it/) by TPER | Works: the hour at which the satellite expects the bus at your stop |

When two sources know the same ride, the bot compares them:

- **They agree:** you see the delay and "2 sources".
- **They don't:** you see both numbers and a warning, and it counts on the longer delay for your changes.
- **Only one says cancelled:** a warning, not a cancellation.

The sources that were tried and left out are in the [design](docs/2026-12-24-design-cities-sources.md).

## Run it

You need Docker and a bot from [@BotFather](https://t.me/BotFather).

1. Copy `.env.example` to `.env` and fill it in. `./set-token.sh` asks for the bot token without showing it.
2. `mkdir data && docker compose up -d --build`
3. `docker compose logs` shows a link that works once, for 15 minutes. Open it: from then on the bot answers only you.

The bot first asks which language you prefer. From then on its answers, buttons and commands are in that language, but it understands the others too: `Navigli at 8pm` works with a bot that speaks Italian, and so does `/departures`.

| Italiano | English | What it does |
|---|---|---|
| `/partenze` | `/departures` | Next departures near you, or near home |
| `/posti` | `/places` | The places you saved |
| `/viaggio` | `/trip` | The trip it's following |
| `/ritardi` | `/delays` | How the trains at your station did in the last 30 days |
| `/citta` | `/city` | Change city |
| `/impostazioni` | `/settings` | City, home, language, when to be reminded |
| `/aiuto` | `/help` | What you can ask |

### Add a language

1. Copy [`quando_esco/lang/en.py`](quando_esco/lang/en.py), translate it and add it to [`lang/__init__.py`](quando_esco/lang/__init__.py).
2. Copy the English grammar in [`quando_esco/grammar.py`](quando_esco/grammar.py) and change its words: hours, days, "from … to …".
3. Run the tests. They fail if a sentence is missing, if a command clashes with another language, or if one of your own examples isn't understood.

Tests: `uv run python -m unittest discover -s tests -t .`. They include damaged answers from the services, random taps on any button, and the two nights when the clocks change.

## Privacy

- It runs on your own server and answers only your chat.
- Your calendar, your home stop and your trip history stay there. They are never committed to this repo.
- The route service receives stops and points on the map, never your calendar. A position you share is rounded to about 100 metres first, also when you use it to say where home is.

## Read more

- [Design](docs/2026-12-24-design.md): how it works, the choices made and what is still open
- [Design of the conversation](docs/2026-12-24-design-chat.md): how it talks, and the languages
- [Design of cities and sources](docs/2026-12-24-design-cities-sources.md): any city, and how delays are compared
- [Plan for going out](docs/2026-12-24-plan-going-out.md): how the first part was built
- [Similar projects](docs/similar-projects.md): what already exists and what to learn from it

## Licence

[MIT](LICENSE). Not affiliated with ATM, Trenord, Trenitalia or TPER.
