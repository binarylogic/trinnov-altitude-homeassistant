"""Trinnov Altitude Media Player."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from homeassistant.components.media_player import (
    MediaPlayerDeviceClass,
    MediaPlayerEntity,
    MediaPlayerEntityFeature,
    MediaPlayerState,
)
from homeassistant.exceptions import HomeAssistantError

from trinnov_altitude.exceptions import TrinnovAltitudeError

from .const import DOMAIN
from .entity import TrinnovAltitudeEntity
from .models import TrinnovAltitudeIntegrationData
from .projection import is_control_ready, media_player_state
from .volume import db_to_level, level_to_db

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddEntitiesCallback


_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Set up the platform from a config entry."""
    data: TrinnovAltitudeIntegrationData = hass.data[DOMAIN][entry.entry_id]
    entities = [TrinnovAltitudeMediaPlayer(data.coordinator)]
    async_add_entities(entities)


class TrinnovAltitudeMediaPlayer(TrinnovAltitudeEntity, MediaPlayerEntity):
    """Representation of a Trinnov Altitude device."""

    _attr_device_class = MediaPlayerDeviceClass.RECEIVER
    _attr_name = None
    _attr_supported_features = (
        MediaPlayerEntityFeature.SELECT_SOURCE
        | MediaPlayerEntityFeature.TURN_ON
        | MediaPlayerEntityFeature.TURN_OFF
        | MediaPlayerEntityFeature.VOLUME_MUTE
        | MediaPlayerEntityFeature.VOLUME_SET
        | MediaPlayerEntityFeature.VOLUME_STEP
    )

    async def async_mute_volume(self, mute: bool) -> None:
        """Mute the volume."""
        await self._commands.invoke("mute_set", mute)

    async def async_select_source(self, source: str) -> None:
        """Select source."""
        try:
            await self._commands.invoke("source_set_by_name", source)
        except ValueError as exc:
            raise HomeAssistantError(str(exc)) from exc

    async def async_turn_on(self) -> None:
        """Power on command."""
        _LOGGER.debug(
            "Wake-on-LAN requested via media_player: host=%s mac=%s transport=%s sync=%s power_status=%s",
            self._client.host,
            self._client.mac,
            self._state.runtime.transport.value,
            self._state.runtime.sync.value,
            self._state.runtime.power.value,
        )
        try:
            await self.coordinator.async_power_on()
        except TrinnovAltitudeError as exc:
            raise HomeAssistantError(str(exc)) from exc

    async def async_turn_off(self) -> None:
        """Power off command."""
        await self._commands.invoke("power_off")

    async def async_toggle(self) -> None:
        """Shut down a ready device or request wake when a wake path is available."""
        if is_control_ready(self._state):
            await self.async_turn_off()
        elif self.coordinator.can_wake:
            await self.async_turn_on()
        else:
            raise HomeAssistantError(
                "Trinnov Altitude is unavailable and Wake-on-LAN is not configured."
            )

    async def async_volume_up(self) -> None:
        """Turn volume up for media player."""
        await self._commands.invoke("volume_up")

    async def async_volume_down(self) -> None:
        """Turn volume down for media player."""
        await self._commands.invoke("volume_down")

    async def async_set_volume_level(self, volume: float) -> None:
        """Set volume level, range 0..1."""
        await self._commands.invoke("volume_set", level_to_db(volume))

    @property
    def available(self) -> bool:
        """Return if device is available."""
        return self.coordinator.can_wake or is_control_ready(self._state)

    @property
    def source(self) -> str | None:
        """Current source."""
        return self._state.source

    @property
    def source_list(self) -> list[str] | None:
        """List of available input sources."""
        return [value for _, value in self._state.sources]

    @property
    def is_volume_muted(self) -> bool | None:
        """Boolean if volume is currently muted."""
        return self._state.mute

    @property
    def volume_level(self) -> float | None:
        """Volume level of the media player, range 0..1."""
        if self._state.volume is None:
            return None
        return db_to_level(self._state.volume)

    @property
    def state(self) -> MediaPlayerState | None:
        """State of device."""
        return media_player_state(self._state)
