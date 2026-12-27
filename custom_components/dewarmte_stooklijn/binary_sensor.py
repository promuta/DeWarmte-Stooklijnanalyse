"""Binaire sensor 'Warmtepomp draait' op basis van het actuele elektrisch/warmtevermogen."""
from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.core import callback
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_MIN_RUN_ELEC, CONF_MIN_RUN_HEAT
from .entity import device_info


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([RunningSensor(entry.runtime_data, entry)])


class RunningSensor(CoordinatorEntity, BinarySensorEntity):
    _attr_has_entity_name = True
    _attr_name = "Warmtepomp draait"
    _attr_device_class = BinarySensorDeviceClass.RUNNING

    def __init__(self, coord, entry) -> None:
        super().__init__(coord)
        self._attr_unique_id = f"{entry.entry_id}_running"
        self._attr_device_info = device_info(entry)

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        ids = self.coordinator.source_entities()
        if ids:
            self.async_on_remove(async_track_state_change_event(self.hass, ids, self._changed))

    @callback
    def _changed(self, _event) -> None:
        self.async_write_ha_state()

    @property
    def is_on(self) -> bool | None:
        lv = self.coordinator.live_values()
        o = self.coordinator.opts
        if lv["elec_w"] is not None:
            return lv["elec_w"] >= float(o[CONF_MIN_RUN_ELEC])
        if lv["heat_w"] is not None:
            return lv["heat_w"] >= float(o[CONF_MIN_RUN_HEAT])
        return None
