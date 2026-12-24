# quando-esco

*Quando esco?* ("When do I leave?") is a Telegram bot for getting around Milan by train, metro, tram and bus. It tells you when to leave the house, and writes again if your train gets delayed.

> **Status:** going out works (trip questions, departures near home, following a trip, saving delays). Lessons from an `.ics` file come next. The details are in the [design](docs/2026-12-24-design.md).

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

> **Tu:** Navigli alle 20
>
> **Bot:** Esci alle **19:24**, arrivi alle 19:55.
> M3 → M2, scendi a Porta Genova.
> `Altri percorsi` `Avvisami se cambia` `Ultimo mezzo per tornare`

You can also send your position, to start from where you are instead of from home.

### Over time

Every day the bot writes down how late your trains really were. After a few weeks it can tell you the usual delay of *your* train, not just today's.

*The messages above are examples: the times are made up.*

## Where the data comes from

All sources are free and need no account. Tried on 24 December 2026:

| What | Source | Result |
|---|---|---|
| Routes, stops nearby, timetables | [Transitous](https://transitous.org/) | Works for ATM and Trenord |
| Train delays and platforms | ViaggiaTreno (unofficial) | Works, train by train |
| Cancelled trains | ViaggiaTreno | Expected, but no cancelled train came up during the test |
| Matching the two | Train number | Works: both use the same number |
| Live metro, tram and bus | No official open data found | **Timetable only**, and the bot says so |

## Run it

You need Docker and a bot from [@BotFather](https://t.me/BotFather).

1. Copy `.env.example` to `.env` and fill it in. `./set-token.sh` asks for the bot token without showing it.
2. `mkdir data && docker compose up -d --build`
3. `docker compose logs` shows a link that works once, for 15 minutes. Open it: from then on the bot answers only you.

| Command | What it does |
|---|---|
| `/partenze` | Next departures near home |
| `/ritardi` | How the trains at your station did in the last 30 days |
| `/casa 5` | Minutes on foot from your door to the stop |
| `/basta` | Stop following a trip |

Tests: `uv run python -m unittest discover -s tests -t .`

## Privacy

- It runs on your own server and answers only your chat.
- Your calendar, your home stop and your trip history stay there. They are never committed to this repo.
- The route service receives stops and areas, never your calendar. If you share your position, it is rounded to about 100 metres first.

## Read more

- [Design](docs/2026-12-24-design.md): how it works, the choices made and what is still open
- [Plan for going out](docs/2026-12-24-plan-going-out.md): how the first part was built
- [Similar projects](docs/similar-projects.md): what already exists and what to learn from it

## Licence

[MIT](LICENSE). Not affiliated with ATM, Trenord or Trenitalia.
