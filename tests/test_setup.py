"""Setup verifies authentication, handles errors, and always closes its client."""

import asyncio
from unittest.mock import AsyncMock, Mock

import pytest
from pyloxone_api import LoxoneUnauthorisedError
from ucapi import IntegrationSetupError, RequestUserInput, SetupError

import setup as loxone_setup
from const import DeviceConfig
from setup import DeviceSetupFlow


def flow():
    return DeviceSetupFlow(Mock(), driver=Mock())


def test_setup_saves_serial_name_and_token(monkeypatch):
    client = Mock()
    client.open = AsyncMock()
    client.close = AsyncMock()
    client.structure_file = {"msInfo": {"serialNr": "123456", "msName": "House"}}

    def factory(*args, **kwargs):
        kwargs["token_store"].save({"token": "private"})
        assert kwargs["otp"] == "123456"
        return client

    monkeypatch.setattr(loxone_setup, "LoxoneConnection", factory)
    cfg = asyncio.run(
        flow().query_device({"address": "localhost", "username": "user", "password": "pass", "otp": "123456"})
    )
    assert isinstance(cfg, DeviceConfig)
    assert cfg.identifier == "123456"
    assert cfg.name == "House"
    assert cfg.token == {"token": "private"}
    client.open.assert_awaited_once_with(connect_websocket=False, max_tries=1)
    client.close.assert_awaited_once()


@pytest.mark.parametrize(
    "exception,expected",
    [
        (LoxoneUnauthorisedError(), IntegrationSetupError.AUTHORIZATION_ERROR),
        (TimeoutError(), IntegrationSetupError.TIMEOUT),
        (ConnectionError(), IntegrationSetupError.CONNECTION_REFUSED),
    ],
)
def test_setup_errors_close_client(monkeypatch, exception, expected):
    client = Mock(open=AsyncMock(side_effect=exception), close=AsyncMock())
    monkeypatch.setattr(loxone_setup, "LoxoneConnection", lambda *_args, **_kwargs: client)
    result = asyncio.run(flow().query_device({"address": "host", "username": "user", "password": "pass"}))
    assert isinstance(result, SetupError)
    assert result.error_type == expected
    client.close.assert_awaited_once()


def test_missing_fields_redisplay_form():
    assert isinstance(asyncio.run(flow().query_device({})), RequestUserInput)
