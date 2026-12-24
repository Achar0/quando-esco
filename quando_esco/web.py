import http.client
import json
import urllib.error
import urllib.request

from quando_esco.model import Unavailable

NAME = "quando-esco/0.1"      # ViaggiaTreno refuses the one Python sends by itself


def _read_bytes(
    url: str,
    service: str,
    headers: dict | None = None,
    timeout: float = 15,
    opener=urllib.request.urlopen,
) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": NAME, **(headers or {})})
    try:
        with opener(req, timeout=timeout) as resp:
            return resp.read()
    except urllib.error.HTTPError as err:
        err.close()
        raise Unavailable(service) from None
    except (OSError, http.client.HTTPException):   # the second one: an answer cut in the middle
        raise Unavailable(service) from None


def get_text(
    url: str,
    service: str,
    headers: dict | None = None,
    timeout: float = 15,
    opener=urllib.request.urlopen,
) -> str:
    raw = _read_bytes(url, service, headers=headers, timeout=timeout, opener=opener)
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
):
    raw = _read_bytes(url, service, headers=headers, timeout=timeout, opener=opener)
    if not raw:
        raise Unavailable(service) from None
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise Unavailable(service) from None
