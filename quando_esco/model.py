from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

ROME = ZoneInfo("Europe/Rome")


@dataclass(frozen=True)
class Place:
    name: str
    lat: float
    lon: float
    area: str = ""
    stop_id: str = ""


@dataclass(frozen=True)
class Leg:
    mode: str
    line: str
    start: datetime
    end: datetime
    origin: str
    dest: str
    headsign: str = ""
    origin_id: str = ""
    dest_id: str = ""
    train: int | None = None
    delay: int | None = None
    cancelled: bool = False
    at: tuple[float, float] | None = None   # where it starts, to look for another way from there


@dataclass(frozen=True)
class Trip:
    legs: tuple[Leg, ...]

    @property
    def leave(self) -> datetime:
        return self.legs[0].start

    @property
    def arrive(self) -> datetime:
        return self.legs[-1].end

    @property
    def rides(self) -> tuple[Leg, ...]:
        return tuple(leg for leg in self.legs if leg.mode != "WALK")


@dataclass(frozen=True)
class Departure:
    line: str
    mode: str
    headsign: str
    when: datetime
    stop_id: str = ""
    train: int | None = None
    delay: int | None = None
    cancelled: bool = False


@dataclass(frozen=True)
class Reply:
    """One answer of the bot. After a tap it can change the tapped message instead of adding a new one."""
    text: str = ""                  # HTML. Empty: only the buttons change (with `edit`) or nothing but the toast
    buttons: tuple | list = ()      # rows of (label, data)
    edit: bool = False              # change the tapped message
    menu: bool = False              # also show the fixed buttons and the commands, in the current language
    toast: str = ""                 # a short note over the chat, after a tap. Plain text


class Unavailable(Exception):
    """Raised when an external service cannot answer; str(e) is the service name."""
