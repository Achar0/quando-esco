# quando-esco

*Quando esco?* ("When do I leave?") is a Telegram bot for getting around Milan by train, metro, tram and bus. It tells you when to leave the house, and writes again if your train gets delayed. It speaks **Italian and English**.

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

The bot first asks which language you prefer. From then on its answers, buttons and commands are in that language, but it understands the others too: `Navigli at 8pm` works with a bot that speaks Italian, and so does `/departures`.

| Italiano | English | What it does |
|---|---|---|
| `/partenze` | `/departures` | Next departures near you, or near home |
| `/posti` | `/places` | The places you saved |
| `/viaggio` | `/trip` | The trip it's following |
| `/ritardi` | `/delays` | How the trains at your station did in the last 30 days |
| `/impostazioni` | `/settings` | Language, minutes on foot to the stop, when to be reminded |
| `/aiuto` | `/help` | What you can ask |

### Add a language

1. Copy [`quando_esco/lang/en.py`](quando_esco/lang/en.py), translate it and add it to [`lang/__init__.py`](quando_esco/lang/__init__.py).
2. Copy the English grammar in [`quando_esco/grammar.py`](quando_esco/grammar.py) and change its words: hours, days, "from … to …".
3. Run the tests. They fail if a sentence is missing, if a command clashes with another language, or if one of your own examples isn't understood.

Tests: `uv run python -m unittest discover -s tests -t .`

## Privacy

- It runs on your own server and answers only your chat.
- Your calendar, your home stop and your trip history stay there. They are never committed to this repo.
- The route service receives stops and areas, never your calendar. If you share your position, it is rounded to about 100 metres first.

## Read more

- [Design](docs/2026-12-24-design.md): how it works, the choices made and what is still open
- [Design of the conversation](docs/2026-12-24-design-chat.md): how it talks, and the languages
- [Plan for going out](docs/2026-12-24-plan-going-out.md): how the first part was built
- [Similar projects](docs/similar-projects.md): what already exists and what to learn from it

## Licence

[MIT](LICENSE). Not affiliated with ATM, Trenord or Trenitalia.
