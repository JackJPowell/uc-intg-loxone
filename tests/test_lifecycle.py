"""Framework lifecycle checks with an asynchronous fake library client."""

import asyncio
from unittest.mock import Mock

import pytest
from ucapi_framework import DeviceEvents

import device as device_module
from const import DeviceConfig
from device import ConfigTokenStore, Device


class FakeConnection:
    """Only the public library surface used by this integration."""

    def __init__(self, *_args, **kwargs):
        self.is_connected = False
        self.closed = False
        self.structure_file = {"controls": {"action": {"type": "Switch", "states": {"active": "s"}}}}
        self.kwargs = kwargs
        self.fail_open = False
        self.fail_run = False
        self.ready_gate = asyncio.Event()
        self.ready_gate.set()
        self.stop = asyncio.Event()
        self.callback = None
        self.on_state = None
        self.sent = []

    async def open(self, **_kwargs):
        if self.fail_open:
            raise ConnectionError("Cannot connect")

    async def run(self, on_state, callback):
        self.on_state = on_state
        self.callback = callback
        await self.ready_gate.wait()
        if self.fail_run:
            on_state("failed")
            raise ConnectionError("Authentication failed")
        self.is_connected = True
        on_state("connected")
        await self.stop.wait()
        self.is_connected = False
        on_state("disconnected")
        await asyncio.Future()  # A library retry must be cancelled by the integration.

    async def close(self):
        self.is_connected = False
        self.closed = True

    async def send_websocket_command(self, uuid, value):
        self.sent.append((uuid, value))


def config():
    return DeviceConfig("serial", "Home", "localhost", "user", "pass")


def test_connect_readiness_commands_and_shutdown(monkeypatch):
    async def scenario():
        client = FakeConnection()
        client.ready_gate.clear()
        monkeypatch.setattr(device_module, "LoxoneConnection", lambda *_args, **_kwargs: client)
        dev = Device(config())
        states = []
        dev.events.on(DeviceEvents.CONNECTED, lambda *_: states.append("connected"))
        connecting = asyncio.create_task(dev.connect())
        await asyncio.sleep(0)
        assert not dev.is_connected
        client.ready_gate.set()
        assert await connecting
        assert states == ["connected"]
        assert dev.controls["switch"][0].uuid == "action"
        client.callback({"s": 1})
        assert dev.values["s"] == 1
        await dev.send(dev.controls["switch"][0], "Off")
        assert client.sent == [("action", "Off")]
        assert await dev.connect()  # Idempotent; one client and one readiness event.
        assert states == ["connected"]
        listener = dev._listener
        await dev.shutdown()
        assert client.closed and listener.done()
        assert not dev.is_connected
        assert dev._watchdog_task is None
        assert dev._listener is None
        client.callback({"s": 99})
        assert dev.values == {}

    asyncio.run(scenario())


@pytest.mark.parametrize("phase", ["open", "run"])
def test_failed_startup_closes_partial_client(monkeypatch, phase):
    async def scenario():
        client = FakeConnection()
        client.fail_open = phase == "open"
        client.fail_run = phase == "run"
        monkeypatch.setattr(device_module, "LoxoneConnection", lambda *_args, **_kwargs: client)
        dev = Device(config())
        dev._max_reconnect_attempts = None
        assert not await dev.connect()
        assert client.closed
        assert dev._client is None
        assert dev._listener is None
        await dev.shutdown()

    asyncio.run(scenario())


def test_startup_cancellation_releases_client(monkeypatch):
    async def scenario():
        client = FakeConnection()
        client.ready_gate.clear()
        monkeypatch.setattr(device_module, "LoxoneConnection", lambda *_args, **_kwargs: client)
        dev = Device(config())
        task = asyncio.create_task(dev.connect())
        for _ in range(20):
            await asyncio.sleep(0)
            if dev._listener is not None:
                break
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        assert client.closed
        assert dev._listener is None
        assert dev._client is None
        await dev.shutdown()

    asyncio.run(scenario())


def test_framework_reconnect_replaces_client_and_ignores_old_callbacks(monkeypatch):
    async def scenario():
        clients = []

        def factory(*_args, **_kwargs):
            client = FakeConnection()
            clients.append(client)
            return client

        monkeypatch.setattr(device_module, "LoxoneConnection", factory)
        dev = Device(config())
        dev._watchdog_interval = 0.005
        dev._reconnect_delay = 0.005
        assert await dev.connect()
        old = clients[0]
        old.callback({"s": 1})
        old.stop.set()
        async with asyncio.timeout(1):
            while len(clients) < 2 or not dev.is_connected:
                await asyncio.sleep(0.005)
        assert old.closed
        assert dev.values == {}
        old.callback({"s": 99})
        old.on_state("disconnected")
        assert dev.is_connected
        assert dev.values == {}
        clients[1].callback({"s": 0})
        assert dev.values == {"s": 0}
        await dev.shutdown()
        assert all(c.closed for c in clients)

    asyncio.run(scenario())


def test_token_store_persists_complete_token_without_logging_secrets():
    cfg = config()
    manager = Mock()
    store = ConfigTokenStore(cfg, manager)
    token = {"token": "secret", "public_key_pin": "pin", "binding": {"user": "user"}}
    store.save(token)
    assert store.load() == token
    manager.update.assert_called_once_with(cfg)
    assert "secret" not in repr(cfg)
    assert "pass" not in repr(cfg)
    store.save(None)
    assert cfg.token is None
