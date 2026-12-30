"""Unfolded Circle Loxone integration entry point."""

import asyncio
import logging

from ucapi_framework import BaseConfigManager, BaseIntegrationDriver, get_config_path

from button import LoxoneButton
from climate import LoxoneClimate
from const import DeviceConfig
from cover import LoxoneCover
from device import Device
from light import LoxoneLight
from media_player import LoxoneMediaPlayer
from number import LoxoneNumber
from sensor import LoxoneSensor
from setup import DeviceSetupFlow
from switch import LoxoneSwitch

_LOG = logging.getLogger(__name__)

ENTITY_CLASSES = {
    "light": LoxoneLight,
    "switch": LoxoneSwitch,
    "cover": LoxoneCover,
    "button": LoxoneButton,
    "sensor": LoxoneSensor,
    "climate": LoxoneClimate,
    "media_player": LoxoneMediaPlayer,
    "number": LoxoneNumber,
}


def create_entities(config: DeviceConfig, device: Device) -> list:
    """Create entities from the authenticated structure file, grouped by type."""
    entities = []
    for kind, cls in ENTITY_CLASSES.items():
        for control in device.controls.get(kind, []):
            entity = cls(config, control, device)
            try:
                # Initial state events can arrive before registry construction.
                entity.attributes.update(entity.read_attributes())
            except ValueError, TypeError, OverflowError:
                _LOG.debug("Ignoring invalid initial state for %s", control.uuid)
            entities.append(entity)
    return entities


async def main() -> None:
    BaseIntegrationDriver.configure_logging()
    driver: BaseIntegrationDriver[Device, DeviceConfig] = BaseIntegrationDriver(
        device_class=Device,
        entity_classes=[create_entities],
        require_connection_before_registry=True,
    )
    driver.config_manager = BaseConfigManager(
        get_config_path(driver.api.config_dir_path),
        driver.on_device_added,
        driver.on_device_removed,
        config_class=DeviceConfig,
    )
    try:
        await driver.register_all_device_instances()
        await driver.api.init("driver.json", DeviceSetupFlow.create_handler(driver))
        await driver.run()
    finally:
        await driver.shutdown()


if __name__ == "__main__":
    asyncio.run(main())
