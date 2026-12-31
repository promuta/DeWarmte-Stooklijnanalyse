"""Haalt uurstatistieken uit de recorder, leest de DeWarmte-stooklijn en voert de analyse uit.
Levert daarnaast actuele (live) waarden van de bronsensoren voor de dashboard-sensoren."""
from __future__ import annotations

from datetime import datetime, timedelta
import logging
import time

from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.statistics import statistics_during_period
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from . import models
from homeassistant.helpers.storage import Store

from . import learn
from .advice_text import log_text, setting_text
from .analysis import Config, HourSample, analyse, line_at
from .const import *  # noqa: F403
from .discovery import resolve_curve

_LOGGER = logging.getLogger(__name__)

FIXED_WORDS = ("fixed", "vast", "constant")
LIVE_SOURCES = (CONF_OUTDOOR, CONF_ROOM, CONF_SUPPLY, CONF_RETURN, CONF_HEAT_POWER, CONF_ELEC_POWER)


def _ts(v) -> float:
    return v.timestamp() if isinstance(v, datetime) else float(v)


def _opt(v) -> float | None:
    """0 of leeg = niet ingesteld."""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f or None


class StooklijnCoordinator(DataUpdateCoordinator[dict]):
    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.entry = entry
        self.opts = {**DEFAULTS, **entry.data, **entry.options}
        self._tracked: frozenset[str] = frozenset()
        self._unsub = None
        super().__init__(
            hass, _LOGGER, config_entry=entry, name=DOMAIN,
            update_interval=timedelta(hours=int(float(self.opts[CONF_INTERVAL]))),
        )
        entry.async_on_unload(self._stop_tracking)
        self._store = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}.learn")
        self._learn: dict | None = None

    # ---------------- live waarden (dashboard) ----------------
    def source_entities(self) -> list[str]:
        return [self.opts[k] for k in LIVE_SOURCES if self.opts.get(k)]

    def _state_float(self, entity_id: str | None, table: dict | None = None) -> float | None:
        st = self.hass.states.get(entity_id) if entity_id else None
        if st is None:
            return None
        try:
            v = float(st.state)
        except (TypeError, ValueError):
            return None
        if table is not None:
            v *= table.get(st.attributes.get("unit_of_measurement"), 1.0)
        return v

    def live_values(self) -> dict:
        o = self.opts
        return {
            "outdoor": self._state_float(o.get(CONF_OUTDOOR)),
            "room": self._state_float(o.get(CONF_ROOM)),
            "supply": self._state_float(o.get(CONF_SUPPLY)),
            "return": self._state_float(o.get(CONF_RETURN)),
            "heat_w": self._state_float(o.get(CONF_HEAT_POWER), POWER_FACTOR),
            "elec_w": self._state_float(o.get(CONF_ELEC_POWER), POWER_FACTOR),
        }

    # ---------------- stooklijn volgen ----------------
    @callback
    def _stop_tracking(self) -> None:
        if self._unsub:
            self._unsub()
            self._unsub = None
        self._tracked = frozenset()

    @callback
    def _track(self, entity_ids: list[str]) -> None:
        wanted = frozenset(entity_ids)
        if wanted == self._tracked:
            return
        self._stop_tracking()
        if wanted:
            self._unsub = async_track_state_change_event(self.hass, list(wanted), self._curve_changed)
        self._tracked = wanted

    @callback
    def _curve_changed(self, event: Event) -> None:
        old, new = event.data.get("old_state"), event.data.get("new_state")
        if old is not None and new is not None and old.state == new.state:
            return
        _LOGGER.info("DeWarmte-stooklijn gewijzigd (%s), herberekenen", event.data.get("entity_id"))
        self.hass.async_create_task(self.async_request_refresh())

    def _current_line(self, design: float, foot: float) -> tuple:
        """-> (aanvoer ontwerptemp, aanvoer voetpunt, bron, info)"""
        mapping, source = resolve_curve(self.hass, self.opts)
        self._track(list(mapping.values()))
        info = {"mapping": mapping or None, "mapping_bron": source or None}
        if not all(k in mapping for k in CURVE_REQUIRED):
            return None, None, None, info
        s1 = (self._state_float(mapping[CONF_CURVE_S1_OUT]), self._state_float(mapping[CONF_CURVE_S1_SUP]))
        s2 = (self._state_float(mapping[CONF_CURVE_S2_OUT]), self._state_float(mapping[CONF_CURVE_S2_SUP]))
        fixed = self._state_float(mapping.get(CONF_CURVE_FIXED))
        mode = None
        if mapping.get(CONF_CURVE_MODE):
            st = self.hass.states.get(mapping[CONF_CURVE_MODE])
            if st and st.state not in ("unknown", "unavailable"):
                mode = st.state
        info.update({"s1": s1, "s2": s2, "vast": fixed, "modus": mode})
        if mode and fixed and any(w in mode.lower() for w in FIXED_WORDS):
            return fixed, fixed, "DeWarmte vaste aanvoer", info
        if None in s1 or None in s2 or s1[0] == s2[0]:
            _LOGGER.warning("DeWarmte-stooklijn niet bruikbaar: S1=%s S2=%s", s1, s2)
            return None, None, None, info
        # DeWarmte volgt de lijn tussen S1 en S2 en houdt daarbuiten de aanvoer vast.
        lo_t, hi_t = sorted((s1[0], s2[0]))
        clamp_t = lambda t: min(hi_t, max(lo_t, t))
        return (line_at(s1, s2, clamp_t(design)), line_at(s1, s2, clamp_t(foot)),
                "DeWarmte-stooklijn (S1/S2)", info)

    # ---------------- update ----------------
    def _factor(self, entity_id: str | None, table: dict) -> float:
        if not entity_id:
            return 1.0
        st = self.hass.states.get(entity_id)
        unit = st.attributes.get("unit_of_measurement") if st else None
        if unit not in table:
            _LOGGER.warning("%s: onbekende eenheid %s, basiseenheid aangenomen", entity_id, unit)
        return table.get(unit, 1.0)

    def _chart_start(self, end: datetime) -> datetime:
        days = int(float(self.opts.get(CONF_CHART_DAYS) or 0))
        if days > 0:
            return end - timedelta(days=days)
        now = dt_util.now()  # huidig stookseizoen vanaf 1 september (lokale tijd)
        year = now.year if now.month >= 9 else now.year - 1
        return dt_util.as_utc(now.replace(year=year, month=9, day=1, hour=0, minute=0,
                                          second=0, microsecond=0))

    # ---------------- leerdata ----------------
    async def _load_learn(self) -> dict:
        if self._learn is None:
            self._learn = await self._store.async_load() or {"since": None, "obs": {}}
        return self._learn

    async def async_reset_learning(self) -> None:
        """Wis geleerde waarnemingen; analyse gebruikt daarna alleen data vanaf nu."""
        self._learn = {"since": dt_util.utcnow().timestamp(), "obs": {}}
        await self._store.async_save(self._learn)
        _LOGGER.warning("Stooklijnanalyse: leerdata gewist, analyse gebruikt alleen data vanaf nu")
        await self.async_request_refresh()

    async def _update_observations(self, end, curve_info=None) -> list[tuple]:
        """5-minutenstatistieken (laatste 10 dagen) samenvatten per uur en blijvend bewaren."""
        o = self.opts
        learn_data = await self._load_learn()
        ids = {k: o.get(k) for k in (CONF_OUTDOOR, CONF_ROOM, CONF_SUPPLY, CONF_ELEC_POWER,
                                     CONF_RETURN, CONF_HEAT_POWER, CONF_TARGET)}
        store = learn_data.setdefault("obs", {})
        if ids[CONF_ELEC_POWER] and ids[CONF_OUTDOOR]:
            begin = end - timedelta(days=10)
            if learn_data.get("since"):
                begin = max(begin, dt_util.utc_from_timestamp(learn_data["since"]))
            want = {v for v in ids.values() if v}
            try:
                st = await get_instance(self.hass).async_add_executor_job(
                    statistics_during_period, self.hass, begin, end, want, "5minute", None,
                    {"mean"})
            except Exception as err:  # noqa: BLE001
                _LOGGER.warning("5-minutenstatistieken niet beschikbaar: %s", err)
                st = {}
            fe = self._factor(ids[CONF_ELEC_POWER], POWER_FACTOR)
            fh = self._factor(ids[CONF_HEAT_POWER], POWER_FACTOR) if ids[CONF_HEAT_POWER] else 1.0
            cols: dict[float, dict] = {}
            for key, eid in ids.items():
                for row in st.get(eid, []) if eid else []:
                    if row.get("mean") is not None:
                        cols.setdefault(_ts(row["start"]), {})[key] = row["mean"]
            rows = [(ts, c.get(CONF_OUTDOOR), c.get(CONF_ROOM), c.get(CONF_SUPPLY),
                     None if c.get(CONF_ELEC_POWER) is None else c[CONF_ELEC_POWER] * fe,
                     c.get(CONF_RETURN),
                     None if c.get(CONF_HEAT_POWER) is None else c[CONF_HEAT_POWER] * fh,
                     c.get(CONF_TARGET))
                    for ts, c in cols.items()]
            new_obs = learn.hourly_obs(rows, float(o[CONF_MIN_RUN_ELEC]))
            # Andere bronsensor (bijv. andere buitenvoeler): oude waarnemingen passen niet meer.
            # Wissen en opnieuw opbouwen uit de 5-minutendata van de laatste 10 dagen.
            fp = "|".join(f"{k}={ids[k] or ''}" for k in sorted(ids))
            if learn_data.get("sources") != fp:
                if store and learn_data.get("sources"):
                    _LOGGER.warning("Stooklijnanalyse: bronsensoren gewijzigd; leerdata opnieuw opgebouwd")
                store.clear()
                learn_data["sources"] = fp
            from .live import _piecewise
            cur_pts = {k: (curve_info or {}).get(k) for k in ("s1", "s2")}
            for ob in new_obs[:-1]:  # laatste uur kan onvolledig zijn
                ob = list(ob)
                key = str(int(ob[0]))
                old = store.get(key)
                if ob[7] is None:
                    # stooklijn die bij dit uur hoort: eerder vastgelegd, anders de huidige, maar
                    # alleen voor recente uren (< 7 uur; de analyse draait elke 6 uur en direct na een
                    # stooklijnwijziging). Ouder en onbekend: leeg laten, dan wordt niets weggefilterd.
                    prev = old[7] if old and len(old) > 7 else None
                    recent = ob[0] >= end.timestamp() - 7 * 3600
                    now = _piecewise(cur_pts, ob[1]) if all(cur_pts.values()) and recent else None
                    ob[7] = prev if prev is not None else (None if old else now)
                store[key] = ob
            cutoff = end.timestamp() - 400 * 86400
            for k in [k for k in store if int(k) < cutoff]:
                del store[k]
            await self._store.async_save(learn_data)
        return [tuple(v) for _, v in sorted(store.items(), key=lambda kv: int(kv[0]))]

    def _curve_limits(self, curve_info: dict) -> dict:
        """Stapgrootte en grenzen van de DeWarmte-stooklijnentiteiten (attributen step/min/max)."""
        mapping = (curve_info or {}).get("mapping") or {}

        def attr(key, name):
            eid = mapping.get(key)
            st = self.hass.states.get(eid) if eid else None
            try:
                return float(st.attributes.get(name)) if st else None
            except (TypeError, ValueError):
                return None

        return {"out_step": attr(CONF_CURVE_S2_OUT, "step"), "sup_step": attr(CONF_CURVE_S2_SUP, "step"),
                "s1_out_min": attr(CONF_CURVE_S1_OUT, "min"), "s2_out_max": attr(CONF_CURVE_S2_OUT, "max")}

    async def _async_update_data(self) -> dict:
        o = self.opts
        t0 = time.monotonic()
        end = dt_util.utcnow().replace(minute=0, second=0, microsecond=0)
        start = end - timedelta(days=int(float(o[CONF_DAYS])))
        since = (await self._load_learn()).get("since")
        since_dt = dt_util.utc_from_timestamp(since) if since else None
        if since_dt:
            start = max(start, since_dt)
        chart_start = self._chart_start(end)
        if since_dt:
            chart_start = max(chart_start, since_dt)
        fetch_start = min(start, chart_start)

        mean_ids = {o.get(k) for k in (CONF_OUTDOOR, CONF_ROOM, CONF_SUPPLY, CONF_RETURN,
                                       CONF_TARGET, CONF_HEAT_POWER, CONF_ELEC_POWER)} - {None, ""}
        sum_ids = {o.get(k) for k in (CONF_HEAT_ENERGY, CONF_ELEC_ENERGY)} - {None, ""}
        try:
            stats = await get_instance(self.hass).async_add_executor_job(
                statistics_during_period, self.hass, fetch_start, end, mean_ids | sum_ids,
                "hour", None, {"mean", "min", "max", "sum"},
            )
        except Exception as err:  # noqa: BLE001
            raise UpdateFailed(f"Recorder-statistieken ophalen mislukt: {err}") from err
        t_read = time.monotonic() - t0

        missing = sorted(i for i in mean_ids | sum_ids if not stats.get(i))
        hours: dict[float, HourSample] = {}

        def get(ts: float) -> HourSample:
            if ts not in hours:
                hours[ts] = HourSample(
                    day=dt_util.as_local(dt_util.utc_from_timestamp(ts)).date().isoformat())
            return hours[ts]

        def put_mean(key, attr, factor=1.0, min_attr=None, max_attr=None):
            eid = o.get(key)
            for row in stats.get(eid, []) if eid else []:
                if row.get("mean") is None:
                    continue
                s = get(_ts(row["start"]))
                setattr(s, attr, row["mean"] * factor)
                if min_attr and row.get("min") is not None:
                    setattr(s, min_attr, row["min"] * factor)
                if max_attr and row.get("max") is not None:
                    setattr(s, max_attr, row["max"] * factor)

        def put_sum(key, attr, factor):
            eid = o.get(key)
            rows = sorted(stats.get(eid, []) if eid else [], key=lambda r: _ts(r["start"]))
            prev = None
            for row in rows:
                cur = row.get("sum")
                if cur is not None and prev is not None and cur >= prev:
                    s = get(_ts(row["start"]))
                    if getattr(s, attr) is None:
                        setattr(s, attr, (cur - prev) * factor)
                prev = cur

        put_mean(CONF_OUTDOOR, "t_out")
        put_mean(CONF_ROOM, "t_room")
        put_mean(CONF_SUPPLY, "supply")
        put_mean(CONF_RETURN, "ret")
        put_mean(CONF_TARGET, "target")
        put_mean(CONF_HEAT_POWER, "p_heat",
                 self._factor(o.get(CONF_HEAT_POWER), POWER_FACTOR), "p_heat_min")
        put_mean(CONF_ELEC_POWER, "p_elec",
                 self._factor(o.get(CONF_ELEC_POWER), POWER_FACTOR), "p_elec_min", "p_elec_max")
        put_sum(CONF_HEAT_ENERGY, "p_heat", self._factor(o.get(CONF_HEAT_ENERGY), ENERGY_FACTOR))
        put_sum(CONF_ELEC_ENERGY, "p_elec", self._factor(o.get(CONF_ELEC_ENERGY), ENERGY_FACTOR))

        min_heat = float(o[CONF_MIN_RUN_HEAT])
        min_elec = float(o[CONF_MIN_RUN_ELEC])
        for s in hours.values():
            if s.p_heat_min is None and s.p_elec_min is not None:
                s.p_heat_min = min_heat if s.p_elec_min >= min_elec else 0.0

        design, foot = float(o[CONF_DESIGN_TEMP]), float(o[CONF_FOOT_TEMP])
        cur_d, cur_f, cur_src, curve_info = self._current_line(design, foot)
        hp_model = models.resolve(o.get(CONF_HP_MODEL, "auto"),
                                  (curve_info.get("mapping") or {}).values())
        mode = o.get(CONF_ADVICE_MODE)
        cfg = Config(
            target_room_temp=_opt(o[CONF_TARGET_ROOM]),
            emitter_exponent=_opt(o[CONF_EMITTER_N]) or EMITTERS.get(o[CONF_EMITTER], 1.3),
            margin=float(o[CONF_MARGIN]),
            min_running_power=min_heat,
            min_running_elec=min_elec,
            design_temp=design,
            foot_temp=foot,
            min_days=int(float(o[CONF_MIN_DAYS])),
            min_day_hours=int(float(o[CONF_MIN_DAY_HOURS])),
            max_day_temp=float(o[CONF_MAX_DAY_TEMP]),
            min_emitter_hours=int(float(o[CONF_MIN_EMITTER_HOURS])),
            min_supply=float(o[CONF_MIN_SUPPLY]),
            max_supply=float(o[CONF_MAX_SUPPLY]),
            exclude_supply_above=_opt(o[CONF_EXCLUDE_ABOVE]),
            min_modulation=_opt(o[CONF_MIN_MODULATION]),
            model_min_modulation=models.MIN_MODULATION.get(hp_model),
            model_name=hp_model,
            modulation_percentile=float(o[CONF_MOD_PERCENTILE]),
            current_design_set=cur_d,
            current_foot_set=cur_f,
            current_set_source=cur_src or "",
            pendel_dt=float(o[CONF_PENDEL_DT]),
            advice_mode=mode if mode in ADVICE_MODES else "efficient",
        )
        a_ts, c_ts = start.timestamp(), chart_start.timestamp()
        keys = sorted(hours)
        ana = [hours[k] for k in keys if k >= a_ts]
        chart = [hours[k] for k in keys if k >= c_ts]
        t1 = time.monotonic()
        result = await self.hass.async_add_executor_job(analyse, ana, cfg, chart)
        cfg.curve_limits = self._curve_limits(curve_info)
        obs = await self._update_observations(end, curve_info)
        result = await self.hass.async_add_executor_job(learn.refine, result, cfg, ana, obs)
        result["data_since"] = (dt_util.as_local(since_dt).isoformat(timespec="minutes")
                               if since_dt else None)
        t_calc = time.monotonic() - t1
        result["hours_read"] = len(hours)
        result["missing_statistics"] = missing
        result["dewarmte_curve"] = curve_info
        if cur_src is None:
            result["messages"].append(
                "DeWarmte-stooklijn niet gevonden of niet leesbaar; huidige lijn wordt geschat. "
                "Controleer de stooklijn-entiteiten onder Configureren.")
        if missing:
            result["messages"].append(
                "Geen statistieken voor: " + ", ".join(missing)
                + " (state_class ontbreekt of sensor is nieuw).")
        result["last_run"] = dt_util.now().isoformat(timespec="seconds")
        try:
            from homeassistant.helpers import entity_registry as er
            ent = er.async_get(self.hass).async_get(o.get(CONF_OUTDOOR) or "")
            if ent is not None and ent.platform != "dewarmte":
                result["messages"].append(
                    "De buitentemperatuur komt niet van de warmtepomp. DeWarmte rekent de stooklijn op "
                    "zijn eigen buitenvoeler; wijkt jouw sensor af, dan verschuift het S1/S2-advies. "
                    "Kies bij voorkeur de buitentemperatuur van DeWarmte.")
        except Exception:  # noqa: BLE001
            pass
        _LOGGER.info(
            "Stooklijnanalyse: %d uren gelezen (%d analyse, %d grafiek), %d dagen, %d afgifte-uren, "
            "%s pendeluren/%s aan, huidige lijn=%s (%s/%s), advies: %s (%s), "
            "min. modulatie=%s W (%s), status=%s, lezen %.2fs, rekenen %.2fs, totaal %.2fs",
            len(hours), len(ana), len(chart), result.get("days_used", 0),
            result.get("emitter_hours", 0), result.get("pendel_hours"), result.get("on_hours"),
            result.get("current_curve_source"), result.get("current_supply_design"),
            result.get("current_supply_foot"), log_text(result), cfg.advice_mode, result.get("min_modulation_w"),
            result.get("min_modulation_source"), result["status"], t_read, t_calc,
            time.monotonic() - t0,
        )
        result["setting_text"] = setting_text(result)
        result.setdefault("last_export", getattr(self, "last_export", None))
        return result
