from __future__ import annotations

from dataclasses import dataclass

from homeassistant.components.sensor import (
    SensorDeviceClass, SensorEntity, SensorEntityDescription, SensorStateClass,
)
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfPower, UnitOfTemperature
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN

T, P = UnitOfTemperature.CELSIUS, UnitOfPower.WATT
DIAG = EntityCategory.DIAGNOSTIC


@dataclass(frozen=True, kw_only=True)
class Desc(SensorEntityDescription):
    key_res: str


def _t(key, name, res, **kw):
    return Desc(key=key, name=name, key_res=res, native_unit_of_measurement=T,
                device_class=SensorDeviceClass.TEMPERATURE,
                state_class=SensorStateClass.MEASUREMENT, suggested_display_precision=1, **kw)


def _k(key, name, res):
    return Desc(key=key, name=name, key_res=res, native_unit_of_measurement="K",
                suggested_display_precision=1, state_class=SensorStateClass.MEASUREMENT)


def _w(key, name, res, **kw):
    return Desc(key=key, name=name, key_res=res, native_unit_of_measurement=P,
                device_class=SensorDeviceClass.POWER, state_class=SensorStateClass.MEASUREMENT,
                suggested_display_precision=0, **kw)


SENSORS: tuple[Desc, ...] = (
    _t("advice_design", "Advies aanvoer bij ontwerptemp", "advice_supply_design"),
    _t("advice_foot", "Advies aanvoer bij voetpunt", "advice_supply_foot"),
    _t("current_design", "Huidige aanvoer bij ontwerptemp", "current_supply_design"),
    _t("current_foot", "Huidige aanvoer bij voetpunt", "current_supply_foot"),
    _t("measured_design", "Gemeten aanvoer bij ontwerptemp", "measured_supply_design", entity_category=DIAG),
    _t("measured_foot", "Gemeten aanvoer bij voetpunt", "measured_supply_foot", entity_category=DIAG),
    _t("balance_point", "Stookgrens", "balance_point"),
    _t("supply_floor", "Ondergrens aanvoer anti-pendel", "supply_floor"),
    _t("cycling_above", "Pendelen onvermijdelijk boven", "cycling_unavoidable_above"),
    _k("delta_design", "Verschil advies-huidig ontwerptemp", "delta_design"),
    _k("delta_foot", "Verschil advies-huidig voetpunt", "delta_foot"),
    Desc(key="heat_loss", name="Warmteverlies", key_res="heat_loss_w_per_k",
         native_unit_of_measurement="W/K", suggested_display_precision=0,
         state_class=SensorStateClass.MEASUREMENT),
    _w("design_demand", "Warmtevraag bij ontwerptemp", "heat_demand_design_w"),
    _w("min_modulation", "Minimale modulatie", "min_modulation_w"),
    _w("min_modulation_measured", "Minimale modulatie gemeten", "min_modulation_measured_w",
       entity_category=DIAG),
    Desc(key="pendel_ratio", name="Pendelaandeel", key_res="pendel_ratio",
         native_unit_of_measurement=PERCENTAGE, state_class=SensorStateClass.MEASUREMENT,
         suggested_display_precision=0),
    Desc(key="emitter_power", name="Afgiftevermogen bij dT30", key_res="emitter_power_at_dt30_w",
         native_unit_of_measurement=P, device_class=SensorDeviceClass.POWER,
         suggested_display_precision=0, entity_category=DIAG),
    Desc(key="cop", name="Gemeten COP", key_res="cop_measured",
         state_class=SensorStateClass.MEASUREMENT, suggested_display_precision=2),
    Desc(key="r2", name="Fitkwaliteit warmteverlies (R²)", key_res="r2_heat_loss",
         suggested_display_precision=3, entity_category=DIAG),
    Desc(key="status", name="Analysestatus", key_res="status", entity_category=DIAG),
)

STATUS_ATTRS = (
    "messages", "days_used", "days_total", "hours_read", "emitter_hours", "emitter_k",
    "emitter_exponent", "delta_t_per_kw", "heat_loss_method", "internal_gains_w",
    "room_temp_measured", "room_temp_used", "min_modulation_source", "min_modulation_measured_w",
    "supply_floor", "current_curve_source", "dewarmte_curve", "target_supply_design",
    "target_supply_foot", "r2_target_curve", "measured_supply_design", "measured_supply_foot",
    "r2_current_curve", "pendel_hours", "on_hours", "pendel_ratio", "pendel_per_band",
    "advice_mode", "analysis_from", "chart_from", "chart_days", "chart_run_hours",
    "missing_statistics", "last_run",
)


async def async_setup_entry(hass, entry, async_add_entities):
    coord = entry.runtime_data
    async_add_entities(StooklijnSensor(coord, entry, d) for d in SENSORS)


class StooklijnSensor(CoordinatorEntity, SensorEntity):
    _attr_has_entity_name = True
    _unrecorded_attributes = frozenset({
        "curve", "pendel_per_band", "per_band", "dewarmte_curve", "dewarmte"})

    def __init__(self, coord, entry, desc: Desc) -> None:
        super().__init__(coord)
        self.entity_description = desc
        self._attr_unique_id = f"{entry.entry_id}_{desc.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)}, name="DeWarmte Stooklijnanalyse",
            manufacturer="Home Assistant (berekend)")

    @property
    def native_value(self):
        return (self.coordinator.data or {}).get(self.entity_description.key_res)

    @property
    def extra_state_attributes(self):
        d = self.coordinator.data or {}
        k = self.entity_description.key
        if k == "status":
            return {a: d.get(a) for a in STATUS_ATTRS}
        if k == "advice_design":
            return {"curve": d.get("curve"), "advice_slope": d.get("advice_slope")}
        if k in ("current_design", "current_foot"):
            return {"bron": d.get("current_curve_source"), "dewarmte": d.get("dewarmte_curve")}
        if k == "min_modulation":
            return {"bron": d.get("min_modulation_source"),
                    "gemeten_w": d.get("min_modulation_measured_w")}
        if k == "pendel_ratio":
            return {"per_band": d.get("pendel_per_band"),
                    "pendel_hours": d.get("pendel_hours"), "on_hours": d.get("on_hours")}
        return None
