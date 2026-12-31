"""Manual Miniserver setup with authenticated validation and token persistence."""

import asyncio
import logging
from typing import Any

from pyloxone_api import LoxoneConnection, LoxoneException, LoxoneUnauthorisedError
from ucapi import IntegrationSetupError, RequestUserInput, SetupError
from ucapi_framework import BaseSetupFlow

from const import DeviceConfig
from device import ConfigTokenStore

_LOG = logging.getLogger(__name__)


class DeviceSetupFlow(BaseSetupFlow[DeviceConfig]):
    def get_manual_entry_form(self) -> RequestUserInput:
        fields: list[dict[str, Any]] = [
            {
                "id": "info",
                "label": {"en": "Miniserver connection"},
                "field": {
                    "label": {
                        "value": {
                            "en": "Enter the Miniserver address and Loxone user credentials. If two-step verification is enabled, "
                            "include a current authenticator code. Use an HTTPS address for TLS."
                        }
                    }
                },
            },
        ]
        for key, label, default, field in [
            ("name", "Name (optional)", "", "text"),
            ("address", "Address or Remote Connect host", "", "text"),
            ("port", "Port", 8080, "number"),
            ("username", "Username", "", "text"),
            ("password", "Password", "", "password"),
            ("otp", "Authenticator code (optional)", "", "text"),
            ("verify_ssl", "Verify certificate when using HTTPS", True, "checkbox"),
        ]:
            options = {"value": default}
            if key == "port":
                options.update(min=1, max=65535)
            fields.append({"id": key, "label": {"en": label}, "field": {field: options}})
        return RequestUserInput({"en": "Loxone Miniserver"}, fields)

    async def query_device(self, input_values: dict[str, Any]) -> DeviceConfig | SetupError | RequestUserInput:
        client: LoxoneConnection | None = None
        try:
            address = str(input_values.get("address", "")).strip()
            username = str(input_values.get("username", "")).strip()
            password = input_values.get("password", "")
            port = int(input_values.get("port", 8080))
            verify_ssl = input_values.get("verify_ssl", True)
            if isinstance(verify_ssl, str):
                verify_ssl = verify_ssl.strip().lower()
                if verify_ssl not in ("true", "false"):
                    raise ValueError("verify_ssl must be true or false")
                verify_ssl = verify_ssl == "true"
            if not isinstance(verify_ssl, bool):
                raise ValueError("verify_ssl must be a boolean")
            if not address or not username or not password or not 1 <= port <= 65535:
                return self.get_manual_entry_form()
            config = DeviceConfig(
                identifier="",
                name=str(input_values.get("name", "")).strip(),
                address=address,
                username=username,
                password=password,
                port=port,
                verify_ssl=verify_ssl,
            )
            client = LoxoneConnection(
                address,
                username,
                password,
                port=port,
                timeout=10,
                verify_ssl=config.verify_ssl,
                otp=str(input_values.get("otp", "")).strip() or None,
                token_store=ConfigTokenStore(config),
                executor=asyncio.to_thread,
            )
            async with asyncio.timeout(30):
                await client.open(connect_websocket=False, max_tries=1)
            info = client.structure_file.get("msInfo") or {}
            serial = info.get("serialNr")
            if not serial:
                _LOG.warning("Miniserver structure has no serial number")
                return SetupError(IntegrationSetupError.OTHER)
            config.identifier = str(serial)
            config.name = config.name or info.get("msName") or f"Loxone {serial}"
            return config
        except LoxoneUnauthorisedError:
            _LOG.exception("Miniserver setup authentication failed")
            return SetupError(IntegrationSetupError.AUTHORIZATION_ERROR)
        except ValueError, TypeError:
            _LOG.exception("Invalid value or type during Miniserver setup")
            return self.get_manual_entry_form()
        except TimeoutError:
            _LOG.exception("Miniserver setup timed out")
            return SetupError(IntegrationSetupError.TIMEOUT)
        except LoxoneException, OSError:
            _LOG.exception("Miniserver setup connection failed")
            return SetupError(IntegrationSetupError.CONNECTION_REFUSED)
        finally:
            if client is not None:
                try:
                    await client.close()
                except Exception:
                    _LOG.exception("Unable to close setup connection")
