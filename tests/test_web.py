import http.client
import io
import unittest
import urllib.error

from quando_esco.model import Unavailable
from quando_esco.web import NAME, get_json, get_text

_TWENTY_MB = 20 * 1024 * 1024


class _FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class TestWebModule(unittest.TestCase):
    def test_user_agent_is_short_0_2(self) -> None:
        self.assertEqual(NAME, "quando-esco/0.2")
        asked: list[str] = []
        res = get_json(
            "https://example.invalid/ping",
            "Transitous",
            opener=lambda req, timeout: asked.append(req.get_header("User-agent")) or _FakeResponse(b'{"ok":true}'),
        )
        self.assertEqual(res, {"ok": True})
        self.assertEqual(asked, ["quando-esco/0.2"])

    def test_429_retried_once_with_retry_after_bounds(self) -> None:
        # Default 2 s when Retry-After header is absent, succeeds on retry.
        slept: list[int | float] = []
        calls = 0

        def opener_ok_on_retry(req, timeout):
            nonlocal calls
            calls += 1
            if calls == 1:
                raise urllib.error.HTTPError(req.full_url, 429, "Too Many Requests", {}, None)
            return _FakeResponse(b'{"ok": 1}')

        self.assertEqual(
            get_json("https://example.invalid/a", "Transitous", opener=opener_ok_on_retry, sleep=slept.append),
            {"ok": 1},
        )
        self.assertEqual(calls, 2)
        self.assertEqual(slept, [2])

        # Retry-After <= 5 is respected; > 5 is capped at 5.
        for header_val, expected_wait in (("3", 3), ("12", 5), ("0", 2), ("not-a-number", 2)):
            with self.subTest(retry_after=header_val):
                waits: list[int | float] = []
                n = 0

                def opener(req, timeout, h=header_val):
                    nonlocal n
                    n += 1
                    if n == 1:
                        raise urllib.error.HTTPError(req.full_url, 429, "Too Many", {"Retry-After": h}, None)
                    return _FakeResponse(b"hello")

                self.assertEqual(get_text("https://example.invalid/t", "Svc", opener=opener, sleep=waits.append), "hello")
                self.assertEqual(waits, [expected_wait])

        # Second 429 fails with Unavailable without sleeping a second time.
        fail_waits: list[int | float] = []
        attempts = 0

        def always_429(req, timeout):
            nonlocal attempts
            attempts += 1
            raise urllib.error.HTTPError(req.full_url, 429, "Too Many", {"Retry-After": "4"}, None)

        with self.assertRaises(Unavailable) as ctx:
            get_json("https://example.invalid/fail", "Transitous", opener=always_429, sleep=fail_waits.append)
        self.assertEqual(str(ctx.exception), "Transitous")
        self.assertEqual(attempts, 2)
        self.assertEqual(fail_waits, [4])

    def test_over_20_mb_raises_unavailable_and_reads_at_most_20mb_plus_1(self) -> None:
        read_sizes: list[int | None] = []

        class HugeStream:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self, amt: int | None = None) -> bytes:
                read_sizes.append(amt)
                return b"x" * (_TWENTY_MB + 1)

        with self.assertRaises(Unavailable):
            get_text("https://example.invalid/huge", "Svc", opener=lambda req, timeout: HugeStream())
        self.assertEqual(read_sizes, [_TWENTY_MB + 1])

        # Exactly 20 MB is still allowed.
        exact = b"a" * _TWENTY_MB
        self.assertEqual(
            len(get_text("https://example.invalid/exact", "Svc", opener=lambda req, timeout: _FakeResponse(exact))),
            _TWENTY_MB,
        )

    def test_decode_and_transport_errors_raise_unavailable(self) -> None:
        class CutStream(_FakeResponse):
            def read(self, *args):
                raise http.client.IncompleteRead(b"partial")

        cases = [
            ("bad_utf8_text", get_text, lambda req, timeout: _FakeResponse(b"\xff\xfe")),
            ("bad_utf8_json", get_json, lambda req, timeout: _FakeResponse(b"\xff\xfe")),
            ("empty_json", get_json, lambda req, timeout: _FakeResponse(b"")),
            ("invalid_json", get_json, lambda req, timeout: _FakeResponse(b"{bad")),
            ("incomplete_read", get_text, lambda req, timeout: CutStream(b"")),
            ("os_error", get_json, lambda req, timeout: (_ for _ in ()).throw(OSError("reset"))),
        ]
        for label, fn, opener in cases:
            with self.subTest(label):
                with self.assertRaises(Unavailable):
                    fn("https://example.invalid/err", "Svc", opener=opener)


if __name__ == "__main__":
    unittest.main()
