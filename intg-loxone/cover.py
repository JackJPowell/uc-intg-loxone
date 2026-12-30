"""Blinds, gates and windows with native Loxone position conventions."""

from typing import Any

from ucapi import cover
from ucapi_framework import CoverEntity

from const import Control, DeviceConfig
from device import Device
from entity import ControlEntity, bounded


class LoxoneCover(ControlEntity, CoverEntity):
    def __init__(self, config: DeviceConfig, control: Control, device: Device) -> None:
        features = [cover.Features.OPEN, cover.Features.CLOSE, cover.Features.STOP]
        if control.type != "Gate":
            features.append(cover.Features.POSITION)
        if control.type == "Jalousie" and "shadePosition" in control.states:
            features.append(cover.Features.TILT_POSITION)
        classes = {"Jalousie": cover.DeviceClasses.BLIND, "Window": cover.DeviceClasses.WINDOW}
        super().__init__(
            config,
            control,
            device,
            "cover",
            features=features,
            attributes={"state": "UNKNOWN"},
            device_class=classes.get(control.type, cover.DeviceClasses.GATE),
            cmd_handler=self.handle_command,
        )

    def read_attributes(self) -> dict[str, Any]:
        attrs: dict[str, Any] = {"state": "UNKNOWN"}
        blind = self.control.type == "Jalousie"
        position = self.state_value("position")
        if position is not None:
            position = max(0, min(100, round(float(position) * 100)))
            attrs["position"] = 100 - position if blind else position
            attrs["state"] = "CLOSED" if attrs["position"] == 0 else "OPEN"
        if blind:
            if self.state_value("up", 0):
                attrs["state"] = "OPENING"
            elif self.state_value("down", 0):
                attrs["state"] = "CLOSING"
            tilt = self.state_value("shadePosition")
            if tilt is not None:
                attrs["tilt_position"] = 100 - round(float(tilt) * 100)
        else:
            direction = self.state_value("direction" if self.control.type == "Window" else "active")
            if direction in (-1, 1):
                attrs["state"] = "OPENING" if direction == 1 else "CLOSING"
        return attrs

    def build_command(self, cmd_id: str, params: dict[str, Any]) -> str | None:
        kind = self.control.type
        if cmd_id == cover.Commands.POSITION and kind != "Gate":
            position = bounded(params["position"], 0, 100)
            return f"manualPosition/{100 - position:g}" if kind == "Jalousie" else f"moveToPosition/{position:g}"
        if cmd_id == cover.Commands.TILT and "shadePosition" in self.control.states and kind == "Jalousie":
            return f"manualLamelle/{100 - bounded(params['tilt_position'], 0, 100):g}"
        commands = {
            "Jalousie": {"open": "FullUp", "close": "FullDown", "stop": "stop"},
            "Window": {"open": "fullopen", "close": "fullclose", "stop": "stop"},
            "Gate": {"open": "open", "close": "close", "stop": "stop"},
        }
        return commands[kind].get(cmd_id)
