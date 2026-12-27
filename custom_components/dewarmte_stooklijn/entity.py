"""Gedeelde apparaatinfo."""
from homeassistant.helpers.device_registry import DeviceInfo

from .const import DEVICE_NAME, DOMAIN, MANUFACTURER


def device_info(entry) -> DeviceInfo:
    return DeviceInfo(identifiers={(DOMAIN, entry.entry_id)}, name=DEVICE_NAME,
                      manufacturer=MANUFACTURER)
