"""Room controller V2 and AC controls, with native temperature units."""

from typing import Any

from ucapi import climate
from ucapi_framework import ClimateEntity

from const import Control, DeviceConfig
from device import Device
from entity import ControlEntity, bounded


class LoxoneClimate(ControlEntity, ClimateEntity):
    def __init__(self, config: DeviceConfig, control: Control, device: Device) -> None:
        self.fahrenheit = "°F" in control.details.get("format", "")
        super().__init__(
            config,
            control,
            device,
            "climate",
            features=[
                climate.Features.ON_OFF,
                climate.Features.HEAT,
                climate.Features.COOL,
                climate.Features.CURRENT_TEMPERATURE,
                climate.Features.TARGET_TEMPERATURE,
            ],
            attributes={"state": "UNKNOWN"},
            options={
                "temperature_unit": "F" if self.fahrenheit else "C",
                "target_temperature_step": 0.5,
                "min_temperature": 41 if self.fahrenheit else 5,
                "max_temperature": 95 if self.fahrenheit else 35,
            },
            cmd_handler=self.handle_command,
        )

    def read_attributes(self) -> dict[str, Any]:
        room = self.control.type == "IRoomControllerV2"
        mode = self.state_value("operatingMode" if room else "mode")
        modes = {0: "AUTO", 1: "HEAT", 2: "COOL", 3: "HEAT_COOL", 4: "HEAT", 5: "COOL", -1: "OFF"}
        if not room:
            modes = {0: "AUTO", 2: "AUTO", 3: "COOL", 4: "HEAT", 5: "FAN"}
        attrs: dict[str, Any] = {"state": modes.get(mode, "UNKNOWN")}
        if not room and self.state_value("status") == 0:
            attrs["state"] = "OFF"
        for key, state in {
            "current_temperature": "tempActual" if room else "temperature",
            "target_temperature": "tempTarget" if room else "targetTemperature",
        }.items():
            value = self.state_value(state)
            if value is not None:
                attrs[key] = float(value)
        return attrs

    def build_command(self, cmd_id: str, params: dict[str, Any]) -> str | None:
        room = self.control.type == "IRoomControllerV2"
        if cmd_id == climate.Commands.TARGET_TEMPERATURE:
            temperature = bounded(params["temperature"], 41 if self.fahrenheit else 5, 95 if self.fahrenheit else 35)
            # Manual operating mode makes the V2 manual setpoint effective.
            if room and self.state_value("operatingMode") not in {3, 4, 5}:
                raise ValueError("Select a manual HVAC mode before changing the room setpoint")
            return f"{'setManualTemperature' if room else 'setTarget'}/{temperature:g}"
        if cmd_id in {climate.Commands.ON, climate.Commands.OFF}:
            if room:
                return "setOperatingMode/0" if cmd_id == climate.Commands.ON else "setOperatingMode/-1"
            return cmd_id
        if cmd_id == climate.Commands.HVAC_MODE:
            mode = str(params["hvac_mode"]).upper()
            modes = (
                {"OFF": -1, "AUTO": 0, "HEAT_COOL": 3, "HEAT": 4, "COOL": 5}
                if room
                else {
                    "AUTO": 2,
                    "COOL": 3,
                    "HEAT": 4,
                }
            )
            if not room and mode == "OFF":
                return "off"
            if mode not in modes:
                raise ValueError("Unsupported HVAC mode")
            return f"{'setOperatingMode' if room else 'setMode'}/{modes[mode]}"
        return None
