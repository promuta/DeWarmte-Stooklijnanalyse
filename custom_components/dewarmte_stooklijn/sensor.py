"""Sensoren: analyse-uitkomsten (bijgewerkt per berekening) en live dashboard-sensoren
(bijgewerkt bij elke wijziging van een bronsensor). Allemaal alleen-lezen."""
from __future__ import annotations

from dataclasses import dataclass

from homeassistant.components.sensor import (
    SensorDeviceClass, SensorEntity, SensorEntityDescription, SensorStateClass,
)
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfPower, UnitOfTemperature
from homeassistant.core import callback
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import live
from .entity import device_info

T, P = UnitOfTemperature.CELSIUS, UnitOfPower.WATT
DIAG = EntityCategory.DIAGNOSTIC
MEAS = SensorStateClass.MEASUREMENT


@dataclass(frozen=True, kw_only=True)
class Desc(SensorEntityDescription):
    key_res: str


def _t(key, name, res, **kw):
    return Desc(key=key, name=name, key_res=res, native_unit_of_measurement=T,
                device_class=SensorDeviceClass.TEMPERATURE, state_class=MEAS,
                suggested_display_precision=1, **kw)


def _k(key, name, res, **kw):
    return Desc(key=key, name=name, key_res=res, native_unit_of_measurement=T,
                suggested_display_precision=1, state_class=MEAS, **kw)


def _w(key, name, res, **kw):
    return Desc(key=key, name=name, key_res=res, native_unit_of_measurement=P,
                device_class=SensorDeviceClass.POWER, state_class=MEAS,
                suggested_display_precision=0, **kw)


# ---------------- analyse-sensoren ----------------
SENSORS: tuple[Desc, ...] = (
    _t("advice_design", "Advieslijn bij ontwerptemp", "advice_supply_design", entity_category=DIAG),
    _t("advice_foot", "Advieslijn bij voetpunt", "advice_supply_foot", entity_category=DIAG),
    _t("current_design", "Huidige aanvoer bij ontwerptemp", "current_supply_design"),
    _t("current_foot", "Huidige aanvoer bij voetpunt", "current_supply_foot"),
    _t("measured_design", "Gemeten aanvoer bij ontwerptemp", "measured_supply_design", entity_category=DIAG),
    _t("measured_foot", "Gemeten aanvoer bij voetpunt", "measured_supply_foot", entity_category=DIAG),
    _t("room_target", "Gewenste kamertemperatuur (berekening)", "room_temp_used"),
    _t("room_measured", "Gemeten kamertemperatuur (mediaan)", "room_temp_measured",
       entity_category=DIAG),
    _t("balance_point", "Stookgrens", "balance_point"),
    _t("supply_floor", "Ondergrens aanvoer anti-pendel", "supply_floor"),
    _t("cycling_above", "Pendelen onvermijdelijk boven", "cycling_unavoidable_above"),
    _k("delta_design", "Verschil advies-huidig ontwerptemp", "delta_design"),
    _k("delta_foot", "Verschil advies-huidig voetpunt", "delta_foot"),
    Desc(key="heat_loss", name="Warmteverlies", key_res="heat_loss_w_per_k",
         native_unit_of_measurement="W/K", suggested_display_precision=0, state_class=MEAS),
    _w("design_demand", "Warmtevraag bij ontwerptemp", "heat_demand_design_w"),
    _w("min_modulation", "Minimale modulatie", "min_modulation_w"),
    _w("min_modulation_measured", "Minimale modulatie gemeten", "min_modulation_measured_w",
       entity_category=DIAG),
    Desc(key="pendel_ratio", name="Pendelaandeel", key_res="pendel_ratio",
         native_unit_of_measurement=PERCENTAGE, state_class=MEAS, suggested_display_precision=0),
    Desc(key="runs_per_day", name="Aan-perioden per dag", key_res="runs_per_day",
         state_class=MEAS, suggested_display_precision=1, icon="mdi:restart"),
    Desc(key="run_length", name="Gemiddelde lengte aan-periode", key_res="avg_run_hours",
         native_unit_of_measurement="h", state_class=MEAS, suggested_display_precision=1,
         icon="mdi:timer-outline"),
    _w("heat_power_24h", "Gemiddeld geleverd vermogen 24 uur", "heat_power_24h_w"),
    _w("heat_demand_24h", "Warmtevraag huis 24 uur", "heat_demand_24h_w"),
    Desc(key="emitter_power", name="Afgiftevermogen bij dT30", key_res="emitter_power_at_dt30_w",
         native_unit_of_measurement=P, device_class=SensorDeviceClass.POWER,
         suggested_display_precision=0, entity_category=DIAG),
    Desc(key="cop", name="Gemeten COP", key_res="cop_measured", state_class=MEAS,
         suggested_display_precision=2),
    Desc(key="r2", name="Fitkwaliteit warmteverlies (R²)", key_res="r2_heat_loss",
         suggested_display_precision=3, entity_category=DIAG),
    Desc(key="status", name="Analysestatus", key_res="status", entity_category=DIAG),
)

# ---------------- live dashboard-sensoren ----------------
LIVE_SENSORS: tuple[Desc, ...] = (
    _t("outdoor_now", "Buitentemperatuur", "outdoor_now"),
    _t("room_now", "Binnentemperatuur", "room_now"),
    _t("supply_now", "Aanvoertemperatuur", "supply_now"),
    _t("return_now", "Retourtemperatuur", "return_now"),
    _k("delta_t_now", "Delta-T aanvoer-retour", "delta_t_now"),
    _w("heat_power_now", "Geleverd warmtevermogen", "heat_power_now"),
    _w("elec_power_now", "Opgenomen elektrisch vermogen", "elec_power_now"),
    Desc(key="cop_now", name="COP actueel", key_res="cop_now", state_class=MEAS,
         suggested_display_precision=2, icon="mdi:heat-pump-outline"),
    _t("curve_target_now", "Stooklijn-aanvoer nu", "curve_target_now"),
    _t("advice_target_now", "Advies-aanvoer nu", "advice_target_now"),
    _t("need_target_now", "Benodigde aanvoer nu", "need_target_now"),
    _k("supply_vs_curve_now", "Aanvoer t.o.v. stooklijn", "supply_vs_curve_now"),
    _k("room_vs_target_now", "Binnen t.o.v. gewenst", "room_vs_target_now"),
    _w("heat_demand_now", "Geschatte warmtevraag nu", "heat_demand_now"),
)

STATUS_ATTRS = (
    "messages", "days_used", "days_total", "hours_read", "emitter_hours", "emitter_k",
    "emitter_exponent", "delta_t_per_kw", "heat_loss_method", "internal_gains_w",
    "room_temp_measured", "room_temp_used", "room_temp_source", "min_modulation_source", "min_modulation_measured_w",
    "supply_floor", "current_curve_source", "dewarmte_curve", "target_supply_design",
    "target_supply_foot", "r2_target_curve", "measured_supply_design", "measured_supply_foot",
    "r2_current_curve", "pendel_hours", "on_hours", "pendel_ratio", "pendel_per_band",
    "advice_mode", "advice_range", "floor_upto", "floor_source", "n_source", "learn_hours",
    "measured_range", "s1_extrapolated", "data_since", "setting_text", "last_export", "recommended_curve", "defrost_hours", "design_temp", "foot_temp", "hp_model", "runs",
    "runs_per_day", "avg_run_hours", "heat_power_24h_w", "heat_demand_24h_w", "t_out_24h", "analysis_from", "chart_from", "chart_days", "chart_run_hours",
    "missing_statistics", "last_run",
)


async def async_setup_entry(hass, entry, async_add_entities):
    coord = entry.runtime_data
    ents: list[SensorEntity] = [StooklijnSensor(coord, entry, d) for d in SENSORS]
    ents += [LiveSensor(coord, entry, d) for d in LIVE_SENSORS]
    ents.append(SettingTextSensor(coord, entry))
    async_add_entities(ents)


class StooklijnSensor(CoordinatorEntity, SensorEntity):
    _attr_has_entity_name = True
    _unrecorded_attributes = frozenset({
        "curve", "pendel_per_band", "per_band", "dewarmte_curve", "dewarmte"})

    def __init__(self, coord, entry, desc: Desc) -> None:
        super().__init__(coord)
        self.entity_description = desc
        self._attr_unique_id = f"{entry.entry_id}_{desc.key}"
        self._attr_device_info = device_info(entry)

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
        if k == "room_target":
            return {"bron": d.get("room_temp_source"),
                    "gemeten": d.get("room_temp_measured")}
        if k == "min_modulation":
            return {"bron": d.get("min_modulation_source"),
                    "gemeten_w": d.get("min_modulation_measured_w"),
                    "pompmodel": d.get("hp_model")}
        if k == "pendel_ratio":
            return {"per_band": d.get("pendel_per_band"),
                    "pendel_hours": d.get("pendel_hours"), "on_hours": d.get("on_hours")}
        return None


class LiveSensor(CoordinatorEntity, SensorEntity):
    """Volgt de bronsensoren direct; geeft het dashboard vaste, eigen entity_id's."""
    _attr_has_entity_name = True

    def __init__(self, coord, entry, desc: Desc) -> None:
        super().__init__(coord)
        self.entity_description = desc
        self._attr_unique_id = f"{entry.entry_id}_{desc.key}"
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
    def native_value(self):
        c = self.coordinator
        return live.compute(c.live_values(), c.data, c.opts).get(self.entity_description.key_res)

class SettingTextSensor(CoordinatorEntity, SensorEntity):
    """'Stel in de DeWarmte-app in: S1 ... · S2 ...' met de punten als attributen."""
    _attr_has_entity_name = True
    _attr_name = "Stooklijnadvies"
    _attr_icon = "mdi:clipboard-text-outline"

    def __init__(self, coord, entry) -> None:
        super().__init__(coord)
        self._attr_unique_id = f"{entry.entry_id}_setting"
        self._attr_device_info = device_info(entry)

    @property
    def native_value(self):
        d = self.coordinator.data or {}
        return d.get("setting_text") or "Nog geen advies"

    @property
    def extra_state_attributes(self):
        rec = (self.coordinator.data or {}).get("recommended_curve") or {}
        out = {}
        for n in ("s1", "s2"):
            p = rec.get(n)
            if p:
                out[f"{n}_buiten"], out[f"{n}_aanvoer"] = p[0], p[1]
                out[f"{n}_reden"] = rec.get(f"{n}_reden")
        return out
