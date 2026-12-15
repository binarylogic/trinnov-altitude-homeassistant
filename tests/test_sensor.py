"""Test the Trinnov Altitude sensor platform."""

from homeassistant.core import HomeAssistant
from trinnov_altitude.lifecycle import (
    ControlHealth,
    PowerState,
    SyncState,
    TransportState,
)


async def test_power_status_ready(
    hass: HomeAssistant, mock_config_entry, mock_setup_entry
):
    """Test power_status sensor shows 'ready' when connected and synced."""
    mock_config_entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    state = hass.states.get("sensor.trinnov_altitude_192_168_1_100_power_status")
    assert state
    assert state.state == "ready"


async def test_power_status_off(
    hass: HomeAssistant, mock_config_entry, mock_setup_entry
):
    """Test power_status sensor shows explicit off when runtime says off."""
    mock_device = mock_setup_entry.return_value
    mock_device.connected = False
    mock_device.runtime = mock_device.runtime.with_changes(
        transport=TransportState.DISCONNECTED,
        sync=SyncState.UNSYNCED,
        control=ControlHealth.UNAVAILABLE,
        power=PowerState.OFF,
    )

    mock_config_entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    state = hass.states.get("sensor.trinnov_altitude_192_168_1_100_power_status")
    assert state
    assert state.state == "off"


async def test_power_status_booting(
    hass: HomeAssistant, mock_config_entry, mock_setup_entry
):
    """Test power_status sensor shows waking while the processor is booting."""
    mock_device = mock_setup_entry.return_value
    mock_device.connected = True
    mock_device.state.synced = False
    mock_device.runtime = mock_device.runtime.with_changes(
        sync=SyncState.SYNCING,
        control=ControlHealth.CONNECTING,
        power=PowerState.WAKING,
    )

    mock_config_entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    state = hass.states.get("sensor.trinnov_altitude_192_168_1_100_power_status")
    assert state
    assert state.state == "waking"


async def test_power_status_transitions(
    hass: HomeAssistant, mock_config_entry, mock_setup_entry
):
    """Test power_status sensor transitions through states correctly."""
    mock_device = mock_setup_entry.return_value
    mock_device.connected = False
    mock_device.state.synced = False
    mock_device.runtime = mock_device.runtime.with_changes(
        transport=TransportState.DISCONNECTED,
        sync=SyncState.UNSYNCED,
        control=ControlHealth.UNAVAILABLE,
        power=PowerState.UNKNOWN,
    )

    mock_config_entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    # Initially disconnected without claiming power truth.
    state = hass.states.get("sensor.trinnov_altitude_192_168_1_100_power_status")
    assert state
    assert state.state == "unknown"

    # Simulate connection (but not synced yet)
    mock_device.connected = True
    mock_device.runtime = mock_device.runtime.with_changes(
        transport=TransportState.CONNECTED,
        sync=SyncState.SYNCING,
        control=ControlHealth.CONNECTING,
        power=PowerState.WAKING,
    )
    callback = mock_device.register_adapter_callback.call_args[0][1]
    callback(mock_device.snapshot, [], [])
    await hass.async_block_till_done()

    state = hass.states.get("sensor.trinnov_altitude_192_168_1_100_power_status")
    assert state
    assert state.state == "waking"

    # Simulate sync complete
    mock_device.state.synced = True
    mock_device.runtime = mock_device.runtime.with_changes(
        sync=SyncState.SYNCED,
        control=ControlHealth.AVAILABLE,
        power=PowerState.READY,
    )
    callback = mock_device.register_adapter_callback.call_args[0][1]
    callback(mock_device.snapshot, [], [])
    await hass.async_block_till_done()

    state = hass.states.get("sensor.trinnov_altitude_192_168_1_100_power_status")
    assert state
    assert state.state == "ready"


async def test_power_status_turn_off_converges_immediately(
    hass: HomeAssistant, mock_config_entry, mock_setup_entry
):
    """Test turn_off drives lifecycle state to off before disconnect arrives."""
    mock_config_entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    await hass.services.async_call(
        "media_player",
        "turn_off",
        {"entity_id": "media_player.trinnov_altitude_192_168_1_100"},
        blocking=True,
    )

    state = hass.states.get("sensor.trinnov_altitude_192_168_1_100_power_status")
    assert state
    assert state.state == "off"

    state = hass.states.get("sensor.trinnov_altitude_192_168_1_100_upmixer")
    assert state
    assert state.state == "unknown"


async def test_sensors(hass: HomeAssistant, mock_config_entry, mock_setup_entry):
    """Test sensor entities are created with correct state."""
    mock_config_entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    # Test audiosync sensor
    state = hass.states.get("sensor.trinnov_altitude_192_168_1_100_audiosync")
    assert state
    assert state.state == "Master"

    # Test decoder sensor
    state = hass.states.get("sensor.trinnov_altitude_192_168_1_100_decoder")
    assert state
    assert state.state == "Dolby Atmos"

    # Test preset sensor
    state = hass.states.get("sensor.trinnov_altitude_192_168_1_100_preset")
    assert state
    assert state.state == "Movies"

    # Test source sensor
    state = hass.states.get("sensor.trinnov_altitude_192_168_1_100_source")
    assert state
    assert state.state == "Kaleidescape"

    # Test source_format sensor
    state = hass.states.get("sensor.trinnov_altitude_192_168_1_100_source_format")
    assert state
    assert state.state == "Dolby TrueHD 7.1"

    # Test upmixer sensor
    state = hass.states.get("sensor.trinnov_altitude_192_168_1_100_upmixer")
    assert state
    assert state.state == "none"

    # Test volume sensor
    state = hass.states.get("sensor.trinnov_altitude_192_168_1_100_volume")
    assert state
    assert state.state == "-40.0"

    # Diagnostic sensors
    state = hass.states.get("sensor.trinnov_altitude_192_168_1_100_connection_status")
    assert state
    assert state.state == "connected"

    state = hass.states.get("sensor.trinnov_altitude_192_168_1_100_sync_status")
    assert state
    assert state.state == "synced"

    state = hass.states.get("sensor.trinnov_altitude_192_168_1_100_control_health")
    assert state
    assert state.state == "available"

    state = hass.states.get("sensor.trinnov_altitude_192_168_1_100_version")
    assert state
    assert state.state == "4.2.9"

    state = hass.states.get("sensor.trinnov_altitude_192_168_1_100_device_id")
    assert state
    assert state.state == "ABC123"


async def test_sensor_updates(hass: HomeAssistant, mock_config_entry, mock_setup_entry):
    """Test sensor entities update when device state changes."""
    mock_config_entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    mock_device = mock_setup_entry.return_value

    # Simulate device state change
    mock_device.state.source = "Apple TV"
    mock_device.state.volume = -35.5

    # Trigger coordinator callback
    callback = mock_device.register_adapter_callback.call_args[0][1]
    callback(mock_device.snapshot, [], [])
    await hass.async_block_till_done()

    # Verify sensor updated
    state = hass.states.get("sensor.trinnov_altitude_192_168_1_100_source")
    assert state
    assert state.state == "Apple TV"

    state = hass.states.get("sensor.trinnov_altitude_192_168_1_100_volume")
    assert state
    assert state.state == "-35.5"


async def test_sensor_none_values(
    hass: HomeAssistant,
    mock_config_entry,
    mock_trinnov_device_offline,
    mock_setup_entry,
):
    """Test sensors handle None values correctly."""
    # Override mock to return offline device
    mock_setup_entry.return_value = mock_trinnov_device_offline

    mock_config_entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    # Sensors with None values should show as 'unknown'
    state = hass.states.get("sensor.trinnov_altitude_192_168_1_100_source")
    assert state
    assert state.state == "unknown"

    state = hass.states.get("sensor.trinnov_altitude_192_168_1_100_volume")
    assert state
    assert state.state == "unknown"


async def test_sensor_uses_source_index_fallback_when_label_missing(
    hass: HomeAssistant, mock_config_entry, mock_setup_entry
):
    """Test source sensor falls back to index when source labels are missing."""
    mock_device = mock_setup_entry.return_value
    mock_device.state.source = None
    mock_device.state.sources = {}
    mock_device.state.current_source_index = 2

    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    state = hass.states.get("sensor.trinnov_altitude_192_168_1_100_source")
    assert state
    assert state.state == "Source 2"


async def test_sensor_uses_preset_index_fallback_when_label_missing(
    hass: HomeAssistant, mock_config_entry, mock_setup_entry
):
    """Test preset sensor falls back to index when preset labels are missing."""
    mock_device = mock_setup_entry.return_value
    mock_device.state.preset = None
    mock_device.state.presets = {}
    mock_device.state.current_preset_index = 1

    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    state = hass.states.get("sensor.trinnov_altitude_192_168_1_100_preset")
    assert state
    assert state.state == "Preset 1"


async def test_sensor_upmixer_tracks_decoder_updates(
    hass: HomeAssistant, mock_config_entry, mock_setup_entry
):
    """Test decoder updates change the sensor while the configured mode stays fixed."""
    mock_device = mock_setup_entry.return_value
    mock_device.state.active_upmixer = None

    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    sensor_id = "sensor.trinnov_altitude_192_168_1_100_upmixer"
    select_id = "select.trinnov_altitude_192_168_1_100_upmixer"
    state = hass.states.get(sensor_id)
    assert state
    assert state.state == "unknown"

    callback = mock_device.register_adapter_callback.call_args[0][1]
    for active_upmixer in ("Neural:X", "Dolby Surround", "none"):
        mock_device.state.active_upmixer = active_upmixer
        callback(mock_device.snapshot, [], [])
        await hass.async_block_till_done()

        state = hass.states.get(sensor_id)
        assert state
        assert state.state == active_upmixer
        state = hass.states.get(select_id)
        assert state
        assert state.state == "auto"
