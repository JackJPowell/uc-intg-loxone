"""Loxone switches and timed switches."""

from typing import Any

from ucapi import switch
from ucapi_framework import SwitchEntity

from const import Control, DeviceConfig
from device import Device
from entity import ControlEntity


class LoxoneSwitch(ControlEntity, SwitchEntity):
    def __init__(self, config: DeviceConfig, control: Control, device: Device) -> None:
        super().__init__(
            config,
            control,
            device,
            "switch",
            features=[switch.Features.ON_OFF, switch.Features.TOGGLE],
            attributes={"state": "UNKNOWN"},
            cmd_handler=self.handle_command,
        )

    def read_attributes(self) -> dict[str, Any]:
        key = "deactivationDelay" if self.control.type == "TimedSwitch" else "active"
        value = self.state_value(key)
        return {"state": "UNKNOWN" if value is None else "ON" if float(value) > 0 else "OFF"}

    def build_command(self, cmd_id: str, params: dict[str, Any]) -> str | None:
        timed = self.control.type == "TimedSwitch"
        if cmd_id == switch.Commands.TOGGLE:
            state = self.read_attributes()["state"]
            if state == "UNKNOWN":
                raise ValueError("Switch state unknown")
            cmd_id = switch.Commands.OFF if state == "ON" else switch.Commands.ON
        return {"on": "pulse" if timed else "On", "off": "off" if timed else "Off"}.get(cmd_id)
