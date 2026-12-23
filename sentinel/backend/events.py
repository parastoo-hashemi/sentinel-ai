"""The one format every robot source is converted to. The supervisor knows nothing else about robots."""
from dataclasses import dataclass, field


@dataclass
class Event:
    t: float                 # seconds, on the clock of the source
    robot: str
    code: str                # for example LostRGBD
    level: str = 'Error'     # Event, Warning, Error, Fatal
    detail: str = ''
    zone: str | None = None  # where the robot is, if the source knows
    data: dict = field(default_factory=dict)  # telemetry sent with the event


RESUMED = 'TaskResumed'      # a robot reports that it is working again
