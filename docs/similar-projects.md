# Similar projects

Found on GitHub on 24 December 2026. Nothing found does all three things together: read a calendar, say when to leave, and follow the delays in chat.

Projects without a licence can be read for ideas, but their code can't be copied. Code under GPL or LGPL would bind this repo to the same terms, so nothing is copied from there either.

## Closest to this idea

| Project | What it does | Worth learning |
|---|---|---|
| [jbmateo/commute-notifier](https://github.com/jbmateo/commute-notifier) (Kotlin, no licence) | Android app that says when to leave to arrive on time, with Google's routes | Two checks per trip: an early one, then a final one just before leaving |
| [RossiGiova/TrenordTracker](https://github.com/RossiGiova/TrenordTracker) (Python, no licence) | Website with live Trenord trains and delay charts | ViaggiaTreno keeps no history, so delays must be saved day by day |
| [AriannaBoisseau/fermata](https://github.com/AriannaBoisseau/fermata) (Python, no licence) | Telegram bot with ATM waiting times and favourite stops | Few commands, buttons for the rest |
| [francescobarbera/indennizzo-pendolari](https://github.com/francescobarbera/indennizzo-pendolari) (JavaScript, no licence) | Tells commuters when Trenord owes them a refund for a bad month | A possible extra: a message when your line qualifies |

## Data and building blocks

| Project | What it does | Worth learning |
|---|---|---|
| [public-transport/transitous](https://github.com/public-transport/transitous) | Free route planning run by volunteers | The route source for this bot |
| [dltmtt/viaggiatreno-api](https://github.com/dltmtt/viaggiatreno-api) (no licence) | Unofficial ViaggiaTreno documentation | Station boards aren't always reliable: check the single train too |
| [cavallium/tpl-lombardia-mcp](https://github.com/cavallium/tpl-lombardia-mcp) (MIT) | Lombardy transport data for AI assistants | A map of which operators publish live data. It also uses the region's own planner, *Muoversi in Lombardia* |
| [keyita/giromilano](https://github.com/keyita/giromilano) (Apache-2.0) | ATM stops in Home Assistant | ATM's site can be read without an account, but it has an anti-bot filter that may block it |

## What this changed in the design

1. **Two checks, then silence.** The bot writes only when something changes for you.
2. **Save delays from day one.** Nobody publishes past delays, so the history starts when the bot does.
3. **Say what is live and what isn't.** For ATM there is only the timetable, and the bot must not pretend otherwise.
