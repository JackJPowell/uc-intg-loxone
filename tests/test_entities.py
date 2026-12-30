"""Contract checks for discovered controls, native commands and state conversion."""

import asyncio
from copy import deepcopy
from unittest.mock import AsyncMock, Mock

import pytest
from ucapi import StatusCodes

from const import CONTROL_TYPES, Control, DeviceConfig
from controls import grouped_controls
from device import Device
from driver import ENTITY_CLASSES, create_entities
from sensor import unit_from_format


@pytest.fixture
def rig():
    loop = asyncio.new_event_loop()
    config = DeviceConfig("serial", "Home", "localhost", "user", "secret")
    device = Device(config, loop=loop)
    yield config, device
    loop.close()


def entity(rig, kind, control_type, states=None, values=None, details=None):
    config, device = rig
    control = Control("action", "Living room", control_type, states or {}, details or {}, "Living")
    device.values.update(values or {})
    result = ENTITY_CLASSES[kind](config, control, device)
    result._api = Mock()
    result._api.configured_entities.contains.return_value = True
    result._api.configured_entities.get.return_value = result
    result._api.configured_entities.update_attributes.side_effect = lambda _id, attrs: result.attributes.update(attrs)
    return result


def test_structure_groups_nested_controls_and_preserves_input():
    structure = {
        "msInfo": {"tempUnit": 1},
        "rooms": {"room": {"name": "Kitchen"}},
        "controls": {
            "master": {
                "name": "Lights",
                "type": "LightControllerV2",
                "room": "room",
                "subControls": {
                    "output": {"type": "Switch", "states": {"active": "s"}},
                    "dimmer": {"type": "Dimmer"},
                },
            },
            "secured": {"type": "Switch", "isSecured": True, "subControls": {"secured-child": {"type": "Dimmer"}}},
            "climate": {"type": "IRoomControllerV2"},
            "unknown": {"type": "UnknownControl"},
            "duplicate": {"uuidAction": "output", "type": "Switch"},
        },
    }
    original = deepcopy(structure)
    groups = grouped_controls(structure)
    assert structure == original
    assert [c.uuid for c in groups["light"]] == ["master", "output", "dimmer"]
    assert groups["light"][1].room == "Kitchen"
    assert groups["light"][1].parent_uuid == "master"
    assert groups["switch"] == []
    assert groups["climate"][0].details["format"] == "°F"


def test_every_supported_control_constructs_with_unique_id(rig):
    config, device = rig
    device.controls = {
        kind: [Control(f"{kind}-{t}", t, t, {}, {}) for t in types] for kind, types in CONTROL_TYPES.items()
    }
    entities = create_entities(config, device)
    assert len(entities) == sum(len(types) for types in CONTROL_TYPES.values())
    assert len({e.id for e in entities}) == len(entities)
    assert all("serial" in e.id for e in entities)


@pytest.mark.parametrize(
    "kind,control_type,cmd,params,expected",
    [
        ("switch", "Switch", "on", {}, "On"),
        ("switch", "TimedSwitch", "on", {}, "pulse"),
        ("switch", "TimedSwitch", "off", {}, "off"),
        ("button", "Pushbutton", "push", {}, "pulse"),
        ("light", "Dimmer", "on", {"brightness": 255}, 100),
        ("light", "Dimmer", "off", {}, "Off"),
        ("light", "LightControllerV2", "on", {}, "changeTo/99"),
        ("light", "LightControllerV2", "off", {}, "changeTo/0"),
        ("light", "ColorPickerV2", "on", {"hue": 120, "saturation": 80}, "hsv(120,80,100)"),
        ("light", "ColorPickerV2", "on", {"color_temperature": 3000}, "temp(100,3000)"),
        ("cover", "Jalousie", "position", {"position": 25}, "manualPosition/75"),
        ("cover", "Jalousie", "open", {}, "FullUp"),
        ("cover", "Window", "position", {"position": 25}, "moveToPosition/25"),
        ("cover", "Gate", "stop", {}, "stop"),
        ("climate", "IRoomControllerV2", "hvac_mode", {"hvac_mode": "HEAT"}, "setOperatingMode/4"),
        ("climate", "IRoomControllerV2", "off", {}, "setOperatingMode/-1"),
        ("climate", "AcControl", "target_temperature", {"temperature": 22}, "setTarget/22"),
        ("number", "Slider", "set_value", {"value": 42}, 42),
        ("media_player", "AudioZoneV2", "volume", {"volume": 33}, "volume/33"),
        ("media_player", "AudioZoneV2", "stop", {}, "pause"),
        ("media_player", "AudioZoneV2", "previous", {}, "prev"),
    ],
)
def test_native_commands(rig, kind, control_type, cmd, params, expected):
    e = entity(rig, kind, control_type)
    assert e.build_command(cmd, params) == expected
    assert e.build_command("unsupported", {}) is None


@pytest.mark.parametrize(
    "kind,control_type,states,values,expected",
    [
        ("light", "Dimmer", {"position": "s"}, {"s": 50}, {"state": "ON", "brightness": 128}),
        (
            "light",
            "ColorPickerV2",
            {"color": "s"},
            {"s": "hsv(120,80,50)"},
            {"state": "ON", "hue": 120, "saturation": 80, "brightness": 128},
        ),
        ("switch", "Switch", {"active": "s"}, {"s": 0}, {"state": "OFF"}),
        ("switch", "TimedSwitch", {"deactivationDelay": "s"}, {"s": 5}, {"state": "ON"}),
        ("cover", "Jalousie", {"position": "s"}, {"s": 0.25}, {"state": "OPEN", "position": 75}),
        ("cover", "Window", {"position": "s", "direction": "d"}, {"s": 0, "d": 1}, {"state": "OPENING", "position": 0}),
        ("sensor", "InfoOnlyAnalog", {"value": "s"}, {"s": 21.5}, {"state": "ON", "value": 21.5, "unit": ""}),
        ("sensor", "InfoOnlyDigital", {"active": "s"}, {"s": 0}, {"state": "ON", "value": False, "unit": ""}),
        ("sensor", "InfoOnlyText", {"text": "s"}, {"s": "Hello"}, {"state": "ON", "value": "Hello", "unit": ""}),
        ("number", "Slider", {"value": "s"}, {"s": 5}, {"state": "ON", "value": 5}),
        (
            "media_player",
            "AudioZoneV2",
            {"playState": "s", "volume": "v"},
            {"s": 2, "v": 33},
            {"state": "PLAYING", "volume": 33},
        ),
        (
            "climate",
            "IRoomControllerV2",
            {"operatingMode": "m", "tempActual": "a", "tempTarget": "t"},
            {"m": 4, "a": 21, "t": 22},
            {"state": "HEAT", "current_temperature": 21, "target_temperature": 22},
        ),
    ],
)
def test_live_states(rig, kind, control_type, states, values, expected):
    e = entity(rig, kind, control_type, states, values)
    assert e.read_attributes() == expected
    e.update(e.read_attributes())
    assert e.attributes == expected


@pytest.mark.parametrize(
    "kind,control_type,cmd,params",
    [
        ("light", "Dimmer", "on", {"brightness": -1}),
        ("light", "Dimmer", "on", {"brightness": 256}),
        ("light", "Dimmer", "on", {"brightness": True}),
        ("cover", "Jalousie", "position", {"position": float("nan")}),
        ("cover", "Window", "position", {}),
        ("number", "Slider", "set_value", {"value": float("inf")}),
        ("media_player", "AudioZoneV2", "volume", {"volume": 101}),
        ("climate", "AcControl", "hvac_mode", {"hvac_mode": "INVALID"}),
        ("switch", "Switch", "toggle", {}),
    ],
)
def test_invalid_commands_do_not_send(rig, kind, control_type, cmd, params, monkeypatch):
    e = entity(rig, kind, control_type)
    monkeypatch.setattr(Device, "is_connected", property(lambda self: True))
    e.device.send = AsyncMock()
    result = asyncio.run(e.handle_command(e, cmd, params))
    assert result == StatusCodes.BAD_REQUEST
    e.device.send.assert_not_awaited()


def test_command_failures_and_unavailable(rig, monkeypatch):
    e = entity(rig, "switch", "Switch")
    assert asyncio.run(e.handle_command(e, "on")) == StatusCodes.SERVICE_UNAVAILABLE
    monkeypatch.setattr(Device, "is_connected", property(lambda self: True))
    e.device.send = AsyncMock(side_effect=ConnectionError)
    assert asyncio.run(e.handle_command(e, "on")) == StatusCodes.SERVICE_UNAVAILABLE
    assert asyncio.run(e.handle_command(e, "unsupported")) == StatusCodes.NOT_IMPLEMENTED
    e.device.send = AsyncMock()
    assert asyncio.run(e.handle_command(e, "on")) == StatusCodes.OK
    e.device.send.assert_awaited_once_with(e.control, "On")
    assert e.attributes["state"] == "UNKNOWN"  # Wait for the server's state event.


def test_manual_lighting_controller_uses_children(rig):
    master = entity(rig, "light", "LightControllerV2", {"activeMoods": "m"}, {"m": "[]", "s": 1})
    master.device.controls = {
        "light": [Control("output", "Output", "Switch", {"active": "s"}, {}, parent_uuid="action")]
    }
    assert master.read_attributes()["state"] == "ON"
    master.device.values["s"] = 0
    assert master.read_attributes()["state"] == "OFF"


def test_number_increment_uses_live_bounds(rig):
    e = entity(
        rig, "number", "ValueSelector", {"value": "v", "max": "max", "step": "step"}, {"v": 19, "max": 20, "step": 2}
    )
    assert e.build_command("increment", {}) == 20
    assert e.build_command("decrement", {}) == 17


def test_format_units():
    assert unit_from_format("%.1f °C") == "°C"
    assert unit_from_format("%.0f%%") == "%"
