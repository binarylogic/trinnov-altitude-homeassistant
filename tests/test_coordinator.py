"""Tests for publishing client snapshots through Home Assistant."""

from unittest.mock import AsyncMock

from homeassistant.core import HomeAssistant
from trinnov_altitude.lifecycle import (
    ControlHealth,
    PowerState,
    SyncState,
    TransportState,
)

from custom_components.trinnov_altitude.commands import TrinnovAltitudeCommands
from custom_components.trinnov_altitude.coordinator import TrinnovAltitudeCoordinator


async def test_coordinator_start_and_shutdown(
    hass: HomeAssistant, mock_trinnov_device
) -> None:
    """The coordinator subscribes once and delegates startup and shutdown."""
    client = mock_trinnov_device
    coordinator = TrinnovAltitudeCoordinator(
        hass, client, TrinnovAltitudeCommands(client), stable_device_id="ABC123"
    )
    await coordinator.async_shutdown()
    client.stop.assert_not_awaited()

    await coordinator.async_start(sync_timeout=15.0)
    await coordinator.async_start()
    client.register_adapter_callback.assert_called_once()
    client.start.assert_awaited_once_with(background=True)
    client.wait_synced.assert_awaited_once_with(15.0)
    assert coordinator.data.source == "Kaleidescape"

    await coordinator.async_shutdown()
    await coordinator.async_shutdown()
    client.deregister_adapter_callback.assert_called_once_with(
        client.register_adapter_callback.return_value
    )
    client.stop.assert_awaited_once()


async def test_coordinator_publishes_exact_snapshots(
    hass: HomeAssistant, mock_trinnov_device
) -> None:
    """Entity updates use client snapshots, including transitions with no new audio data."""
    client = mock_trinnov_device
    coordinator = TrinnovAltitudeCoordinator(
        hass, client, TrinnovAltitudeCommands(client), stable_device_id="ABC123"
    )
    await coordinator.async_start()

    callback = client.register_adapter_callback.call_args[0][1]
    client.state.source = "Apple TV"
    snapshot = client.snapshot
    client.state.source = "Blu-ray"
    callback(snapshot, [], [])
    assert coordinator.data is snapshot

    client.runtime = client.runtime.with_changes(
        power=PowerState.UNKNOWN,
        transport=TransportState.DISCONNECTED,
        sync=SyncState.UNSYNCED,
        control=ControlHealth.UNAVAILABLE,
    )
    disconnected = client.snapshot
    callback(disconnected, [], [])
    assert coordinator.data is disconnected
    await coordinator.async_shutdown()


async def test_coordinator_delegates_wake_after_initial_sync_timeout(
    hass: HomeAssistant, mock_trinnov_device_offline
) -> None:
    """A bootstrap timeout leaves the client running and wakeable."""
    client = mock_trinnov_device_offline
    client.wait_synced = AsyncMock(side_effect=TimeoutError)
    coordinator = TrinnovAltitudeCoordinator(
        hass, client, TrinnovAltitudeCommands(client), stable_device_id="ABC123"
    )
    await coordinator.async_start()
    assert coordinator.data.runtime.power is PowerState.UNKNOWN
    assert coordinator.can_wake
    await coordinator.async_power_on()
    client.wake.assert_awaited_once()
    client.start.assert_awaited_once_with(background=True)
    await coordinator.async_shutdown()
