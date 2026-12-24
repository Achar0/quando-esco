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
import urllib.parse
import urllib.request

from .model import Reply
from .texts import cut

API = "https://api.telegram.org"
HOLD_S = 50            # how long Telegram keeps a question open when there is nothing new
LINK_S = 15 * 60
TEXT_LIMIT = 4000      # Telegram refuses more than 4096 characters
FILE_LIMIT = 5_000_000 # bytes: a calendar of many years is a tenth of this


class Refused(Exception):
    """Telegram doesn't accept the token."""


class Problem(Exception):
    """Telegram can't be reached or didn't like the request. `wait`: seconds it asked us to leave it alone.
    `same`: a message was changed into what it already was, which is no problem at all."""

    def __init__(self, what, wait=0, temporary=True, same=False):
        super().__init__(what)
        self.wait, self.temporary, self.same = wait, temporary, same


def call(token, method, params=None, timeout=15):
    """One request to the Bot API. The address holds the token, so the original error is never passed on."""
    req = urllib.request.Request(f"{API}/bot{token}/{method}", data=json.dumps(params or {}).encode(),
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read())["result"]
    except urllib.error.HTTPError as e:
        code, (wait, same) = e.code, _details(e)
        e.close()
    except (OSError, ValueError, KeyError, http.client.HTTPException) as e:
        raise Problem(type(e).__name__) from None
    if code in (401, 404):
        raise Refused()
    raise Problem(f"Telegram answered {code}", wait, temporary=code == 429 or code >= 500, same=same)


def fetch(token, path, limit=FILE_LIMIT, timeout=30):
    """A file sent by the owner, None if it's too big. Here too the address holds the token."""
    try:
        with urllib.request.urlopen(f"{API}/file/bot{token}/{urllib.parse.quote(path)}", timeout=timeout) as r:
            data = r.read(limit + 1)
    except urllib.error.HTTPError as e:
        e.close()
        raise Problem(f"Telegram answered {e.code}") from None
    except (OSError, ValueError, http.client.HTTPException) as e:
        raise Problem(type(e).__name__) from None
    return data if len(data) <= limit else None


def _details(e):
    """(seconds to wait, "it's the same message"). The explanation itself isn't kept: it could quote private words."""
    try:
        body = json.loads(e.read())
        return int(body.get("parameters", {}).get("retry_after", 0)), "message is not modified" in body.get("description", "")
    except (OSError, ValueError, AttributeError, TypeError):
        return 0, False


class Chat:
    """app: has text(str), position(lat, lon), file(bytes), tap(str) and greet(), each returning a list of Reply; and, in the owner's
    language, menu() and hint() for the fixed buttons, commands() for Telegram's menu and sorry() for when something breaks."""

    def __init__(self, token, store, app, call=call, log=print, now=time.time, sleep=time.sleep, fetch=fetch):
        self.token, self.store, self.app = token, store, app
        self._call, self._fetch, self.log, self.now, self.sleep = call, fetch, log, now, sleep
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
        self.store.set("greeted", True)
        self.answer(self.app.text("/start"))

    # ---------- the worker ----------
    def run(self):
        wait = 0
        shown = False
        while True:
            try:
                if self.owner and not shown:
                    shown = True
                    self.show_commands()      # an update may have brought new ones
                if not self.owner and self.now() > self.until:
                    self.log("Open this link within 15 minutes to connect your chat:", self.new_link())
                if self.owner and not self.store.get("greeted"):
                    self.answer(self.app.greet())
                    self.store.set("greeted", True)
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
            replies = self._ask(self.app.tap, query.get("data") or "")
            toast = next((r.toast for r in replies if r.toast), "")
            self._send("answerCallbackQuery", {"callback_query_id": query["id"], "text": toast[:200]}, tries=1)   # stops the spinner
            return self.answer(replies, message.get("message_id"))
        spot = message.get("location")
        if spot:
            return self.answer(self._ask(self.app.position, spot["latitude"], spot["longitude"]))
        self._send("sendChatAction", {"chat_id": self.owner, "action": "typing"}, tries=1)
        if message.get("document"):
            return self.answer(self._ask(self.file, message["document"]))
        self.answer(self._ask(self.app.text, (message.get("text") or "").strip()))

    def file(self, document):
        """Its name isn't read and nothing is written on disk. What's inside is checked by the app."""
        if (document.get("file_size") or 0) > FILE_LIMIT:
            return self.app.file(None)
        path = self._call(self.token, "getFile", {"file_id": document["file_id"]})["file_path"]
        return self.app.file(self._fetch(self.token, path))

    def _ask(self, fn, *args):
        try:
            return fn(*args)
        except Exception as e:  # noqa: BLE001 - a bug must not leave the owner without an answer
            self.log("answer failed:", type(e).__name__, "in", _where(e))
            return [Reply(self.app.sorry())]

    # ---------- sending ----------
    def answer(self, replies, tapped=None):
        """tapped: the message whose button was pressed. Replies with `edit` change it."""
        for r in replies:
            if r.edit and tapped:
                self.change(r, tapped)
            elif r.text:
                self.say(r)

    def say(self, r):
        body = {"chat_id": self.owner, "text": cut(r.text, TEXT_LIMIT), "parse_mode": "HTML", "link_preview_options": {"is_disabled": True}}
        if r.menu:
            body["reply_markup"] = self.fixed_buttons()
            self.show_commands()
        elif r.buttons:
            body["reply_markup"] = keyboard(r.buttons)
        return self._send("sendMessage", body)

    def change(self, r, message):
        body = {"chat_id": self.owner, "message_id": message, "reply_markup": keyboard(r.buttons)}
        if not r.text:
            return self._send("editMessageReplyMarkup", body)
        body |= {"text": cut(r.text, TEXT_LIMIT), "parse_mode": "HTML", "link_preview_options": {"is_disabled": True}}
        return self._send("editMessageText", body) or self.say(r)      # the message was deleted: write it again

    def fixed_buttons(self):
        """The ones under the text field. One of them sends the position with a single tap."""
        rows = [[{"text": label, "request_location": True} if where else {"text": label} for label, where in row]
                for row in self.app.menu()]
        return {"keyboard": rows, "resize_keyboard": True, "is_persistent": True, "input_field_placeholder": self.app.hint()[:64]}

    def show_commands(self):
        menu = [{"command": c, "description": d} for c, d in self.app.commands()]
        self._send("setMyCommands", {"commands": menu, "scope": {"type": "chat", "chat_id": self.owner}})   # strangers see none

    def _send(self, method, body, tries=4):
        """Tries again when the network is gone for a moment. True if Telegram took it."""
        for left in reversed(range(tries)):
            try:
                self._call(self.token, method, body)
                return True
            except Problem as e:
                if e.same:
                    return True
                if not e.temporary:
                    self.log("telegram:", method, e)
                    return False
                if not left:
                    if method not in ("sendMessage", "editMessageText"):   # a missing spinner isn't worth losing the answer
                        return False
                    raise
                self.sleep(min(max(e.wait, 5), 60))


def keyboard(rows):
    return {"inline_keyboard": [[{"text": label, "callback_data": data} for label, data in row] for row in rows]}


def _where(e):
    """File and line of a bug: enough to find it, without the message, which might hold something private."""
    tb = e.__traceback__
    while tb and tb.tb_next:
        tb = tb.tb_next
    return f"{tb.tb_frame.f_code.co_filename.rsplit('/', 1)[-1]}:{tb.tb_lineno}" if tb else "?"
