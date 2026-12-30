"""Loxone client operations within the framework's external-client lifecycle."""

import asyncio
from asyncio import AbstractEventLoop
from functools import partial
from typing import Any

from pyloxone_api import LoxoneConnection
from ucapi_framework import BaseConfigManager, BaseIntegrationDriver, ExternalClientDevice

from const import Control, DeviceConfig
from controls import grouped_controls


class ConfigTokenStore:
    """Persist the complete library token, including its server binding and pin."""

    def __init__(self, config: DeviceConfig, manager: BaseConfigManager | None = None) -> None:
        self.config = config
        self.manager = manager

    def load(self) -> dict[str, Any] | None:
        return self.config.token

    def save(self, token: dict[str, Any] | None) -> None:
        self.config.token = token
        if self.manager is not None:
            self.manager.update(self.config)


class Device(ExternalClientDevice):
    """One Miniserver and its live controls; the framework owns retries and teardown."""

    def __init__(
        self,
        device_config: DeviceConfig,
        loop: AbstractEventLoop | None = None,
        config_manager: BaseConfigManager | None = None,
        driver: BaseIntegrationDriver | None = None,
    ) -> None:
        super().__init__(
            device_config,
            loop,
            config_manager=config_manager,
            driver=driver,
            watchdog_interval=5,
            reconnect_delay=2,
            max_reconnect_attempts=0,
        )
        self.controls: dict[str, list[Control]] = {}
        self.values: dict[str, Any] = {}
        self._listener: asyncio.Task[None] | None = None
        self._ready = asyncio.Event()

    @property
    def identifier(self) -> str:
        return self._device_config.identifier

    @property
    def name(self) -> str:
        return self._device_config.name

    @property
    def address(self) -> str:
        return self._device_config.address

    @property
    def log_id(self) -> str:
        return self.name

    @property
    def state(self) -> str:
        return "ON" if self.is_connected else "UNAVAILABLE"

    async def create_client(self) -> LoxoneConnection:
        config = self._device_config
        return LoxoneConnection(
            config.address,
            config.username,
            config.password,
            port=config.port,
            verify_ssl=config.verify_ssl,
            timeout=15,
            token_store=ConfigTokenStore(config, self._config_manager),
            executor=asyncio.to_thread,
        )

    async def connect_client(self) -> None:
        """Wait for authenticated readiness, rather than merely an open socket."""
        client: LoxoneConnection = self._client
        self._ready.clear()
        self.values.clear()
        await client.open(connect_websocket=False, max_tries=1)
        self.controls = grouped_controls(client.structure_file)
        self._listener = asyncio.create_task(
            client.run(on_state=partial(self._on_state, client), callback=partial(self._on_message, client)),
            name=f"loxone-{self.identifier}",
        )
        ready = asyncio.create_task(self._ready.wait())
        try:
            done, _ = await asyncio.wait({ready, self._listener}, timeout=30, return_when=asyncio.FIRST_COMPLETED)
            if self._listener in done:
                if self._listener.cancelled():
                    raise ConnectionError("Loxone session ended during startup")
                await self._listener  # Propagate authentication and session failures.
                raise ConnectionError("Loxone listener ended before becoming ready")
            if ready not in done or not self.check_client_connected():
                raise TimeoutError("Loxone authentication timed out")
        finally:
            ready.cancel()
            await asyncio.gather(ready, return_exceptions=True)
        self.push_update()

    def _on_state(self, client: LoxoneConnection, state: str) -> None:
        if client is not self._client:
            return
        if state == "connected":
            self._ready.set()
        else:
            self._ready.clear()
            # End this session before the library starts its retry loop. The
            # framework watchdog closes it and creates the replacement client.
            if state == "disconnected" and self._listener is not None:
                self._listener.cancel()

    def _on_message(self, client: LoxoneConnection, data: dict[str, Any]) -> None:
        if client is not self._client:
            return
        self.values.update(data)
        self.push_update()

    def check_client_connected(self) -> bool:
        return bool(
            self._client is not None
            and self._ready.is_set()
            and self._client.is_connected
            and self._listener is not None
            and not self._listener.done()
        )

    async def disconnect_client(self) -> None:
        """Close even partially initialized clients and consume the listener result."""
        self._ready.clear()
        task, self._listener = self._listener, None
        if task is not None:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        if self._client is not None:
            await self._client.close()

    async def cleanup_resources(self) -> None:
        self.values.clear()
        self.controls.clear()

    def value(self, control: Control, key: str, default: Any = None) -> Any:
        """Read a named state; missing values stay unknown until a real event."""
        return self.values.get(control.states.get(key, ""), default)

    async def send(self, control: Control, value: str | int | float) -> None:
        if not self.is_connected:
            raise ConnectionError("Miniserver is unavailable")
        if control.secured:
            raise ValueError("Secured controls require a visualisation password and are unsupported")
        await self._client.send_websocket_command(control.uuid, value)
