"""Home Assistant policy for client lifecycle state."""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.components.media_player import MediaPlayerState

from trinnov_altitude.lifecycle import ControlHealth, PowerState

if TYPE_CHECKING:
    from trinnov_altitude.adapter import AltitudeSnapshot


def is_control_ready(snapshot: AltitudeSnapshot) -> bool:
    """Return whether the current session accepts ordinary control commands."""
    return snapshot.runtime.control is ControlHealth.AVAILABLE


def media_player_state(snapshot: AltitudeSnapshot) -> MediaPlayerState | None:
    """Map a single snapshot to the media player's Home Assistant state."""
    if snapshot.runtime.power is PowerState.OFF:
        return MediaPlayerState.OFF
    if not is_control_ready(snapshot):
        return None
    if snapshot.source_format:
        return MediaPlayerState.PLAYING
    return MediaPlayerState.IDLE
