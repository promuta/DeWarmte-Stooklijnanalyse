"""Image-entiteit met de stooklijngrafiek (SVG)."""
from __future__ import annotations

from homeassistant.components.image import ImageEntity
from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .chart import render_svg
from .const import CONF_DESIGN_TEMP, CONF_FOOT_TEMP, DOMAIN


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([StooklijnChart(entry.runtime_data, entry)])


class StooklijnChart(CoordinatorEntity, ImageEntity):
    _attr_has_entity_name = True
    _attr_name = "Stooklijngrafiek"
    _attr_content_type = "image/svg+xml"
    _attr_icon = "mdi:chart-line"

    def __init__(self, coord, entry) -> None:
        CoordinatorEntity.__init__(self, coord)
        ImageEntity.__init__(self, coord.hass)
        self._attr_unique_id = f"{entry.entry_id}_chart"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)}, name="DeWarmte Stooklijnanalyse",
            manufacturer="Home Assistant (berekend)")
        self._svg: bytes = b""
        self._render()

    def _render(self) -> None:
        o = self.coordinator.opts
        self._svg = render_svg(self.coordinator.data or {}, float(o[CONF_DESIGN_TEMP]),
                               float(o[CONF_FOOT_TEMP])).encode()
        self._attr_image_last_updated = dt_util.utcnow()

    @callback
    def _handle_coordinator_update(self) -> None:
        self._render()
        super()._handle_coordinator_update()

    async def async_image(self) -> bytes | None:
        return self._svg
