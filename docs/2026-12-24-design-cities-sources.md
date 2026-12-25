# Design: any city, and more than one source

## Why

One source can be wrong or silent. Two that agree can be trusted, and two that disagree are worth a warning. And nothing in the bot really needs Milan: the route service covers most of Europe and many cities beyond.

## The sources

Tried on 24 December 2026.

| Source | What it adds | Where | Used |
|---|---|---|---|
| [Transitous](https://transitous.org/) | Routes and timetables; live delays, platforms and notices where the operator publishes them | Everywhere it covers. Live buses seen in Rome, Turin, Naples, Bari, Florence; live metro in Paris | Yes |
| ViaggiaTreno | Delays, cancellations and platforms of Trenitalia and Trenord trains | Italy | Yes |
| [HelloBus](https://solweb.tper.it/) | Buses seen by satellite at a stop | Bologna | Yes |
| Italo | Delays of Italo trains | Italy | No: the route service doesn't propose Italo trains, so there's nothing to check |
| Trenord's app | Delays | Lombardy | No: its answers are encrypted on purpose |
| ATM's app | Waiting times | Milan | No: behind an anti-bot filter |
| [Ministry of Transport](https://scioperi.mit.gov.it/scioperi) | Strikes | Italy | Yes, since 25 December: the old feed had only moved. The new one holds the twenty oldest announcements, so the bot reads the page, where every row has its fields as attributes |
| [Open-Meteo](https://open-meteo.com/) | Rain and snow, hour by hour | Everywhere | Yes, since 25 December: free for personal use, without an account. It gets a tenth of a degree, about ten kilometres |
| [Politecnico di Milano](https://onlineservices.polimi.it/spazi/spazi/controller/OccupazioniGiornoEsatto.do) | Which rooms are booked, hour by hour | Città Studi, Bovisa | Yes, since 25 December: a lesson moved or cancelled, rooms free between two lessons |
| [BusOne](https://proxy.busone.app/) | Live data of about 40 Italian operators | Italy | Not directly: it hands out whole networks at once. Its data belongs in Transitous, where it can be used by everybody |

## Comparing them

For each ride the bot collects what every source says, then:

| Case | What it shows | What it counts on |
|---|---|---|
| Nobody knows | "delay not known yet" | The timetable |
| One knows | The delay | That delay |
| They agree, within 4 minutes | The delay, "2 sources" | The more direct one |
| They disagree | Both numbers, and a warning | The longer delay, to be safe with changes |
| All that know say cancelled | Cancelled | The ride is out |
| One says cancelled, one says it runs | A warning, not a cancellation | The ride stays, marked as a risk |
| ViaggiaTreno answers but has never heard of a train leaving soon | "ViaggiaTreno doesn't list it" | The timetable |

"Live" means live **at the stop where you get on**. Transitous marks a whole ride as live even when it only knows the last stops: taken at its word, the bot would say "on time" without knowing it.

A source that doesn't answer is left alone for a minute, so one that hangs can't freeze the chat.

## Cities

- The city is a setting, chosen by writing its name. If only one of the cities with that name is a big one, it's that: `Milano` isn't the village in Texas. Otherwise the bot asks. Adding the region works too: `Paris Texas`.
- It decides where names are looked for first, the clock (`alle 20` in Hong Kong is 20:00 in Hong Kong), and which home counts.
- Each city has its own home. The one in `.env` belongs to its own city; the others are set in the chat.
- A name remembered in one city is not used in another: "Duomo" in Florence is not the one in Milan.
- A place far away can still be asked for: `Napoli Centrale` from Milan works.
- When you choose a city, the bot looks at what leaves near its centre and tells you which vehicles have live delays there.
- If you send a position far from the chosen city, it offers to change city.

## Times

Every time in a trip keeps its own offset from UTC. So an hour is always an hour, also on the nights when the clock changes, and a trip across time zones shows the local time at each end.
