"""The chat. It asks Telegram for new messages (long polling), so no port has to be opened.

The first start prints a link that works once, for 15 minutes: whoever opens it becomes the owner.
From then on only that private chat gets answers, everybody else gets silence.
"""
import hmac
import http.client
import json
import secrets
import time
import urllib.error
import urllib.request

API = "https://api.telegram.org"
HOLD_S = 50            # how long Telegram keeps a question open when there is nothing new
LINK_S = 15 * 60
TEXT_LIMIT = 4000      # Telegram refuses more than 4096 characters


class Refused(Exception):
    """Telegram doesn't accept the token."""


class Problem(Exception):
    """Telegram can't be reached or didn't like the request. `wait`: seconds it asked us to leave it alone."""

    def __init__(self, what, wait=0, temporary=True):
        super().__init__(what)
        self.wait, self.temporary = wait, temporary


def call(token, method, params=None, timeout=15):
    """One request to the Bot API. The address holds the token, so the original error is never passed on."""
    req = urllib.request.Request(f"{API}/bot{token}/{method}", data=json.dumps(params or {}).encode(),
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read())["result"]
    except urllib.error.HTTPError as e:
        code, wait = e.code, _retry_after(e)
        e.close()
    except (OSError, ValueError, KeyError, http.client.HTTPException) as e:
        raise Problem(type(e).__name__) from None
    if code in (401, 404):
        raise Refused()
    raise Problem(f"Telegram answered {code}", wait, temporary=code == 429 or code >= 500)


def _retry_after(e):
    try:
        return int(json.loads(e.read())["parameters"]["retry_after"])
    except (OSError, ValueError, KeyError, TypeError):
        return 0


class Chat:
    """app: has text(str), position(lat, lon) and tap(str), each returning a list of (text, buttons).
    buttons: rows of (label, data). commands: [(name, description)] for Telegram's menu."""

    def __init__(self, token, store, app, commands, call=call, log=print, now=time.time, sleep=time.sleep):
        self.token, self.store, self.app, self.commands = token, store, app, commands
        self._call, self.log, self.now, self.sleep = call, log, now, sleep
        self.offset = 0
        self.code, self.until = "", 0

    # ---------- the owner ----------
    @property
    def owner(self):
        return self.store.get("chat")

    def new_link(self):
        """For the log. Only when nobody is paired yet."""
        self.code, self.until = secrets.token_urlsafe(16), self.now() + LINK_S
        name = self._call(self.token, "getMe")["username"]
        return f"https://t.me/{name}?start={self.code}"

    def pair(self, chat, text):
        if not self.code or self.now() > self.until or not hmac.compare_digest(text.encode(), f"/start {self.code}".encode()):
            return
        self.code = ""
        self.store.set("chat", chat)
        self.log("paired")
        menu = [{"command": c, "description": d} for c, d in self.commands]
        self._send("setMyCommands", {"commands": menu, "scope": {"type": "chat", "chat_id": chat}})   # strangers see none
        self.answer(self.app.text("/start"))

    # ---------- the worker ----------
    def run(self):
        wait = 0
        while True:
            try:
                if not self.owner and self.now() > self.until:
                    self.log("Open this link within 15 minutes to connect your chat:", self.new_link())
                self.poll()
                wait = 0
                continue
            except Refused:
                self.log("Telegram refused the token: check BOT_TOKEN")
                wait = 300
            except Problem as e:
                wait = min(max(e.wait, wait * 2, 5), 300)
                self.log(f"telegram: {e}, trying again in {wait} s")
            except Exception as e:  # noqa: BLE001 - keep the bot alive; only the type, the text might hold the token
                wait = 60
                self.log("telegram failed:", type(e).__name__)
            self.sleep(wait)

    def poll(self):
        params = {"offset": self.offset, "timeout": HOLD_S, "allowed_updates": ["message", "callback_query"]}
        for update in self._call(self.token, "getUpdates", params, timeout=HOLD_S + 15):
            self.offset = update["update_id"] + 1   # before answering: a message that breaks us isn't read twice
            try:
                self.handle(update)
            except Problem as e:
                self.log("telegram: answer not sent:", e)

    def handle(self, update):
        query = update.get("callback_query")
        message = (query.get("message") if query else update.get("message")) or {}
        chat = message.get("chat") or {}
        sender = ((query or message).get("from") or {}).get("id")
        if chat.get("type") != "private" or sender != chat.get("id"):
            return
        if not self.owner:
            return self.pair(chat["id"], message.get("text") or "") if not query else None
        if chat["id"] != self.owner:
            return   # not the owner: not even an error
        if query:
            self._send("answerCallbackQuery", {"callback_query_id": query["id"]})   # stops the button's spinner
            return self.answer(self._ask(self.app.tap, query.get("data") or ""))
        spot = message.get("location")
        if spot:
            return self.answer(self._ask(self.app.position, spot["latitude"], spot["longitude"]))
        self._send("sendChatAction", {"chat_id": self.owner, "action": "typing"}, tries=1)
        self.answer(self._ask(self.app.text, (message.get("text") or "").strip()))

    def _ask(self, fn, *args):
        try:
            return fn(*args)
        except Exception as e:  # noqa: BLE001 - a bug must not leave the owner without an answer
            self.log("answer failed:", type(e).__name__, "in", _where(e))
            return [("Qualcosa è andato storto. Riprova tra un minuto.", [])]

    # ---------- sending ----------
    def answer(self, replies):
        for text, buttons in replies:
            self.say(text, buttons)

    def say(self, text, buttons=()):
        keyboard = [[{"text": label, "callback_data": data} for label, data in row] for row in buttons]
        return self._send("sendMessage", {"chat_id": self.owner, "text": text[:TEXT_LIMIT], "parse_mode": "HTML",
                                          "link_preview_options": {"is_disabled": True},
                                          "reply_markup": {"inline_keyboard": keyboard}})

    def _send(self, method, body, tries=4):
        """Tries again when the network is gone for a moment. True if Telegram took it."""
        for left in reversed(range(tries)):
            try:
                self._call(self.token, method, body)
                return True
            except Problem as e:
                if not e.temporary:
                    self.log("telegram:", method, e)
                    return False
                if not left:
                    if method != "sendMessage":   # a missing spinner isn't worth losing the answer
                        return False
                    raise
                self.sleep(min(max(e.wait, 5), 60))


def _where(e):
    """File and line of a bug: enough to find it, without the message, which might hold something private."""
    tb = e.__traceback__
    while tb and tb.tb_next:
        tb = tb.tb_next
    return f"{tb.tb_frame.f_code.co_filename.rsplit('/', 1)[-1]}:{tb.tb_lineno}" if tb else "?"
