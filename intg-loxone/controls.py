"""Parse structure files without changing the library's shared data."""

import logging
from typing import Any

from const import CONTROL_TYPES, Control

_LOG = logging.getLogger(__name__)


def grouped_controls(structure: dict[str, Any]) -> dict[str, list[Control]]:
    """Group supported controls by UC entity type, including nested outputs."""
    groups: dict[str, list[Control]] = {kind: [] for kind in CONTROL_TYPES}
    rooms = structure.get("rooms") or {}
    seen: set[str] = set()

    def visit(entries: dict[str, Any], parent: Control | None = None) -> None:
        for key, raw in entries.items():
            if not isinstance(raw, dict):
                continue
            uuid = raw.get("uuidAction") or key
            if not isinstance(uuid, str) or uuid in seen:
                continue
            seen.add(uuid)
            room_id = raw.get("room")
            room = (rooms.get(room_id) or {}).get("name") if room_id else None
            details = dict(raw.get("details") or {})
            if raw.get("type") in CONTROL_TYPES["climate"] and "format" not in details:
                details["format"] = "°F" if (structure.get("msInfo") or {}).get("tempUnit") == 1 else "°C"
            control = Control(
                uuid=uuid,
                name=raw.get("name") or uuid,
                type=raw.get("type", ""),
                states=raw.get("states") or {},
                details=details,
                room=room or (parent.room if parent else None),
                secured=bool(raw.get("isSecured")) or bool(parent and parent.secured),
                parent_uuid=parent.uuid if parent else None,
            )
            kind = next((kind for kind, types in CONTROL_TYPES.items() if control.type in types), None)
            if parent and parent.type == "LightControllerV2" and control.type == "Switch":
                kind = "light"
            if kind and not control.secured:
                groups[kind].append(control)
            elif control.type:
                _LOG.debug("Skipping unsupported or secured control type %s", control.type)
            visit(raw.get("subControls") or {}, control)

    visit(structure.get("controls") or {})
    return groups
