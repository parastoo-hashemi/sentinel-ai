"""What the adapter needs from any robot brand. One class per fleet manager implements `Vendor`; nothing else is brand-specific.

Rules for an implementation:
  - Leave out what the API does not say: None, or simply no entry. Never fill in a likely value.
  - Read credentials from environment variables. Never put them in an exception text: `Lost` and `Refused` texts are logged and shown.
  - `start` sends a command once. It must not retry by itself.
  - Give every request a time limit of a few seconds. While one hangs, Sentinel hears nothing."""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field


class Lost(Exception): """The fleet manager cannot be reached, or did not answer."""
class Refused(Exception): """The fleet manager said no. The command was certainly not carried out."""


@dataclass(frozen=True)
class Fault:
    id: str                          # stays the same while the fault lasts
    code: str                        # the vendor's own code; codes.py translates it
    level: str | None = None         # Event, Warning, Error or Fatal, if the vendor says
    detail: str = ''


@dataclass(frozen=True)
class Mission:
    id: str
    minutes_left: float              # work still to do
    due: float                       # Unix time


@dataclass
class Robot:
    id: str
    zone: str | None = None
    online: bool = True
    estop: bool | None = None        # None: the API does not say. The adapter then sends this robot no commands
    working: bool | None = None      # True only if it is carrying out its task now
    signals: dict = field(default_factory=dict)      # Sentinel's names and units, see SIGNALS in codes.py
    faults: list = field(default_factory=list)       # all that are active now
    missions: list | None = None     # None: the API does not say. []: it has none


class Vendor(ABC):
    name = ''
    codes: dict = {}                 # the mapping for this brand, from codes.py
    can = frozenset()                # Sentinel actions this API supports. All others are rejected

    @abstractmethod
    def robots(self) -> list[Robot]: """The state of every robot now. Raises Lost."""

    @abstractmethod
    def robot(self, id) -> Robot | None: """The state of one robot, read again from the fleet manager. Raises Lost."""

    @abstractmethod
    def start(self, command) -> str:
        """Sends one command, once. Returns a reference to ask about it later. Raises Refused, or Lost if nobody knows whether it arrived.
        command: action, robot, and for 'reassign' also moves: [{job, to, work (s)}]"""

    @abstractmethod
    def outcome(self, ref) -> tuple[str, str] | None: """None while it runs, then ('done' or 'failed', detail). Raises Lost."""
