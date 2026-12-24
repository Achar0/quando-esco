import io
import unittest
import urllib.error
from unittest import mock

from quando_esco import telegram
from quando_esco.model import Reply
from quando_esco.telegram import Chat, Problem, Refused

TOKEN = "123456:SECRET"


class FakeStore(dict):
    def set(self, key, value):
        self[key] = value


class FakeApp:
    def __init__(self):
        self.got = []

    def text(self, text):
        self.got.append(text)
        if text == "boom":
            raise ValueError("private words")
        return [Reply(f"re: {text}", [[("Uno", "a:1")]], menu=text == "/start")]

    def position(self, lat, lon):
        self.got.append((lat, lon))
        return [Reply("ok")]

    def file(self, data):
        self.got.append(("file", data))
        return [Reply("calendar")]

    def tap(self, data):
        self.got.append(("tap", data))
        return {"edit": [Reply("new", [[("Due", "b:2")]], edit=True, toast="Fatto")], "quiet": [Reply(edit=True, toast="Zitto")],
                "old": [Reply(toast="Vecchia")]}.get(data, [Reply("ok")])

    def greet(self):
        return [Reply("Which language?")]

    def menu(self):
        return [[("Casa", False), ("Qui", True)]]

    def hint(self):
        return "Navigli alle 20"

    def commands(self):
        return [("aiuto", "Aiuto")]

    def sorry(self):
        return "Qualcosa è andato storto"


def tap(data, sender=7):
    return {"update_id": 2, "callback_query": {"id": "q", "from": {"id": sender}, "data": data,
                                               "message": {"message_id": 55, "chat": {"id": sender, "type": "private"}}}}


def message(text="", sender=7, chat=None, kind="private", **more):
    return {"update_id": 1, "message": {"chat": {"id": chat or sender, "type": kind}, "from": {"id": sender}, "text": text, **more}}


class ChatBase(unittest.TestCase):
    def setUp(self):
        self.sent, self.log, self.time, self.fail = [], [], 1000.0, []
        self.store, self.app = FakeStore(), FakeApp()
        self.chat = Chat(TOKEN, self.store, self.app, call=self.call,
                         log=lambda *a: self.log.append(" ".join(map(str, a))), now=lambda: self.time, sleep=lambda s: None, fetch=self.fetch)
        self.fetched = []

    def call(self, token, method, params=None, timeout=15):
        if self.fail:
            raise self.fail.pop(0)
        self.sent.append((method, params))
        return {"username": "prova_bot"} if method == "getMe" else {"file_path": "documents/file_1.ics"} if method == "getFile" else True

    def fetch(self, token, path):
        self.fetched.append(path)
        return b"BEGIN:VCALENDAR"

    def texts(self):
        return [p["text"] for m, p in self.sent if m == "sendMessage"]


class ChatTest(ChatBase):
    def test_only_the_link_pairs_and_only_once(self):
        link = self.chat.new_link()
        code = link.split("start=")[1]
        self.chat.handle(message("/start wrong"))
        self.chat.handle(message(f"/start {code}", chat=99))           # sender isn't the chat
        self.chat.handle(message(f"/start {code}", kind="group"))
        self.assertIsNone(self.chat.owner)
        self.assertEqual(self.texts(), [])
        self.chat.handle(message(f"/start {code}"))
        self.assertEqual(self.chat.owner, 7)
        self.chat.handle(message(f"/start {code}", sender=8))
        self.assertEqual(self.chat.owner, 7)

    def test_link_expires(self):
        code = self.chat.new_link().split("start=")[1]
        self.time += telegram.LINK_S + 1
        self.chat.handle(message(f"/start {code}"))
        self.assertIsNone(self.chat.owner)

    def test_no_code_no_pairing(self):
        self.chat.handle(message("/start "))
        self.chat.handle(message("/start"))
        self.assertIsNone(self.chat.owner)

    def test_strangers_get_silence(self):
        self.store["chat"] = 7
        self.chat.handle(message("Navigli", sender=8))
        self.chat.handle(tap("a:1", sender=8))
        self.assertEqual((self.sent, self.app.got), ([], []))

    def test_owner_gets_answers(self):
        self.store["chat"] = 7
        self.chat.handle(message(" Navigli "))
        self.chat.handle(message(location={"latitude": 45.1, "longitude": 9.2}))
        self.chat.handle(tap("a:1"))
        self.assertEqual(self.app.got, ["Navigli", (45.1, 9.2), ("tap", "a:1")])
        first = next(p for m, p in self.sent if m == "sendMessage")
        self.assertEqual(first["reply_markup"]["inline_keyboard"], [[{"text": "Uno", "callback_data": "a:1"}]])

    def body(self, method):
        return next(p for m, p in self.sent if m == method)

    def test_a_tap_changes_the_message(self):
        self.store["chat"] = 7
        self.chat.handle(tap("edit"))
        self.assertEqual([m for m, _ in self.sent], ["answerCallbackQuery", "editMessageText"])
        self.assertEqual(self.body("answerCallbackQuery")["text"], "Fatto")
        self.assertEqual((self.body("editMessageText")["message_id"], self.body("editMessageText")["text"]), (55, "new"))

    def test_a_tap_can_only_remove_the_buttons_or_only_say_something(self):
        self.store["chat"] = 7
        self.chat.handle(tap("quiet"))
        self.assertEqual(self.body("editMessageReplyMarkup")["reply_markup"], {"inline_keyboard": []})
        self.sent.clear()
        self.chat.handle(tap("old"))
        self.assertEqual([m for m, _ in self.sent], ["answerCallbackQuery"])

    def test_a_deleted_message_is_written_again_and_an_equal_one_is_not(self):
        self.store["chat"] = 7
        reply = Reply("new", edit=True)
        self.fail = [Problem("400", temporary=False)]
        self.chat.change(reply, 55)
        self.assertEqual(self.texts(), ["new"])
        self.fail = [Problem("400", temporary=False, same=True)]
        self.chat.change(reply, 55)
        self.assertEqual(self.texts(), ["new"])

    def test_the_fixed_buttons_and_the_commands_go_together(self):
        self.store["chat"] = 7
        self.chat.handle(message("/start"))
        fixed = self.body("sendMessage")["reply_markup"]
        self.assertEqual(fixed["keyboard"], [[{"text": "Casa"}, {"text": "Qui", "request_location": True}]])
        self.assertEqual(self.body("setMyCommands")["commands"], [{"command": "aiuto", "description": "Aiuto"}])
        self.assertEqual(self.body("setMyCommands")["scope"], {"type": "chat", "chat_id": 7})

    def test_an_owner_from_before_is_asked_the_language_once(self):
        self.store["chat"] = 7
        stop = KeyboardInterrupt()
        for _ in range(2):
            with mock.patch.object(self.chat, "poll", side_effect=stop), self.assertRaises(KeyboardInterrupt):
                self.chat.run()
        self.assertEqual(self.texts(), ["Which language?"])

    def test_a_bug_still_answers_and_logs_no_words(self):
        self.store["chat"] = 7
        self.chat.handle(message("boom"))
        self.assertIn("andato storto", self.texts()[0])
        self.assertNotIn("private words", " ".join(self.log))

    def test_tries_again_only_when_it_can_help(self):
        self.store["chat"] = 7
        self.fail = [Problem("x"), Problem("x")]
        self.assertTrue(self.chat.say(Reply("ciao")))
        self.fail = [Problem("400", temporary=False)]
        self.assertFalse(self.chat.say(Reply("ciao")))
        self.fail = [Problem("x")] * 4
        with self.assertRaises(Problem):
            self.chat.say(Reply("ciao"))

    def test_a_message_that_breaks_us_is_not_read_twice(self):
        self.store["chat"] = 7
        with mock.patch.object(self.chat, "_call", return_value=[{**message("a"), "update_id": 5}]), \
             mock.patch.object(self.chat, "handle", side_effect=Problem("x")):
            self.chat.poll()
        self.assertEqual(self.chat.offset, 6)


class CallTest(unittest.TestCase):
    def error(self, code, body=b"{}"):
        return urllib.error.HTTPError(f"https://api/bot{TOKEN}/x", code, "no", {}, io.BytesIO(body))

    def test_errors_never_carry_the_token(self):
        for problem in (self.error(500), OSError(f"bad {TOKEN}"), ValueError(TOKEN)):
            with mock.patch("urllib.request.urlopen", side_effect=problem), self.assertRaises(Problem) as got:
                telegram.call(TOKEN, "getMe")
            self.assertNotIn("SECRET", str(got.exception))
            self.assertTrue(got.exception.__cause__ is None)

    def test_codes(self):
        with mock.patch("urllib.request.urlopen", side_effect=self.error(401)), self.assertRaises(Refused):
            telegram.call(TOKEN, "getMe")
        with mock.patch("urllib.request.urlopen", side_effect=self.error(429, b'{"parameters":{"retry_after":9}}')), \
             self.assertRaises(Problem) as got:
            telegram.call(TOKEN, "getMe")
        self.assertEqual((got.exception.wait, got.exception.temporary), (9, True))
        with mock.patch("urllib.request.urlopen", side_effect=self.error(400)), self.assertRaises(Problem) as got:
            telegram.call(TOKEN, "getMe")
        self.assertFalse(got.exception.temporary)
        self.assertFalse(got.exception.same)
        same = b'{"description": "Bad Request: message is not modified: private words"}'
        with mock.patch("urllib.request.urlopen", side_effect=self.error(400, same)), self.assertRaises(Problem) as got:
            telegram.call(TOKEN, "editMessageText")
        self.assertTrue(got.exception.same)
        self.assertNotIn("private", str(got.exception))


class FileTest(ChatBase):
    def send(self, sender=7, **document):
        self.store["chat"] = 7
        self.chat.handle(message(sender=sender, document={"file_id": "F", **document}))

    def test_a_file_reaches_the_app(self):
        self.send(file_size=300_000, file_name="x.ics")
        self.assertEqual(self.fetched, ["documents/file_1.ics"])
        self.assertEqual(self.app.got, [("file", b"BEGIN:VCALENDAR")])
        self.assertEqual(self.texts(), ["calendar"])

    def test_a_big_one_isnt_downloaded(self):
        self.send(file_size=telegram.FILE_LIMIT + 1)
        self.assertEqual((self.fetched, self.app.got), ([], [("file", None)]))

    def test_strangers_cant_send_files(self):
        self.send(sender=8)
        self.assertEqual((self.fetched, self.app.got, self.sent), ([], [], []))

    def test_the_token_never_gets_out(self):
        for error in (OSError(TOKEN), urllib.error.HTTPError(f"https://x/{TOKEN}", 404, TOKEN, {}, io.BytesIO())):
            with mock.patch("urllib.request.urlopen", side_effect=error), self.assertRaises(Problem) as caught:
                telegram.fetch(TOKEN, "a.ics")
            self.assertNotIn("SECRET", str(caught.exception))
            self.assertIsNone(caught.exception.__cause__)

    def test_a_size_that_lies(self):
        with mock.patch("urllib.request.urlopen", return_value=io.BytesIO(b"x" * 11)):
            self.assertIsNone(telegram.fetch(TOKEN, "a.ics", limit=10))
        with mock.patch("urllib.request.urlopen", return_value=io.BytesIO(b"x" * 10)):
            self.assertEqual(len(telegram.fetch(TOKEN, "a.ics", limit=10)), 10)
