# Design: a better conversation, in your language

**Why:** the first version works but is bare. It understands only whole sentences, asks you to write things again instead of offering a choice, and every tap adds one more message to the chat. It also speaks only Italian.

## What changes

### 1. Talking to it

| You write | It understands |
|---|---|
| `Navigli alle 20` | A trip |
| then `alle 22`, or just `22` | The same trip, at another hour |
| `Isola domani` | The place and the day. It asks only the hour, with buttons |
| `alle 20` | The hour. It asks only the place |
| `partenze Cadorna` | The next departures of that station |
| `ciao`, `grazie` | A short answer, not a search for a place called "Ciao" |

### 2. Tapping instead of writing

- Four buttons always under the text field: going home, departures, leaving from here (sends the position), your places.
- The answer to a trip has few buttons. The rarely used ones are behind `⋯ Altro`.
- A tap changes the message you tapped, so the chat stays short. Only what is really new is a new message.
- `Aggiorna` reads the delays again in the same message.

### 3. Your places

A place can be saved with a short name (`uni`, `palestra`) and then used in any question: `uni alle 9`. The last places are offered too.

### 4. Language

- The first question the bot asks is which language you prefer. It can be changed in the settings.
- The language decides the answers, the buttons and the command menu.
- Commands work in every language at any time: `/partenze` and `/departures` are the same.
- Questions are read in the chosen language first, then in the others. Writing `Navigli at 8pm` to an Italian bot works; it still answers in Italian.
- Italian and English to begin with. A new language is one file in `lang/` and one grammar in `grammar.py`; a test fails if a sentence is missing.

## Rules that don't change

- A timetable is never shown as if it were live. An unknown delay is called unknown.
- It writes on its own only for a trip you asked it to follow.
- One owner, one chat. Strangers get silence.
- No AI service: what you write goes only to the route service, and only the name of the place.

## Parts

| File | Job |
|---|---|
| `grammar.py` | The words of each language: hours, days, "from … to …", home |
| `asking.py` | Turns a sentence into place, day and hour, using a grammar |
| `lang/it.py`, `lang/en.py` | Everything the bot says |
| `texts.py` | Puts a trip, a list of departures and so on into words |
| `app.py` | The conversation: what was asked, what is still missing |
| `telegram.py` | Sends, changes messages, shows the buttons |
