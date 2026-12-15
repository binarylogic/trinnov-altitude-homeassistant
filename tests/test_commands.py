"""Tests for dispatch through the Trinnov client."""

from unittest.mock import AsyncMock, MagicMock

import pytest
from homeassistant.exceptions import HomeAssistantError
from trinnov_altitude.exceptions import CommandConvergenceTimeoutError

from custom_components.trinnov_altitude.commands import TrinnovAltitudeCommands


@pytest.mark.parametrize(
    ("method", "args"),
    [
        ("power_off", ()),
        ("preset_set", (3,)),
        ("source_set_by_name", ("Apple TV",)),
        ("upmixer_set", ("dolby",)),
        ("mute_on", ()),
    ],
)
async def test_invoke_delegates_to_client(method, args) -> None:
    """The client owns source lookup, wire commands, and convergence."""
    client = MagicMock()
    command = AsyncMock()
    setattr(client, method, command)

    await TrinnovAltitudeCommands(client).invoke(method, *args)

    command.assert_awaited_once_with(*args)


async def test_invoke_wraps_protocol_command_errors() -> None:
    """Protocol command failures should surface as Home Assistant errors."""
    client = MagicMock()
    client.source_set = AsyncMock(
        side_effect=CommandConvergenceTimeoutError("source 0 to become active", 5.0)
    )
    with pytest.raises(HomeAssistantError, match="source 0"):
        await TrinnovAltitudeCommands(client).invoke("source_set", 0)
