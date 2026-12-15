"""Publish Trinnov client snapshots to Home Assistant entities."""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.core import callback
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from trinnov_altitude.adapter import AltitudeSnapshot, AltitudeStateAdapter

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from trinnov_altitude.adapter import AdapterEvent, StateDelta
    from trinnov_altitude.client import Callback, TrinnovAltitudeClient

    from .commands import TrinnovAltitudeCommands


class TrinnovAltitudeCoordinator(DataUpdateCoordinator[AltitudeSnapshot]):
    """Bridge a client-owned session into the entity update loop."""

    def __init__(
        self,
        hass: HomeAssistant,
        client: TrinnovAltitudeClient,
        commands: TrinnovAltitudeCommands,
        stable_device_id: str,
    ) -> None:
        """Initialize the coordinator."""
        super().__init__(hass, logger=client.logger, name="trinnov_altitude")
        self.client = client
        self.commands = commands
        self.stable_device_id = stable_device_id
        self.can_wake = client.power_on_available()
        self.data = client.snapshot
        self._adapter_callback_handle: Callback | None = None

    async def async_start(self, sync_timeout: float = 10.0) -> None:
        """Subscribe and give initially online devices time to populate entities."""
        if self._adapter_callback_handle is not None:
            return
        self._adapter_callback_handle = self.client.register_adapter_callback(
            AltitudeStateAdapter(), self._handle_adapter_update
        )
        await self.client.start(background=True)
        try:
            await self.client.wait_synced(sync_timeout)
        except TimeoutError:
            self.client.logger.debug(
                "Trinnov has not synced yet; the client will continue in the background."
            )

    async def async_shutdown(self) -> None:
        """Unsubscribe and stop the client."""
        if self._adapter_callback_handle is None:
            return
        self.client.deregister_adapter_callback(self._adapter_callback_handle)
        self._adapter_callback_handle = None
        await self.client.stop()

    async def async_power_on(self) -> None:
        """Request Wake-on-LAN through the client lifecycle."""
        await self.client.wake()

    @callback
    def _handle_adapter_update(
        self,
        snapshot: AltitudeSnapshot,
        _deltas: list[StateDelta],
        _events: list[AdapterEvent],
    ) -> None:
        """Publish the exact snapshot produced by the client."""
        self.async_set_updated_data(snapshot)
