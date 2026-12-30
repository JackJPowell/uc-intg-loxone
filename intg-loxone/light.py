"""Dimmers, colour pickers, lighting controllers and switched lighting outputs."""

import json
import re
from typing import Any

from ucapi import light
from ucapi_framework import LightEntity

from const import Control, DeviceConfig
from device import Device
from entity import ControlEntity, bounded


class LoxoneLight(ControlEntity, LightEntity):
    def __init__(self, config: DeviceConfig, control: Control, device: Device) -> None:
        features = [light.Features.ON_OFF, light.Features.TOGGLE]
        if control.type in {"Dimmer", "EIBDimmer", "ColorPickerV2"}:
            features.append(light.Features.DIM)
        if control.type == "ColorPickerV2":
            features.append(light.Features.COLOR_TEMPERATURE)
            if control.details.get("pickerType") != "TunableWhite":
                features.append(light.Features.COLOR)
        super().__init__(
            config,
            control,
            device,
            "light",
            features=features,
            attributes={"state": "UNKNOWN"},
            cmd_handler=self.handle_command,
        )

    def read_attributes(self) -> dict[str, Any]:
        kind = self.control.type
        attrs: dict[str, Any] = {"state": "UNKNOWN"}
        level = None
        if kind in {"Dimmer", "EIBDimmer"}:
            level = self.state_value("position")
        elif kind == "Switch":
            level = self.state_value("active")
        elif kind == "ColorPickerV2":
            raw = self.state_value("color", "")
            match = re.fullmatch(r"(hsv|temp)\(([^)]+)\)", str(raw))
            if match:
                values = [float(v) for v in match[2].split(",")]
                if match[1] == "hsv" and len(values) == 3:
                    attrs.update(hue=values[0], saturation=values[1])
                    level = values[2]
                elif match[1] == "temp" and len(values) == 2:
                    level = values[0]
                    attrs["color_temperature"] = values[1]
        elif kind == "LightControllerV2":
            moods = self.state_value("activeMoods")
            if moods is not None:
                moods = json.loads(moods) if isinstance(moods, str) else moods
                if not isinstance(moods, list):
                    raise ValueError("Expected mood list")
                if moods:
                    attrs["state"] = "OFF" if all(str(m) == "0" for m in moods) else "ON"
                else:
                    # Manual lighting has no active mood. Inspect its outputs.
                    outputs = []
                    for output in self.device.controls.get("light", []):
                        if output.parent_uuid != self.control.uuid:
                            continue
                        key = (
                            "color"
                            if output.type == "ColorPickerV2"
                            else ("active" if output.type == "Switch" else "position")
                        )
                        value = self.device.value(output, key)
                        if value is None:
                            continue
                        if key == "color":
                            match = re.fullmatch(r"(hsv|temp)\(([^)]+)\)", str(value))
                            if not match:
                                continue
                            parts = match[2].split(",")
                            value = parts[2] if match[1] == "hsv" else parts[0]
                        outputs.append(float(value))
                    if any(v > 0 for v in outputs):
                        attrs["state"] = "ON"
                    elif outputs:
                        # Only report off when every output is known.
                        total = sum(c.parent_uuid == self.control.uuid for c in self.device.controls.get("light", []))
                        if len(outputs) == total:
                            attrs["state"] = "OFF"
        if level is not None:
            level = float(level)
            attrs["state"] = "ON" if level > 0 else "OFF"
            if kind != "Switch":
                attrs["brightness"] = round(max(0, min(100, level)) * 255 / 100)
        return attrs

    def build_command(self, cmd_id: str, params: dict[str, Any]) -> str | float | None:
        kind = self.control.type
        if cmd_id == light.Commands.TOGGLE:
            state = self.read_attributes()["state"]
            if state == "UNKNOWN":
                raise ValueError("Light state unknown")
            cmd_id = light.Commands.OFF if state == "ON" else light.Commands.ON
        if cmd_id == light.Commands.OFF:
            return {"LightControllerV2": "changeTo/0", "ColorPickerV2": "setBrightness/0"}.get(kind, "Off")
        if cmd_id != light.Commands.ON:
            return None
        if kind == "LightControllerV2":
            return "changeTo/99"
        if kind == "Switch":
            return "On"
        brightness = bounded(params["brightness"], 0, 255) * 100 / 255 if "brightness" in params else None
        if kind != "ColorPickerV2":
            return brightness if brightness is not None else "On"
        if "hue" in params or "saturation" in params:
            if self.control.details.get("pickerType") == "TunableWhite":
                raise ValueError("Colour is unsupported")
            attrs = self.read_attributes()
            hue = bounded(params.get("hue", attrs.get("hue", 0)), 0, 360)
            saturation = bounded(params.get("saturation", attrs.get("saturation", 100)), 0, 100)
            return f"hsv({hue:g},{saturation:g},{brightness if brightness is not None else 100:g})"
        if "color_temperature" in params:
            temperature = bounded(params["color_temperature"], 2700, 6500)
            return f"temp({brightness if brightness is not None else 100:g},{temperature:g})"
        return f"setBrightness/{brightness if brightness is not None else 100:g}"
