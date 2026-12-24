"""Small things that more than one part of the conversation needs."""
import math
import re
import unicodedata

from .texts import HOME


def plain(text):
    """Only the words, small and without accents."""
    letters = unicodedata.normalize("NFD", text.lower())
    return " ".join(re.findall(r"\w+", "".join(c for c in letters if not unicodedata.combining(c))))


def is_home(place):
    return place.name == HOME


def distance(a, b):
    """Metres. Flat-earth is fine inside a region, and further away "far" is all that matters."""
    x = math.radians((b.lon - a.lon + 180) % 360 - 180) * math.cos(math.radians((a.lat + b.lat) / 2))
    return 6_371_000 * math.hypot(x, math.radians(b.lat - a.lat))


def in_rows(items, n):
    return [items[i:i + n] for i in range(0, len(items), n)]


def numbers(kind, rows):
    return [[(str(n), f"{kind}:{n}") for n in row] for row in rows]
