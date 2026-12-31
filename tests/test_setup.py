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
def test_setup_errors_close_client(monkeypatch, caplog, exception, expected):
    client = Mock(open=AsyncMock(side_effect=exception), close=AsyncMock())
    monkeypatch.setattr(loxone_setup, "LoxoneConnection", lambda *_args, **_kwargs: client)
    result = asyncio.run(flow().query_device({"address": "host", "username": "user", "password": "pass"}))
    assert isinstance(result, SetupError)
    assert result.error_type == expected
    client.close.assert_awaited_once()
    assert any(record.exc_info and record.exc_info[1] is exception for record in caplog.records)


@pytest.mark.parametrize("exception", [ValueError("invalid value"), TypeError("invalid type")])
def test_setup_invalid_values_log_exception_and_redisplay_form(monkeypatch, caplog, exception):
    client = Mock(open=AsyncMock(side_effect=exception), close=AsyncMock())
    monkeypatch.setattr(loxone_setup, "LoxoneConnection", lambda *_args, **_kwargs: client)

    result = asyncio.run(flow().query_device({"address": "host", "username": "user", "password": "pass"}))

    assert isinstance(result, RequestUserInput)
    client.close.assert_awaited_once()
    assert any(record.exc_info and record.exc_info[1] is exception for record in caplog.records)


def test_missing_fields_redisplay_form():
    assert isinstance(asyncio.run(flow().query_device({})), RequestUserInput)


@pytest.mark.parametrize(
    "value,expected",
    [(True, True), (False, False), ("true", True), ("false", False), (" TRUE ", True), (" FALSE ", False)],
)
def test_setup_normalizes_certificate_verification(monkeypatch, value, expected):
    client = Mock(open=AsyncMock(), close=AsyncMock())
    client.structure_file = {"msInfo": {"serialNr": "123456"}}
    factory = Mock(return_value=client)
    monkeypatch.setattr(loxone_setup, "LoxoneConnection", factory)

    result = asyncio.run(
        flow().query_device(
            {"address": "host", "username": "user", "password": "pass", "port": "8080", "verify_ssl": value}
        )
    )

    assert isinstance(result, DeviceConfig)
    assert result.verify_ssl is expected
    assert factory.call_args.kwargs["verify_ssl"] is expected
    assert factory.call_args.kwargs["port"] == 8080
    client.open.assert_awaited_once()
    client.close.assert_awaited_once()


@pytest.mark.parametrize("value", [None, "", "invalid", 0, 1])
def test_setup_rejects_invalid_certificate_verification(monkeypatch, value):
    factory = Mock()
    monkeypatch.setattr(loxone_setup, "LoxoneConnection", factory)

    result = asyncio.run(
        flow().query_device({"address": "host", "username": "user", "password": "pass", "verify_ssl": value})
    )

    assert isinstance(result, RequestUserInput)
    factory.assert_not_called()
