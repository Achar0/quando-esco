"""Starts the bot: one thread listens to the chat, the other one works once a minute."""
import os
import sys
import threading
import time
from datetime import datetime
from zoneinfo import ZoneInfo

from .app import App
from .model import Place
from .routes import Routes
from .store import Store
from .telegram import Chat
from .texts import HOME
from .trains import Trains
from .watcher import Watcher


def now():
    return datetime.now(ZoneInfo("Europe/Rome"))


def log(*parts):
    print(now().strftime("%Y-%m-%d %H:%M:%S"), *parts, flush=True)


def need(name):
    value = os.environ.get(name, "").strip()
    if not value:
        sys.exit(f"{name} is missing: see .env.example")
    return value


def main():
    token, contact = need("BOT_TOKEN"), need("CONTACT")
    lat, lon = (float(x) for x in need("HOME_POINT").split(","))
    home = Place(HOME, lat, lon, "", need("HOME_STOP"))
    stations = [s.strip() for s in os.environ.get("HOME_STATIONS", "").split(",") if s.strip()]
    store = Store(os.path.join(os.environ.get("DATA_DIR", "data"), "quando-esco.db"))
    routes, trains = Routes(contact, now=now), Trains(now=now)
    app = App(store, routes, trains, home, int(os.environ.get("HOME_RADIUS", "250")), stations, now)
    chat = Chat(token, store, app, log=log)
    watcher = Watcher(store, routes, trains, app, chat.say, now, log)

    def every_minute():
        while True:
            watcher.tick()
            time.sleep(60)

    threading.Thread(target=every_minute, daemon=True).start()
    log("started")
    chat.run()


if __name__ == "__main__":
    main()
