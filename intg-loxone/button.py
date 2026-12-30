"""Loxone pushbuttons."""

from typing import Any

from ucapi import button
from ucapi_framework import ButtonEntity

from const import Control, DeviceConfig
from device import Device
from entity import ControlEntity


class LoxoneButton(ControlEntity, ButtonEntity):
    def __init__(self, config: DeviceConfig, control: Control, device: Device) -> None:
        super().__init__(config, control, device, "button", cmd_handler=self.handle_command)

    def read_attributes(self) -> dict[str, Any]:
        return {"state": "AVAILABLE"}

    def build_command(self, cmd_id: str, params: dict[str, Any]) -> str | None:
        return "pulse" if cmd_id == button.Commands.PUSH else None
