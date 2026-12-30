"""Shared state subscription and command error handling for control entities."""

import logging
import math
from typing import Any

import ucapi
from pyloxone_api import LoxoneException
from ucapi_framework import Entity, create_entity_id

from const import Control, DeviceConfig
from device import Device

_LOG = logging.getLogger(__name__)


def bounded(value: Any, minimum: float, maximum: float) -> float:
    """Validate command numbers before forwarding them to the Miniserver."""
    if isinstance(value, bool):
        raise ValueError("Expected a number")
    result = float(value)
    if not math.isfinite(result) or not minimum <= result <= maximum:
        raise ValueError("Number outside supported range")
    return result


class ControlEntity(Entity):
    """Mixin for framework entities backed by a structure-file control."""

    def __init__(self, config: DeviceConfig, control: Control, device: Device, kind: str, **kwargs: Any) -> None:
        self.control = control
        self.device = device
        self._device = device
        super().__init__(
            create_entity_id(kind, config.identifier, control.uuid),
            control.name,
            area=control.room,
            **kwargs,
        )
        self.subscribe_to_device(device)

    def state_value(self, key: str, default: Any = None) -> Any:
        return self.device.value(self.control, key, default)

    async def sync_state(self) -> None:
        if not self.device.is_connected:
            self.set_unavailable()
        else:
            try:
                self.update(self.read_attributes())
            except ValueError, TypeError, OverflowError:
                _LOG.debug("Invalid state for %s", self.control.uuid)

    def read_attributes(self) -> dict[str, Any]:
        return {"state": "UNKNOWN"}

    async def handle_command(
        self,
        _entity: Any,
        cmd_id: str,
        params: dict[str, Any] | None = None,
        _: Any = None,
    ) -> ucapi.StatusCodes:
        if not self.device.is_connected:
            return ucapi.StatusCodes.SERVICE_UNAVAILABLE
        try:
            command = self.build_command(cmd_id, params or {})
            if command is None:
                return ucapi.StatusCodes.NOT_IMPLEMENTED
            await self.device.send(self.control, command)
            return ucapi.StatusCodes.OK
        except ValueError, TypeError, KeyError, OverflowError:
            return ucapi.StatusCodes.BAD_REQUEST
        except LoxoneException, OSError, RuntimeError:
            _LOG.warning("Command failed for %s", self.control.uuid)
            return ucapi.StatusCodes.SERVICE_UNAVAILABLE

    def build_command(self, cmd_id: str, params: dict[str, Any]) -> str | float | None:
        return None
