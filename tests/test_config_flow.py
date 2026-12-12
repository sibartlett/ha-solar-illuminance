"""Tests for the Solar Illuminance config and options flows."""

from typing import Any

from homeassistant.config_entries import SOURCE_USER, ConfigFlowResult
from homeassistant.const import CONF_ENTITY_ID, CONF_NAME, CONF_SCAN_INTERVAL
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
import pytest

from custom_components.solar_illuminance.const import (
    CONF_FALLBACK,
    CONF_WEATHER_ADJUSTMENT,
    DOMAIN,
    WeatherAdjustment,
)

from .conftest import ENTITY_ID, WEATHER_ENTITY_ID, SetupEntry


def _suggested(result: ConfigFlowResult) -> dict[str, Any]:
    """Return the values a form suggests, by option."""
    return {
        str(key): key.description["suggested_value"]
        for key in result["data_schema"].schema
        if key.description
    }


@pytest.mark.usefixtures("noon")
async def test_user_flow(hass: HomeAssistant) -> None:
    """Test setting up a sensor from the UI."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "name"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_NAME: "Garden"}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "options"

    options = {
        CONF_SCAN_INTERVAL: 2.5,
        CONF_ENTITY_ID: WEATHER_ENTITY_ID,
        CONF_FALLBACK: 3,
        CONF_WEATHER_ADJUSTMENT: WeatherAdjustment.CONDITIONS_AND_CLOUD_COVERAGE,
    }
    result = await hass.config_entries.flow.async_configure(result["flow_id"], options)
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Garden"
    assert result["data"] == {}
    assert result["options"] == options
    assert hass.states.get("sensor.garden_illuminance") is not None


@pytest.mark.usefixtures("noon")
async def test_options_flow(hass: HomeAssistant, setup_entry: SetupEntry) -> None:
    """Test changing a sensor's options reloads it."""
    entry = await setup_entry(entity_id=WEATHER_ENTITY_ID, fallback=3)
    # Without weather data, the divider is used.
    assert hass.states.get(ENTITY_ID).state == "40778"

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "options"
    assert _suggested(result) == {
        CONF_SCAN_INTERVAL: 5,
        CONF_ENTITY_ID: WEATHER_ENTITY_ID,
        CONF_FALLBACK: 3,
        CONF_WEATHER_ADJUSTMENT: WeatherAdjustment.CONDITIONS_AND_CLOUD_COVERAGE,
    }

    options = {
        CONF_SCAN_INTERVAL: 1,
        CONF_WEATHER_ADJUSTMENT: WeatherAdjustment.CONDITIONS_ONLY,
    }
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], options
    )
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == options
    # Without a weather data source, the default divider is 1.
    assert hass.states.get(ENTITY_ID).state == "122334"


@pytest.mark.usefixtures("noon")
async def test_change_weather_adjustment(
    hass: HomeAssistant, setup_entry: SetupEntry
) -> None:
    """Switch to conditions only and back without changing the weather source."""
    hass.states.async_set(WEATHER_ENTITY_ID, "cloudy", {"cloud_coverage": 100})
    entry = await setup_entry(entity_id=WEATHER_ENTITY_ID)
    assert hass.states.get(ENTITY_ID).state == "12233"

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {**entry.options, CONF_WEATHER_ADJUSTMENT: WeatherAdjustment.CONDITIONS_ONLY},
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert hass.states.get(ENTITY_ID).state == "24467"

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert (
        _suggested(result)[CONF_WEATHER_ADJUSTMENT] == WeatherAdjustment.CONDITIONS_ONLY
    )

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            **entry.options,
            CONF_WEATHER_ADJUSTMENT: WeatherAdjustment.CONDITIONS_AND_CLOUD_COVERAGE,
        },
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert hass.states.get(ENTITY_ID).state == "12233"

    # Changing only the cloud coverage should trigger an immediate update again.
    hass.states.async_set(WEATHER_ENTITY_ID, "cloudy", {"cloud_coverage": 0})
    await hass.async_block_till_done()
    assert hass.states.get(ENTITY_ID).state == "24467"
