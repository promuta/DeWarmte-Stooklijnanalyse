from homeassistant.components.button import ButtonEntity
from homeassistant.helpers.device_registry import DeviceInfo

from .const import DOMAIN


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([RecalcButton(entry)])


class RecalcButton(ButtonEntity):
    _attr_has_entity_name = True
    _attr_name = "Herbereken"
    _attr_icon = "mdi:calculator-variant"

    def __init__(self, entry) -> None:
        self._entry = entry
        self._attr_unique_id = f"{entry.entry_id}_recalc"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)}, name="DeWarmte Stooklijnanalyse",
            manufacturer="Home Assistant (berekend)")

    async def async_press(self) -> None:
        await self._entry.runtime_data.async_request_refresh()
