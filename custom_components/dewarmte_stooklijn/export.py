"""Export van meetdata en analyse naar één JSON-bestand (alleen lezen, geen wachtwoorden)."""
from __future__ import annotations

from datetime import timedelta
import json
import logging
from pathlib import Path
import re

from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.statistics import statistics_during_period
from homeassistant.util import dt as dt_util

_LOGGER = logging.getLogger(__name__)
SUBDIR = "dewarmte_stooklijn_export"      # bewust niet onder www/: dat is zonder inloggen bereikbaar
KEEP = 3
URL = "/api/dewarmte_stooklijn/export/{name}"
NAME_RE = re.compile(r"export_\d{8}_\d{4}\.json")
VIEW_FLAG = "dewarmte_stooklijn_export_view"
ROLES = {
    "outdoor_sensor": "outdoor", "room_sensor": "room", "supply_sensor": "supply",
    "return_sensor": "return", "target_sensor": "target",
    "heat_power_sensor": "heat_power", "heat_energy_sensor": "heat_energy",
    "elec_power_sensor": "elec_power", "elec_energy_sensor": "elec_energy",
}
SECRET_WORDS = ("password", "token", "secret", "api_key", "username", "email")


def _ts(v) -> int:
    return int(v.timestamp() if hasattr(v, "timestamp") else float(v))


def _r3(v):
    return None if v is None else round(float(v), 3)


def _clean(obj):
    """Verwijder sleutels die op inloggegevens lijken (voor de zekerheid)."""
    if isinstance(obj, dict):
        return {k: _clean(v) for k, v in obj.items()
                if not any(w in str(k).lower() for w in SECRET_WORDS)}
    if isinstance(obj, list):
        return [_clean(v) for v in obj]
    return obj


def _rows(stats: dict, eid: str) -> list:
    return [[_ts(r["start"]), _r3(r.get("mean")), _r3(r.get("min")), _r3(r.get("max")),
             _r3(r.get("sum"))] for r in stats.get(eid, [])]


def _register_view(hass, folder: Path) -> None:
    """Beveiligde downloadroute (requires_auth); eenmalig registreren."""
    if hass.data.get(VIEW_FLAG):
        return
    from aiohttp import web
    from homeassistant.components.http import HomeAssistantView

    class ExportView(HomeAssistantView):
        url = URL
        name = "api:dewarmte_stooklijn:export"
        requires_auth = True

        async def get(self, request, name):
            if not NAME_RE.fullmatch(name):
                return web.Response(status=404)
            path = folder / name
            if not path.is_file():
                _LOGGER.warning("Export-download: %s niet gevonden", name)
                return web.Response(status=404)
            _LOGGER.info("Export-download: %s", name)
            return web.FileResponse(path, headers={
                "Content-Disposition": f'attachment; filename="{name}"'})

    hass.http.register_view(ExportView())
    hass.data[VIEW_FLAG] = True


async def async_export(hass, coordinator) -> dict:
    """Schrijf de export; -> {bestand, pad, url (ondertekend, of None), geldig_tot}."""
    o = coordinator.opts
    sources = {role: o[k] for k, role in ROLES.items() if isinstance(o.get(k), str) and o[k]}
    ids = set(sources.values())
    end = dt_util.utcnow().replace(minute=0, second=0, microsecond=0)
    rec = get_instance(hass)
    hourly = await rec.async_add_executor_job(
        statistics_during_period, hass, end - timedelta(days=400), end, ids, "hour", None,
        {"mean", "min", "max", "sum"})
    short = await rec.async_add_executor_job(
        statistics_during_period, hass, end - timedelta(days=11), end, ids, "5minute", None,
        {"mean", "min", "max", "sum"})

    def unit(eid):
        st = hass.states.get(eid)
        return st.attributes.get("unit_of_measurement") if st else None

    curve = (coordinator.data or {}).get("dewarmte_curve") or {}
    curve_states = {}
    for eid in ((curve.get("mapping") or {}).values()):
        st = hass.states.get(eid)
        if st:
            curve_states[eid] = {"state": st.state,
                                 "attributes": {k: st.attributes.get(k) for k in ("min", "max", "step",
                                                                                   "unit_of_measurement")}}
    learn = await coordinator._load_learn() if hasattr(coordinator, "_load_learn") else None
    manifest = await hass.async_add_executor_job(
        lambda: json.loads((Path(__file__).parent / "manifest.json").read_text(encoding="utf-8")))
    data = {
        "format": "stooklijn_export/2",
        "created": dt_util.now().isoformat(timespec="seconds"),
        "timezone": str(hass.config.time_zone),
        "integration_version": manifest.get("version"),
        "timezone_note": "start_ts is Unix-tijd (UTC); rijen: [start_ts, mean, min, max, sum]",
        "options": _clean(dict(o)),
        "sources": sources,
        "hourly": {role: {"entity_id": eid, "unit": unit(eid), "rows": _rows(hourly, eid)}
                   for role, eid in sources.items()},
        "short_term_5min": {role: {"entity_id": eid, "unit": unit(eid), "rows": _rows(short, eid)}
                            for role, eid in sources.items()},
        "learn": learn,
        "curve_states": curve_states,
        "analysis": _clean({k: v for k, v in (coordinator.data or {}).items()
                            if k not in ("run_points",)}),
    }
    folder = Path(hass.config.path(SUBDIR))
    name = f"export_{dt_util.now().strftime('%Y%m%d_%H%M')}.json"

    def write():
        folder.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":"),
                                              default=str), encoding="utf-8")
        old = sorted(folder.glob("export_*.json"))
        for f in old[:-KEEP]:
            f.unlink(missing_ok=True)
        return (folder / name).stat().st_size

    size = await hass.async_add_executor_job(write)
    path = str(folder / name)
    url = until = None
    try:
        from homeassistant.components.http.auth import async_sign_path
        _register_view(hass, folder)
        url = async_sign_path(hass, URL.format(name=name), timedelta(hours=1))
        until = (dt_util.now() + timedelta(hours=1)).strftime("%H:%M")
    except Exception as err:  # noqa: BLE001 - downloadlink is een gemak; het bestand staat er
        _LOGGER.warning("Downloadlink voor export niet gemaakt (%s); bestand staat in %s", err, path)
    _LOGGER.warning("Stooklijnanalyse: export geschreven naar %s (%.1f MB)", path, size / 1e6)
    try:
        from homeassistant.components import persistent_notification
        msg = (f"Export opgeslagen als `{path}` ({size / 1e6:.1f} MB).\n\n"
               + (f'<a href="{url}" target="_blank" rel="noopener">Download het bestand</a> '
                  f"(link geldig tot {until}; opent in een nieuw tabblad).\n\n" if url else "")
               + "Ook op te halen via Samba of SSH. Het bestand bevat je meetdata, de instellingen "
                 "(zonder wachtwoorden) en het laatste analyseresultaat.")
        persistent_notification.async_create(hass, msg, title="Stooklijnanalyse: export klaar",
                                             notification_id="dewarmte_stooklijn_export")
    except Exception:  # noqa: BLE001
        pass
    return {"bestand": name, "pad": path, "url": url, "geldig_tot": until}
