"""Test the Trinnov Altitude media player platform."""

import logging

import pytest
from homeassistant.components.media_player import (
    ATTR_INPUT_SOURCE,
    ATTR_INPUT_SOURCE_LIST,
    ATTR_MEDIA_VOLUME_LEVEL,
    ATTR_MEDIA_VOLUME_MUTED,
    SERVICE_SELECT_SOURCE,
    SERVICE_TOGGLE,
    SERVICE_TURN_OFF,
    SERVICE_TURN_ON,
    SERVICE_VOLUME_DOWN,
    SERVICE_VOLUME_MUTE,
    SERVICE_VOLUME_SET,
    SERVICE_VOLUME_UP,
    MediaPlayerState,
)
from homeassistant.const import ATTR_ENTITY_ID
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from trinnov_altitude.lifecycle import (
    ControlHealth,
    PowerState,
    SyncState,
    TransportState,
)

from custom_components.trinnov_altitude.const import DOMAIN
from custom_components.trinnov_altitude.media_player import TrinnovAltitudeMediaPlayer


async def test_media_player(hass: HomeAssistant, mock_config_entry, mock_setup_entry):
    """Test media player entity is created with correct state."""
    mock_config_entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    # Test media player entity
    state = hass.states.get("media_player.trinnov_altitude_192_168_1_100")
    assert state
    assert state.state == MediaPlayerState.PLAYING
    assert state.attributes.get(ATTR_MEDIA_VOLUME_MUTED) is False
    assert state.attributes.get(ATTR_MEDIA_VOLUME_LEVEL) == pytest.approx(2 / 3)

    data = hass.data[DOMAIN][mock_config_entry.entry_id]
    entity = TrinnovAltitudeMediaPlayer(data.coordinator)
    assert state.attributes[ATTR_INPUT_SOURCE] == "Kaleidescape"
    assert state.attributes[ATTR_INPUT_SOURCE_LIST] == [
        "Kaleidescape",
        "Apple TV",
        "Blu-ray",
    ]
    assert entity.source == "Kaleidescape"
    assert entity.source_list == ["Kaleidescape", "Apple TV", "Blu-ray"]


async def test_media_player_playing_state(
    hass: HomeAssistant, mock_config_entry, mock_setup_entry
):
    """Test media player shows playing state when source format is present."""
    mock_device = mock_setup_entry.return_value
    mock_device.state.source_format = "Dolby TrueHD 7.1"

    mock_config_entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    state = hass.states.get("media_player.trinnov_altitude_192_168_1_100")
    assert state
    assert state.state == MediaPlayerState.PLAYING


async def test_media_player_power_transitions_and_toggle(
    hass: HomeAssistant,
    mock_config_entry,
    mock_trinnov_device_offline,
    mock_setup_entry,
):
    """Keep wake actions usable without misreporting unverified power."""
    device = mock_trinnov_device_offline
    mock_setup_entry.return_value = device

    mock_config_entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    player_id = "media_player.trinnov_altitude_192_168_1_100"
    power_id = "sensor.trinnov_altitude_192_168_1_100_power_status"
    remote_id = "remote.trinnov_altitude_192_168_1_100"

    def assert_states(player: str, power: str, remote: str) -> None:
        assert hass.states.is_state(player_id, player)
        assert hass.states.is_state(power_id, power)
        assert hass.states.is_state(remote_id, remote)

    async def toggle() -> None:
        await hass.services.async_call(
            "media_player", SERVICE_TOGGLE, {ATTR_ENTITY_ID: player_id}, blocking=True
        )

    assert_states("unknown", "unknown", "off")
    await toggle()
    device.wake.assert_awaited_once()
    device.power_off.assert_not_awaited()

    publish = device.register_adapter_callback.call_args[0][1]
    device.runtime = device.runtime.with_changes(power=PowerState.WAKING)
    publish(device.snapshot, [], [])
    assert_states("unknown", "waking", "off")

    # A failed wake leaves power unverified. The next action can try again.
    device.runtime = device.runtime.with_changes(power=PowerState.UNKNOWN)
    publish(device.snapshot, [], [])
    assert_states("unknown", "unknown", "off")
    await hass.services.async_call(
        "media_player", SERVICE_TURN_ON, {ATTR_ENTITY_ID: player_id}, blocking=True
    )
    assert device.wake.await_count == 2

    ready_runtime = device.runtime.with_changes(
        power=PowerState.READY,
        transport=TransportState.CONNECTED,
        control=ControlHealth.AVAILABLE,
        sync=SyncState.SYNCED,
    )
    disconnected_runtime = device.runtime
    device.runtime = ready_runtime
    device.state.source_format = "PCM"
    publish(device.snapshot, [], [])
    assert_states("playing", "ready", "on")

    # Lose the connection after readiness and recover on a fresh snapshot.
    device.runtime = disconnected_runtime
    publish(device.snapshot, [], [])
    assert_states("unknown", "unknown", "off")
    device.runtime = ready_runtime
    publish(device.snapshot, [], [])
    assert_states("playing", "ready", "on")

    await toggle()
    device.power_off.assert_awaited_once()
    assert_states("off", "off", "off")
    await toggle()
    assert device.wake.await_count == 3


@pytest.mark.parametrize(
    ("can_wake", "expected"), [(True, "unknown"), (False, "unavailable")]
)
async def test_media_player_booting_state(
    hass: HomeAssistant, mock_config_entry, mock_setup_entry, can_wake, expected
):
    """A TCP connection during bootstrap cannot make the entity controllable."""
    mock_device = mock_setup_entry.return_value
    mock_device.connected = True
    mock_device.power_on_available.return_value = can_wake
    mock_device.state.synced = False
    mock_device.runtime = mock_device.runtime.with_changes(
        sync=SyncState.SYNCING,
        control=ControlHealth.CONNECTING,
        power=PowerState.WAKING,
    )

    mock_config_entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    state = hass.states.get("media_player.trinnov_altitude_192_168_1_100")
    assert state
    assert state.state == expected


async def test_media_player_idle_state_when_ready_without_source_format(
    hass: HomeAssistant, mock_config_entry, mock_setup_entry
):
    """Test media player shows idle when ready without an active source format."""
    mock_device = mock_setup_entry.return_value
    mock_device.state.source_format = None

    mock_config_entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    state = hass.states.get("media_player.trinnov_altitude_192_168_1_100")
    assert state
    assert state.state == MediaPlayerState.IDLE


async def test_media_player_select_source_invalid_name_raises_ha_error(
    hass: HomeAssistant, mock_config_entry, mock_setup_entry
):
    """Invalid source names should surface as HomeAssistantError."""
    mock_config_entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    with pytest.raises(HomeAssistantError, match="Unknown source name: Bad Source"):
        await hass.services.async_call(
            "media_player",
            SERVICE_SELECT_SOURCE,
            {
                ATTR_ENTITY_ID: "media_player.trinnov_altitude_192_168_1_100",
                ATTR_INPUT_SOURCE: "Bad Source",
            },
            blocking=True,
        )


async def test_media_player_unavailable_when_not_connected_and_no_wake_path(
    hass: HomeAssistant, mock_config_entry, mock_setup_entry
):
    """Media player should be unavailable if it is neither connected nor wakeable."""
    mock_device = mock_setup_entry.return_value
    mock_device.connected = False
    mock_device.runtime = mock_device.runtime.with_changes(
        power=PowerState.UNKNOWN,
        transport=TransportState.DISCONNECTED,
        sync=SyncState.UNSYNCED,
        control=ControlHealth.UNAVAILABLE,
    )
    mock_device.power_on_available.return_value = False

    mock_config_entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    state = hass.states.get("media_player.trinnov_altitude_192_168_1_100")
    assert state
    assert state.state == "unavailable"


async def test_media_player_turn_on(
    hass: HomeAssistant, mock_config_entry, mock_setup_entry, caplog
):
    """Test turning on media player."""
    caplog.set_level(
        logging.DEBUG,
        logger="custom_components.trinnov_altitude.media_player",
    )
    mock_config_entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    mock_device = mock_setup_entry.return_value

    await hass.services.async_call(
        "media_player",
        SERVICE_TURN_ON,
        {
            ATTR_ENTITY_ID: "media_player.trinnov_altitude_192_168_1_100",
        },
        blocking=True,
    )

    mock_device.wake.assert_awaited_once()
    assert "Wake-on-LAN requested via media_player" in caplog.text
    assert "host=192.168.1.100" in caplog.text
    assert "mac=00:11:22:33:44:55" in caplog.text


async def test_media_player_turn_off(
    hass: HomeAssistant, mock_config_entry, mock_setup_entry
):
    """Test turning off media player."""
    mock_config_entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    mock_device = mock_setup_entry.return_value

    await hass.services.async_call(
        "media_player",
        SERVICE_TURN_OFF,
        {
            ATTR_ENTITY_ID: "media_player.trinnov_altitude_192_168_1_100",
        },
        blocking=True,
    )

    mock_device.power_off.assert_awaited_once_with()
    mock_device.command.assert_not_called()

    state = hass.states.get("media_player.trinnov_altitude_192_168_1_100")
    assert state
    assert state.state == MediaPlayerState.OFF

    power_status = hass.states.get("sensor.trinnov_altitude_192_168_1_100_power_status")
    assert power_status
    assert power_status.state == "off"


async def test_media_player_volume_up(
    hass: HomeAssistant, mock_config_entry, mock_setup_entry
):
    """Test volume up."""
    mock_config_entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    mock_device = mock_setup_entry.return_value

    await hass.services.async_call(
        "media_player",
        SERVICE_VOLUME_UP,
        {
            ATTR_ENTITY_ID: "media_player.trinnov_altitude_192_168_1_100",
        },
        blocking=True,
    )

    mock_device.volume_up.assert_called_once()


async def test_media_player_volume_down(
    hass: HomeAssistant, mock_config_entry, mock_setup_entry
):
    """Test volume down."""
    mock_config_entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    mock_device = mock_setup_entry.return_value

    await hass.services.async_call(
        "media_player",
        SERVICE_VOLUME_DOWN,
        {
            ATTR_ENTITY_ID: "media_player.trinnov_altitude_192_168_1_100",
        },
        blocking=True,
    )

    mock_device.volume_down.assert_called_once()


async def test_media_player_set_volume_maps_ha_level_to_db(
    hass: HomeAssistant, mock_config_entry, mock_setup_entry
):
    """Test setting media player volume maps HA level to Trinnov dB."""
    mock_config_entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    mock_device = mock_setup_entry.return_value

    await hass.services.async_call(
        "media_player",
        SERVICE_VOLUME_SET,
        {
            ATTR_ENTITY_ID: "media_player.trinnov_altitude_192_168_1_100",
            ATTR_MEDIA_VOLUME_LEVEL: 0.8541666667,
        },
        blocking=True,
    )

    mock_device.volume_set.assert_called_once_with(-17.5)


async def test_media_player_volume_level_none_when_db_missing(
    hass: HomeAssistant, mock_config_entry, mock_setup_entry
):
    """Volume level should be None when the device has no dB reading."""
    mock_device = mock_setup_entry.return_value
    mock_device.state.volume = None

    mock_config_entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    state = hass.states.get("media_player.trinnov_altitude_192_168_1_100")
    assert state
    assert state.attributes.get(ATTR_MEDIA_VOLUME_LEVEL) is None


async def test_media_player_mute(
    hass: HomeAssistant, mock_config_entry, mock_setup_entry
):
    """Test muting volume."""
    mock_config_entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    mock_device = mock_setup_entry.return_value

    # Mute
    await hass.services.async_call(
        "media_player",
        SERVICE_VOLUME_MUTE,
        {
            ATTR_ENTITY_ID: "media_player.trinnov_altitude_192_168_1_100",
            ATTR_MEDIA_VOLUME_MUTED: True,
        },
        blocking=True,
    )

    mock_device.mute_set.assert_called_once_with(True)
    mock_device.mute_set.reset_mock()

    # Unmute
    await hass.services.async_call(
        "media_player",
        SERVICE_VOLUME_MUTE,
        {
            ATTR_ENTITY_ID: "media_player.trinnov_altitude_192_168_1_100",
            ATTR_MEDIA_VOLUME_MUTED: False,
        },
        blocking=True,
    )

    mock_device.mute_set.assert_called_once_with(False)


async def test_media_player_select_source(
    hass: HomeAssistant, mock_config_entry, mock_setup_entry
):
    """Test selecting source."""
    mock_config_entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    mock_device = mock_setup_entry.return_value

    await hass.services.async_call(
        "media_player",
        SERVICE_SELECT_SOURCE,
        {
            ATTR_ENTITY_ID: "media_player.trinnov_altitude_192_168_1_100",
            ATTR_INPUT_SOURCE: "Apple TV",
        },
        blocking=True,
    )

    mock_device.source_set.assert_called_once_with(1)


async def test_media_player_available_when_offline_with_mac(
    hass: HomeAssistant,
    mock_config_entry,
    mock_trinnov_device_offline,
    mock_setup_entry,
):
    """Test media player is available when offline if MAC address is configured."""
    mock_device = mock_trinnov_device_offline
    mock_device.power_on_available = lambda: True
    mock_setup_entry.return_value = mock_device

    mock_config_entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    state = hass.states.get("media_player.trinnov_altitude_192_168_1_100")
    assert state
    # Should be available even when offline because power_on_available returns True
    assert state.state == "unknown"


async def test_published_source_attributes_follow_device_feedback(
    hass, mock_config_entry, mock_setup_entry
):
    """Source readback and catalog changes reach HA's actual entity state."""
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    device = mock_setup_entry.return_value
    device.state.source = "Apple TV"
    device.state.sources = {1: "Apple TV", 4: "Console"}
    publish = device.register_adapter_callback.call_args[0][1]
    publish(device.snapshot, [], [])
    await hass.async_block_till_done()
    state = hass.states.get("media_player.trinnov_altitude_192_168_1_100")
    assert state is not None
    assert state.attributes[ATTR_INPUT_SOURCE] == "Apple TV"
    assert state.attributes[ATTR_INPUT_SOURCE_LIST] == ["Apple TV", "Console"]
