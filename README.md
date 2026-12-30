[![Discord](https://badgen.net/discord/online-members/zGVYf58)](https://discord.gg/zGVYf58)
![GitHub Release](https://img.shields.io/github/v/release/jackjpowell/uc-intg-loxone)
![GitHub Downloads (all assets, all releases)](https://img.shields.io/github/downloads/jackjpowell/uc-intg-loxone/total)
<a href="#"><img src="https://img.shields.io/maintenance/yes/2027.svg"></a>
[![Buy Me A Coffee](https://img.shields.io/badge/Buy_Me_A_Coffee&nbsp;☕-FFDD00?logo=buy-me-a-coffee&logoColor=white&labelColor=grey)](https://buymeacoffee.com/jackpowell)

# Loxone integration for Unfolded Circle Remote

Control Loxone Miniserver devices from Remote Two/3 using
[pyloxone-api](https://pypi.org/project/pyloxone-api/) and
[ucapi-framework](https://github.com/JackJPowell/ucapi-framework).
Requires Python 3.14 or newer.

The integration reads the authenticated `LoxAPP3.json` structure, groups controls
by entity type, and receives live state values over the library's WebSocket.
Each Miniserver uses its serial number as its identifier; each entity also
includes the control's action UUID. Room names become entity areas.

| Remote entity / module | Loxone control types | Features |
| --- | --- | --- |
| Light / `light.py` | Dimmer, EIBDimmer | On/off, toggle, brightness |
| Light / `light.py` | ColorPickerV2 | Brightness, HSV colour where supported, colour temperature |
| Light / `light.py` | LightControllerV2 | On/off and toggle; individual subcontrols appear as lights |
| Switch / `switch.py` | Switch, TimedSwitch | On/off and toggle; timed activation sends a pulse |
| Cover / `cover.py` | Jalousie | Open, close, stop, position, tilt position when available |
| Cover / `cover.py` | Gate, Window | Open, close, stop; position for Window |
| Button / `button.py` | Pushbutton | Push |
| Sensor / `sensor.py` | InfoOnlyAnalog, InfoOnlyDigital, PresenceDetector | Native numeric or binary readings and units |
| Sensor / `sensor.py` | InfoOnlyText, TextInput, TextState | Read-only text |
| Climate / `climate.py` | IRoomControllerV2, AcControl | Current/target temperature, HVAC mode, on/off |
| Media player / `media_player.py` | AudioZoneV2 | Play/pause, stop via pause, next/previous, volume |
| Number / `number.py` | Slider, ValueSelector | Set, increment/decrement with bounds |

Unknown values remain unknown until the Miniserver sends them. Commands do not
invent a successful state change. The library queues commands; an OK response
means the command was accepted for sending, with actual state confirmed by events.

Lighting-controller activation restores the last mood (`changeTo/99`); off selects
mood zero. Lighting controllers expose their outputs separately for dimming and
colour control. To change a room-controller V2 target, first select a manual HVAC
mode (HEAT, COOL, or HEAT_COOL). AUTO uses the Miniserver's schedule. Temperature
units follow the control format or the Miniserver's temperature setting.

Setup is manual. Add the integration in the Remote's configurator and enter:

1. Miniserver IP address, hostname, or `connect.loxonecloud.com/<serial>`.
2. Port (default 8080; use the port configured on your Miniserver).
3. Loxone username and password with permission to access the controls.
4. A current authenticator code if two-step verification is enabled.
5. Optionally a friendly name. TLS certificate verification defaults to enabled.

Use an `https://` address for TLS. Certificate verification can be disabled for a
Miniserver using a self-signed certificate. Setup authenticates and retrieves the
serial number before saving the device. The token, its server binding, and its
public key pin are persisted through the library's token-store interface, including
refreshes. Treat the integration's configuration directory as secret: it contains
credentials and authentication tokens. A revoked token or changed credentials may
require setting up the Miniserver again.

`ExternalClientDevice` is used because the library owns the WebSocket, protocol,
authentication and keepalive handling. The framework handles connect/disconnect,
connection events, watchdog recovery, retry backoff, standby and shutdown. The
integration implements only client hooks, a cancellable listener task, state
mapping and commands. Authentication readiness is awaited before entity registration.
On a session failure, the library supervisor is stopped before its retry loop so
the framework remains responsible for reconnecting. Partial startups are cleaned
up, old-client callbacks are ignored, and each reconnect reloads the structure.

The library also provides secured commands, control history/notes, daytimer/weather
tables and Remote Connect. Remote Connect is available through the host field;
history/notes and table data are not exposed as Remote entities. Secured controls
and unsupported control types (including older room controllers, alarms, intercoms,
and energy-management blocks) are skipped. No automatic network discovery is provided.
After changing the Miniserver's control definitions, reconnect or restart the
integration and refresh the available entities in the Remote configurator.

Run locally:

```shell
uv sync --group dev
uv run python intg-loxone/driver.py
```

Set `UC_CONFIG_HOME` to a writable configuration directory. Logging is controlled
by the framework's `UC_LOG_LEVEL` setting.

Verify changes:

```shell
uv run ruff check intg-loxone tests
uv run ruff format --check intg-loxone tests
uv run ty check
uv run pytest
```

Tests use a fake library client and do not contact or control a real Miniserver.
Live hardware validation is still required before a release.

Build and run with Docker:

```shell
docker build -t uc-intg-loxone .
docker run --rm --network host -v ./config:/config uc-intg-loxone
```

The container starts `intg-loxone/driver.py` and stores configuration in `/config`.
The development compose file also provides the UC Core Simulator and automatic
Python reloads:

```shell
docker compose -f dev/docker-compose.yml up --build
```

The integration source retains its MPL-2.0 license. The runtime library
[pyloxone-api](https://github.com/JoDehli/pyloxone-api) is AGPL-3.0-only;
see [dependency license generation](docs/licenses.md) for distribution notices.
