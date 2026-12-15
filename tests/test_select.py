"""Test the Trinnov Altitude select platform."""

from unittest.mock import patch

import pytest
from homeassistant.components.select import ATTR_OPTION, SERVICE_SELECT_OPTION
from homeassistant.const import ATTR_ENTITY_ID, CONF_HOST, CONF_MAC
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from pytest_homeassistant_custom_component.common import MockConfigEntry
from trinnov_altitude.client import TrinnovAltitudeClient
from trinnov_altitude.mocks import MockTrinnovAltitudeServer

from custom_components.trinnov_altitude.const import CLIENT_ID, DOMAIN
from custom_components.trinnov_altitude.select import (
    TrinnovAltitudePresetSelect,
    TrinnovAltitudeSourceSelect,
    TrinnovAltitudeUpmixerSelect,
)


async def test_source_select(hass: HomeAssistant, mock_config_entry, mock_setup_entry):
    """Test source select entity is created with correct state."""
    mock_config_entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    # Test source select entity
    state = hass.states.get("select.trinnov_altitude_192_168_1_100_source")
    assert state
    assert state.state == "Kaleidescape"
    assert state.attributes.get("options") == ["Kaleidescape", "Apple TV", "Blu-ray"]

    data = hass.data[DOMAIN][mock_config_entry.entry_id]
    entity = TrinnovAltitudeSourceSelect(data.coordinator)
    assert entity.options == ["Kaleidescape", "Apple TV", "Blu-ray"]


async def test_preset_select(hass: HomeAssistant, mock_config_entry, mock_setup_entry):
    """Test preset select entity is created with correct state."""
    mock_config_entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    # Test preset select entity
    state = hass.states.get("select.trinnov_altitude_192_168_1_100_preset")
    assert state
    assert state.state == "Movies"
    assert state.attributes.get("options") == ["Built-in", "Movies", "Music"]

    data = hass.data[DOMAIN][mock_config_entry.entry_id]
    entity = TrinnovAltitudePresetSelect(data.coordinator)
    assert entity.options == ["Built-in", "Movies", "Music"]


async def test_source_select_option(
    hass: HomeAssistant, mock_config_entry, mock_setup_entry
):
    """Test selecting a source via select entity."""
    mock_config_entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    mock_device = mock_setup_entry.return_value

    # Select "Apple TV" source
    await hass.services.async_call(
        "select",
        SERVICE_SELECT_OPTION,
        {
            ATTR_ENTITY_ID: "select.trinnov_altitude_192_168_1_100_source",
            ATTR_OPTION: "Apple TV",
        },
        blocking=True,
    )

    mock_device.source_set.assert_called_once_with(1)


async def test_source_select_option_invalid(
    hass: HomeAssistant, mock_config_entry, mock_setup_entry
):
    """Test selecting an unknown source is rejected by select validation."""
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            "select",
            SERVICE_SELECT_OPTION,
            {
                ATTR_ENTITY_ID: "select.trinnov_altitude_192_168_1_100_source",
                ATTR_OPTION: "Not A Source",
            },
            blocking=True,
        )

    data = hass.data[DOMAIN][mock_config_entry.entry_id]
    entity = TrinnovAltitudeSourceSelect(data.coordinator)
    with pytest.raises(HomeAssistantError, match="Unknown source option"):
        await entity.async_select_option("Not A Source")


async def test_source_select_option_command_error(
    hass: HomeAssistant, mock_config_entry, mock_setup_entry
):
    """Protocol command failures should surface as service validation errors."""
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    mock_device = mock_setup_entry.return_value
    mock_device.source_set.side_effect = ValueError("boom")

    with pytest.raises(HomeAssistantError, match="boom"):
        await hass.services.async_call(
            "select",
            SERVICE_SELECT_OPTION,
            {
                ATTR_ENTITY_ID: "select.trinnov_altitude_192_168_1_100_source",
                ATTR_OPTION: "Apple TV",
            },
            blocking=True,
        )


async def test_preset_select_option(
    hass: HomeAssistant, mock_config_entry, mock_setup_entry
):
    """Test selecting a preset via select entity."""
    mock_config_entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    mock_device = mock_setup_entry.return_value

    # Select "Music" preset (ID 2)
    await hass.services.async_call(
        "select",
        SERVICE_SELECT_OPTION,
        {
            ATTR_ENTITY_ID: "select.trinnov_altitude_192_168_1_100_preset",
            ATTR_OPTION: "Music",
        },
        blocking=True,
    )

    mock_device.preset_set.assert_called_once_with(2)


async def test_preset_select_uses_safe_library_wire_flow(
    hass: HomeAssistant, socket_enabled
):
    """Preset select should send one load command and converge with readback."""
    server = MockTrinnovAltitudeServer(
        host="127.0.0.1",
        port=0,
        presets={0: "Built-in", 1: "Movies", 2: "Music"},
        current_preset_index=1,
        preset_readback_lag=2,
    )
    await server.start_server()

    config_entry = MockConfigEntry(
        domain=DOMAIN,
        title="Trinnov Altitude (127.0.0.1)",
        data={
            CONF_HOST: "127.0.0.1",
            CONF_MAC: "00:11:22:33:44:55",
            CLIENT_ID: "test_client",
        },
        unique_id="ABC123",
    )

    def client_factory(host: str, mac: str | None, client_id: str, **kwargs):
        return TrinnovAltitudeClient(
            **kwargs,
            host=host,
            port=server.port,
            mac=mac,
            client_id=client_id,
            auto_reconnect=False,
            connect_timeout=1.0,
            command_timeout=1.0,
            read_timeout=0.1,
            selector_convergence_timeout=1.0,
            selector_convergence_interval=0.0,
        )

    try:
        with patch(
            "custom_components.trinnov_altitude.TrinnovAltitudeClient",
            side_effect=client_factory,
        ):
            config_entry.add_to_hass(hass)
            assert await hass.config_entries.async_setup(config_entry.entry_id)
            await hass.async_block_till_done()

            await hass.services.async_call(
                "select",
                SERVICE_SELECT_OPTION,
                {
                    ATTR_ENTITY_ID: "select.trinnov_altitude_127_0_0_1_preset",
                    ATTR_OPTION: "Music",
                },
                blocking=True,
            )

            assert server.received_messages.count("loadp 2") == 1
            assert server.received_messages.count("get_current_preset") >= 3
    finally:
        await hass.config_entries.async_unload(config_entry.entry_id)
        await server.stop_server()


async def test_select_updates(hass: HomeAssistant, mock_config_entry, mock_setup_entry):
    """Test select entities update when device state changes."""
    mock_config_entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    mock_device = mock_setup_entry.return_value

    # Verify initial state
    state = hass.states.get("select.trinnov_altitude_192_168_1_100_source")
    assert state
    assert state.state == "Kaleidescape"

    # Simulate source change
    mock_device.state.source = "Blu-ray"

    # Trigger coordinator callback
    callback = mock_device.register_adapter_callback.call_args[0][1]
    callback(mock_device.snapshot, [], [])
    await hass.async_block_till_done()

    # Verify entity updated
    state = hass.states.get("select.trinnov_altitude_192_168_1_100_source")
    assert state
    assert state.state == "Blu-ray"


async def test_select_none_values(
    hass: HomeAssistant,
    mock_config_entry,
    mock_trinnov_device_offline,
    mock_setup_entry,
):
    """Test select entities handle None values correctly."""
    mock_setup_entry.return_value = mock_trinnov_device_offline

    mock_config_entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    # Source is None when device is offline
    state = hass.states.get("select.trinnov_altitude_192_168_1_100_source")
    assert state
    assert state.state == "unknown"

    # Preset is None when device is offline
    state = hass.states.get("select.trinnov_altitude_192_168_1_100_preset")
    assert state
    assert state.state == "unknown"


async def test_preset_select_built_in(
    hass: HomeAssistant, mock_config_entry, mock_setup_entry
):
    """Test selecting the built-in preset (ID 0)."""
    mock_config_entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    mock_device = mock_setup_entry.return_value

    # Select "Built-in" preset (ID 0)
    await hass.services.async_call(
        "select",
        SERVICE_SELECT_OPTION,
        {
            ATTR_ENTITY_ID: "select.trinnov_altitude_192_168_1_100_preset",
            ATTR_OPTION: "Built-in",
        },
        blocking=True,
    )

    mock_device.preset_set.assert_called_once_with(0)


async def test_upmixer_select(hass: HomeAssistant, mock_config_entry, mock_setup_entry):
    """Test upmixer select entity is created with correct state."""
    mock_config_entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    state = hass.states.get("select.trinnov_altitude_192_168_1_100_upmixer")
    assert state
    assert state.state == "auto"
    options = state.attributes.get("options", [])
    assert "auto" in options
    assert "native" in options
    assert "dolby" in options


async def test_upmixer_select_option_valid(
    hass: HomeAssistant, mock_config_entry, mock_setup_entry
):
    """Test selecting a valid upmixer delegates to the client."""
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    mock_device = mock_setup_entry.return_value

    await hass.services.async_call(
        "select",
        SERVICE_SELECT_OPTION,
        {
            ATTR_ENTITY_ID: "select.trinnov_altitude_192_168_1_100_upmixer",
            ATTR_OPTION: "dolby",
        },
        blocking=True,
    )

    mock_device.upmixer_set.assert_called_once()

    state = hass.states.get("select.trinnov_altitude_192_168_1_100_upmixer")
    assert state
    assert state.state == "auto"


async def test_source_select_uses_index_fallback_when_label_missing(
    hass: HomeAssistant, mock_config_entry, mock_setup_entry
):
    """Test source select degrades gracefully when source labels are unavailable."""
    mock_device = mock_setup_entry.return_value
    mock_device.state.source = None
    mock_device.state.sources = {}
    mock_device.state.current_source_index = 4

    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    state = hass.states.get("select.trinnov_altitude_192_168_1_100_source")
    assert state
    assert state.state == "Source 4"
    assert "Source 4" in state.attributes.get("options", [])

    await hass.services.async_call(
        "select",
        SERVICE_SELECT_OPTION,
        {
            ATTR_ENTITY_ID: "select.trinnov_altitude_192_168_1_100_source",
            ATTR_OPTION: "Source 4",
        },
        blocking=True,
    )

    mock_device.source_set.assert_called_once_with(4)


async def test_preset_select_uses_index_fallback_when_label_missing(
    hass: HomeAssistant, mock_config_entry, mock_setup_entry
):
    """Test preset select degrades gracefully when preset labels are unavailable."""
    mock_device = mock_setup_entry.return_value
    mock_device.state.preset = None
    mock_device.state.presets = {}
    mock_device.state.current_preset_index = 2

    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    state = hass.states.get("select.trinnov_altitude_192_168_1_100_preset")
    assert state
    assert state.state == "Preset 2"
    assert "Preset 2" in state.attributes.get("options", [])

    await hass.services.async_call(
        "select",
        SERVICE_SELECT_OPTION,
        {
            ATTR_ENTITY_ID: "select.trinnov_altitude_192_168_1_100_preset",
            ATTR_OPTION: "Preset 2",
        },
        blocking=True,
    )

    mock_device.preset_set.assert_called_once_with(2)


async def test_upmixer_select_preserves_unknown_current_value(
    hass: HomeAssistant, mock_config_entry, mock_setup_entry
):
    """Test upmixer select keeps unknown current tokens visible."""
    mock_device = mock_setup_entry.return_value
    mock_device.state.upmixer = "neural x"

    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    state = hass.states.get("select.trinnov_altitude_192_168_1_100_upmixer")
    assert state
    assert state.state == "neural x"
    assert "neural x" in state.attributes.get("options", [])


@pytest.mark.parametrize(
    ("configured", "expected"), [("auto", "auto"), (None, "unknown")]
)
async def test_upmixer_select_reports_configured_mode(
    hass: HomeAssistant, mock_config_entry, mock_setup_entry, configured, expected
):
    """Test the select reports only the configured mode, even when it is unknown."""
    mock_device = mock_setup_entry.return_value
    mock_device.state.upmixer = configured
    mock_device.state.active_upmixer = "Neural:X"

    mock_config_entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    state = hass.states.get("select.trinnov_altitude_192_168_1_100_upmixer")
    assert state
    assert state.state == expected
    assert "Neural:X" not in state.attributes["options"]


async def test_preset_select_option_invalid(
    hass: HomeAssistant, mock_config_entry, mock_setup_entry
):
    """Test selecting unknown preset is rejected by select validation."""
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            "select",
            SERVICE_SELECT_OPTION,
            {
                ATTR_ENTITY_ID: "select.trinnov_altitude_192_168_1_100_preset",
                ATTR_OPTION: "Not A Preset",
            },
            blocking=True,
        )

    data = hass.data[DOMAIN][mock_config_entry.entry_id]
    entity = TrinnovAltitudePresetSelect(data.coordinator)
    with pytest.raises(HomeAssistantError, match="Unknown preset option"):
        await entity.async_select_option("Not A Preset")


async def test_upmixer_select_option_invalid(
    hass: HomeAssistant, mock_config_entry, mock_setup_entry
):
    """Test selecting unknown upmixer is rejected by select validation."""
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            "select",
            SERVICE_SELECT_OPTION,
            {
                ATTR_ENTITY_ID: "select.trinnov_altitude_192_168_1_100_upmixer",
                ATTR_OPTION: "not_real",
            },
            blocking=True,
        )

    data = hass.data[DOMAIN][mock_config_entry.entry_id]
    entity = TrinnovAltitudeUpmixerSelect(data.coordinator)
    with pytest.raises(HomeAssistantError, match="Unknown upmixer option"):
        await entity.async_select_option("bad")
