"""Slider and value-selector controls."""

from typing import Any

from ucapi import number
from ucapi_framework import NumberEntity

from const import Control, DeviceConfig
from device import Device
from entity import ControlEntity, bounded
from sensor import unit_from_format


class LoxoneNumber(ControlEntity, NumberEntity):
    def __init__(self, config: DeviceConfig, control: Control, device: Device) -> None:
        super().__init__(
            config,
            control,
            device,
            "number",
            features=[number.Features.VALUE],
            attributes={"state": "UNKNOWN"},
            options={
                "min": control.details.get("min", 0),
                "max": control.details.get("max", 100),
                "step": control.details.get("step", 1),
                "unit": unit_from_format(control.details.get("format", "")),
            },
            cmd_handler=self.handle_command,
        )

    def read_attributes(self) -> dict[str, Any]:
        value = self.state_value("value", self.device.values.get(self.control.uuid))
        return {"state": "UNKNOWN"} if value is None else {"state": "ON", "value": float(value)}

    def build_command(self, cmd_id: str, params: dict[str, Any]) -> float | None:
        minimum = float(self.state_value("min", self.control.details.get("min", 0)))
        maximum = float(self.state_value("max", self.control.details.get("max", 100)))
        if cmd_id == number.Commands.SET_VALUE:
            return bounded(params["value"], minimum, maximum)
        if cmd_id in {number.Commands.INCREMENT, number.Commands.DECREMENT}:
            current = self.read_attributes().get("value")
            if current is None:
                raise ValueError("Number state unknown")
            step = bounded(
                params.get("step", self.state_value("step", self.control.details.get("step", 1))), 0.000001, 1e9
            )
            value = current + (step if cmd_id == number.Commands.INCREMENT else -step)
            return max(minimum, min(maximum, value))
        return None
