"""Starts the bot: one thread listens to the chat, the other one works once a minute."""
import os
import sys
import threading
import time
from datetime import datetime, timezone

from .app import MILAN, App
from .hellobus import HelloBus
from .model import ROME, City, Place, local
from .panel import Panel
from .rooms import Rooms
from .routes import Routes
from .store import Store
from .strikes import Strikes
from .telegram import Chat
from .texts import HOME
from .trains import Trains
from .watcher import Watcher
from .weather import Weather


def now():
    """Italian time with a fixed offset: "how long since the last check" must be right also when the clocks go back."""
    return local(datetime.now(timezone.utc), ROME)


def log(*parts):
    print(now().strftime("%Y-%m-%d %H:%M:%S"), *parts, flush=True)


def need(name):
    value = os.environ.get(name, "").strip()
    if not value:
        sys.exit(f"{name} is missing: see .env.example")
    return value


def setup_home():
    """(home, its city). Both can be left out of .env and said in the chat."""
    if not os.environ.get("HOME_POINT", "").strip():
        return None, MILAN
    lat, lon = (float(x) for x in need("HOME_POINT").split(","))
    return Place(HOME, lat, lon, "", need("HOME_STOP")), City(os.environ.get("HOME_CITY", "").strip() or MILAN.name, lat, lon)


def main():
    token, contact = need("BOT_TOKEN"), need("CONTACT")
    home, city = setup_home()
    stations = [s.strip() for s in os.environ.get("HOME_STATIONS", "").split(",") if s.strip()]
    data = os.environ.get("DATA_DIR", "data")
    store = Store(os.path.join(data, "quando-esco.db"))
    routes, trains = Routes(contact, now=now), Trains(now=now)
    app = App(store, routes, trains, home, int(os.environ.get("HOME_RADIUS", "250")), stations, now, [HelloBus(now=now)], city,
              strikes=Strikes(now), weather=Weather(now), rooms=Rooms(now))
    chat = Chat(token, store, app, log=log)
    watcher = Watcher(store, routes, trains, app, chat.say, now, log, Panel(app, os.path.join(data, "share")))

    def every_minute():
        while True:
            watcher.tick()
            time.sleep(60)

    threading.Thread(target=every_minute, daemon=True).start()
    log("started")
    chat.run()


if __name__ == "__main__":
    main()
