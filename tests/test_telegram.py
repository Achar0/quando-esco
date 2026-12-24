import io
import unittest
import urllib.error
from unittest import mock

from quando_esco import telegram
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
        return [(f"re: {text}", [[("Uno", "a:1")]])]

    def position(self, lat, lon):
        self.got.append((lat, lon))
        return [("ok", [])]

    def tap(self, data):
        self.got.append(("tap", data))
        return [("ok", [])]


def message(text="", sender=7, chat=None, kind="private", **more):
    return {"update_id": 1, "message": {"chat": {"id": chat or sender, "type": kind}, "from": {"id": sender}, "text": text, **more}}


class ChatTest(unittest.TestCase):
    def setUp(self):
        self.sent, self.log, self.time, self.fail = [], [], 1000.0, []
        self.store, self.app = FakeStore(), FakeApp()
        self.chat = Chat(TOKEN, self.store, self.app, [("aiuto", "Aiuto")], call=self.call,
                         log=lambda *a: self.log.append(" ".join(map(str, a))), now=lambda: self.time, sleep=lambda s: None)

    def call(self, token, method, params=None, timeout=15):
        if self.fail:
            raise self.fail.pop(0)
        self.sent.append((method, params))
        return {"username": "prova_bot"} if method == "getMe" else True

    def texts(self):
        return [p["text"] for m, p in self.sent if m == "sendMessage"]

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
        self.chat.handle({"update_id": 2, "callback_query": {"id": "q", "from": {"id": 8}, "data": "a:1",
                                                             "message": {"chat": {"id": 8, "type": "private"}}}})
        self.assertEqual((self.sent, self.app.got), ([], []))

    def test_owner_gets_answers(self):
        self.store["chat"] = 7
        self.chat.handle(message(" Navigli "))
        self.chat.handle(message(location={"latitude": 45.1, "longitude": 9.2}))
        self.chat.handle({"update_id": 2, "callback_query": {"id": "q", "from": {"id": 7}, "data": "a:1",
                                                             "message": {"chat": {"id": 7, "type": "private"}}}})
        self.assertEqual(self.app.got, ["Navigli", (45.1, 9.2), ("tap", "a:1")])
        first = next(p for m, p in self.sent if m == "sendMessage")
        self.assertEqual(first["reply_markup"]["inline_keyboard"], [[{"text": "Uno", "callback_data": "a:1"}]])

    def test_a_bug_still_answers_and_logs_no_words(self):
        self.store["chat"] = 7
        self.chat.handle(message("boom"))
        self.assertIn("andato storto", self.texts()[0])
        self.assertNotIn("private words", " ".join(self.log))

    def test_tries_again_only_when_it_can_help(self):
        self.store["chat"] = 7
        self.fail = [Problem("x"), Problem("x")]
        self.assertTrue(self.chat.say("ciao"))
        self.fail = [Problem("400", temporary=False)]
        self.assertFalse(self.chat.say("ciao"))
        self.fail = [Problem("x")] * 4
        with self.assertRaises(Problem):
            self.chat.say("ciao")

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
