"""Dispatch Home Assistant commands through the Trinnov client."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from homeassistant.exceptions import HomeAssistantError

from trinnov_altitude.exceptions import NotConnectedError, TrinnovAltitudeError

if TYPE_CHECKING:
    from trinnov_altitude.client import TrinnovAltitudeClient


class TrinnovAltitudeCommands:
    """Translate client errors for Home Assistant callers."""

    def __init__(self, client: TrinnovAltitudeClient) -> None:
        """Initialize command dispatch."""
        self._client = client

    async def invoke(self, method_name: str, *args: Any) -> None:
        """Call a client method using its native completion semantics."""
        try:
            await getattr(self._client, method_name)(*args)
        except NotConnectedError:
            raise
        except TrinnovAltitudeError as exc:
            raise HomeAssistantError(str(exc)) from exc
