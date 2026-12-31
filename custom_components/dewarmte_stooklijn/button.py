from homeassistant.components.button import ButtonEntity
from homeassistant.const import EntityCategory

from .entity import device_info


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([RecalcButton(entry), ResetLearningButton(entry), ExportButton(entry)])


class RecalcButton(ButtonEntity):
    """Enige 'actie' van de integratie: opnieuw berekenen. Schrijft niets naar de warmtepomp."""
    _attr_has_entity_name = True
    _attr_name = "Herbereken"
    _attr_icon = "mdi:calculator-variant"

    def __init__(self, entry) -> None:
        self._entry = entry
        self._attr_unique_id = f"{entry.entry_id}_recalc"
        self._attr_device_info = device_info(entry)

    async def async_press(self) -> None:
        await self._entry.runtime_data.async_request_refresh()


class ResetLearningButton(ButtonEntity):
    """Wist geleerde data, bijv. na vervangen van radiatoren. Schrijft niets naar de warmtepomp."""
    _attr_has_entity_name = True
    _attr_name = "Reset leerdata"
    _attr_icon = "mdi:restore-alert"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, entry) -> None:
        self._entry = entry
        self._attr_unique_id = f"{entry.entry_id}_reset_learning"
        self._attr_device_info = device_info(entry)

    async def async_press(self) -> None:
        await self._entry.runtime_data.async_reset_learning()


class ExportButton(ButtonEntity):
    """Schrijft een export voor analyse. Alleen lezen; schrijft niets naar de warmtepomp."""
    _attr_has_entity_name = True
    _attr_name = "Exporteer data"
    _attr_icon = "mdi:file-export-outline"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, entry) -> None:
        self._entry = entry
        self._attr_unique_id = f"{entry.entry_id}_export"
        self._attr_device_info = device_info(entry)

    async def async_press(self) -> None:
        from .export import async_export
        coord = self._entry.runtime_data
        coord.last_export = await async_export(self.hass, coord)
        if coord.data is not None:
            coord.data["last_export"] = coord.last_export
            coord.async_update_listeners()
