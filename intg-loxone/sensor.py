"""Read-only numeric, binary and text controls."""

import re
from typing import Any

from ucapi import sensor
from ucapi_framework import SensorEntity

from const import Control, DeviceConfig
from device import Device
from entity import ControlEntity


def unit_from_format(value: str) -> str:
    """Remove printf placeholders without formatting the native measurement."""
    return re.sub(r"%[-+0-9.]*[a-zA-Z]", "", value.replace("%%", "\0")).replace("\0", "%").strip()


class LoxoneSensor(ControlEntity, SensorEntity):
    def __init__(self, config: DeviceConfig, control: Control, device: Device) -> None:
        unit = unit_from_format(control.details.get("format", ""))
        binary = control.type in {"InfoOnlyDigital", "PresenceDetector"}
        classes = {
            "°C": sensor.DeviceClasses.TEMPERATURE,
            "°F": sensor.DeviceClasses.TEMPERATURE,
            "kWh": sensor.DeviceClasses.ENERGY,
            "W": sensor.DeviceClasses.POWER,
        }
        super().__init__(
            config,
            control,
            device,
            "sensor",
            features=[],
            attributes={"state": "UNKNOWN"},
            device_class=sensor.DeviceClasses.BINARY if binary else classes.get(unit, sensor.DeviceClasses.CUSTOM),
            options={"native_unit": unit} if unit in {"°C", "°F"} else {"custom_unit": unit},
        )
        self.unit_label = "motion" if control.type == "PresenceDetector" else "" if binary else unit

    def read_attributes(self) -> dict[str, Any]:
        keys = {
            "InfoOnlyAnalog": "value",
            "InfoOnlyDigital": "active",
            "PresenceDetector": "active",
            "InfoOnlyText": "text",
            "TextInput": "text",
            "TextState": "textAndIcon",
        }
        value = self.state_value(keys[self.control.type])
        if value is None:
            value = self.device.values.get(self.control.uuid)
        if value is None:
            return {"state": "UNKNOWN"}
        if self.control.type in {"InfoOnlyDigital", "PresenceDetector"}:
            value = bool(float(value))
        return {"state": "ON", "value": value, "unit": self.unit_label}
