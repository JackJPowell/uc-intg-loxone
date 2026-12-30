"""Configuration and structure-file control descriptions for Loxone."""

from dataclasses import dataclass, field
from typing import Any


@dataclass
class DeviceConfig:
    """Persisted Miniserver connection settings. Credentials are never logged."""

    identifier: str
    name: str
    address: str
    username: str
    password: str = field(default="", repr=False)
    port: int = 8080
    verify_ssl: bool = True
    token: dict[str, Any] | None = field(default=None, repr=False)


@dataclass(frozen=True)
class Control:
    """One addressable control from LoxAPP3.json."""

    uuid: str
    name: str
    type: str
    states: dict[str, str]
    details: dict[str, Any]
    room: str | None = None
    secured: bool = False
    parent_uuid: str | None = None


# Only control types with implemented command/state semantics are registered.
CONTROL_TYPES = {
    "light": {"Dimmer", "EIBDimmer", "ColorPickerV2", "LightControllerV2"},
    "switch": {"Switch", "TimedSwitch"},
    "cover": {"Jalousie", "Gate", "Window"},
    "button": {"Pushbutton"},
    "sensor": {"InfoOnlyAnalog", "InfoOnlyDigital", "InfoOnlyText", "TextInput", "TextState", "PresenceDetector"},
    "climate": {"IRoomControllerV2", "AcControl"},
    "media_player": {"AudioZoneV2"},
    "number": {"Slider", "ValueSelector"},
}
