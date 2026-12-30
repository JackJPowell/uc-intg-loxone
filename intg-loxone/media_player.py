"""AudioZoneV2 playback and volume controls."""

from typing import Any

from ucapi import media_player
from ucapi_framework import MediaPlayerEntity

from const import Control, DeviceConfig
from device import Device
from entity import ControlEntity, bounded


class LoxoneMediaPlayer(ControlEntity, MediaPlayerEntity):
    def __init__(self, config: DeviceConfig, control: Control, device: Device) -> None:
        super().__init__(
            config,
            control,
            device,
            "media_player",
            features=[
                media_player.Features.PLAY_PAUSE,
                media_player.Features.STOP,
                media_player.Features.NEXT,
                media_player.Features.PREVIOUS,
                media_player.Features.VOLUME,
                media_player.Features.VOLUME_UP_DOWN,
            ],
            attributes={"state": "UNKNOWN"},
            device_class=media_player.DeviceClasses.SPEAKER,
            cmd_handler=self.handle_command,
        )

    def read_attributes(self) -> dict[str, Any]:
        attrs: dict[str, Any] = {
            "state": {-1: "OFF", 0: "ON", 1: "PAUSED", 2: "PLAYING"}.get(self.state_value("playState"), "UNKNOWN")
        }
        volume = self.state_value("volume")
        if volume is not None:
            attrs["volume"] = round(float(volume))
        return attrs

    def build_command(self, cmd_id: str, params: dict[str, Any]) -> str | None:
        if cmd_id == media_player.Commands.VOLUME:
            return f"volume/{bounded(params['volume'], 0, 100):g}"
        if cmd_id == media_player.Commands.PLAY_PAUSE:
            return "pause" if self.state_value("playState") == 2 else "play"
        # AudioZoneV2 has no stop command; pause is the supported way to stop playback.
        return {
            "play": "play",
            "pause": "pause",
            "stop": "pause",
            "next": "next",
            "previous": "prev",
            "volume_up": "volUp",
            "volume_down": "volDown",
        }.get(cmd_id)
