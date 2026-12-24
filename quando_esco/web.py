import http.client
import json
import time
import urllib.error
import urllib.request

from quando_esco.model import Unavailable

NAME = "quando-esco/0.2"      # ViaggiaTreno refuses names containing a web address or Python's default
_MAX_BYTES = 20 * 1024 * 1024


def _retry_wait(headers) -> int | float:
    if headers:
        for key, value in headers.items():
            if key.lower() == "retry-after" and value is not None:
                text = str(value).strip()
                for parse in (int, float):
                    try:
                        parsed = parse(text)
                        return min(parsed if parsed > 0 else 2, 5)
                    except ValueError:
                        continue
    return 2


def _read_bytes(
    url: str,
    service: str,
    headers: dict | None = None,
    timeout: float = 15,
    opener=urllib.request.urlopen,
    sleep=time.sleep,
) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": NAME, **(headers or {})})
    for attempt in range(2):
        try:
            with opener(req, timeout=timeout) as resp:
                raw = resp.read(_MAX_BYTES + 1)
            if len(raw) > _MAX_BYTES:
                raise Unavailable(service)
            return raw
        except urllib.error.HTTPError as err:
            code, hdrs = err.code, err.headers
            err.close()
            if code == 429 and attempt == 0:
                sleep(_retry_wait(hdrs))
                continue
            raise Unavailable(service) from None
        except (OSError, http.client.HTTPException):   # the second one: an answer cut in the middle
            raise Unavailable(service) from None
    raise Unavailable(service)


def get_text(
    url: str,
    service: str,
    headers: dict | None = None,
    timeout: float = 15,
    opener=urllib.request.urlopen,
    sleep=time.sleep,
) -> str:
    raw = _read_bytes(url, service, headers=headers, timeout=timeout, opener=opener, sleep=sleep)
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        raise Unavailable(service) from None


def get_json(
    url: str,
    service: str,
    headers: dict | None = None,
    timeout: float = 15,
    opener=urllib.request.urlopen,
    sleep=time.sleep,
):
    raw = _read_bytes(url, service, headers=headers, timeout=timeout, opener=opener, sleep=sleep)
    if not raw:
        raise Unavailable(service) from None
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise Unavailable(service) from None
