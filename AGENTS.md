# AGENTS.md – DeWarmte Stooklijnanalyse

Instructies voor AI-codeerassistenten (Copilot, Codex, Claude, Cursor e.d.) die deze repository
onderhouden. Lees dit volledig voordat je iets wijzigt. Voor gebruikersdocumentatie: `README.md`.

## Wat dit project is
Een Home Assistant **custom integration** (`custom_components/dewarmte_stooklijn`, domein
`dewarmte_stooklijn`) die uit recorder-langetermijnstatistieken van een warmtepomp (DeWarmte
Pomp MP/AO via de community-integratie `dewarmte`) berekent:
warmteverlies (W/K), stookgrens, afgifte van radiatoren/vloer, minimale modulatie, pendelgedrag
en een **stooklijnadvies** (aanvoertemperatuur bij ontwerp- en voetpunt). Daarnaast levert het
live dashboard-sensoren, een SVG-stooklijngrafiek en een automatisch geregistreerd dashboard.
Gedistribueerd via HACS (custom repository) met GitHub Releases.

## Harde regels (niet schenden)
1. **Alleen-lezen.** De integratie schrijft nooit naar de warmtepomp of naar andere integraties:
   geen `number.set_value`, `climate.*`, `select.*`, service-calls naar `dewarmte` e.d.
   De enige actie is de knop **Herbereken** (`button.py`), die alleen opnieuw berekent.
2. **Dashboard is read-only.** `dashboard/template.yaml` bevat uitsluitend entiteiten van deze
   integratie (domeinen `sensor`, `binary_sensor`, `image`, `button`). Nooit `climate.`,
   `number.`, `select.`, `switch.`, `input_*`, `time.`, `water_heater.`, `light.` toevoegen.
   `render_dashboard.render()` weigert die; `tests/test_dashboard.py` controleert het.
3. **De analyse mag nooit breken door het dashboard.** `dashboard_install.async_install_dashboard`
   vangt alle exceptions af en logt ze; laat dat zo.
4. **Geen externe Python-requirements.** `manifest.json` → `"requirements": []`. Gebruik alleen
   stdlib en wat Home Assistant zelf meelevert (bijv. PyYAML, voluptuous).
5. **Rekenkern blijft pure Python.** `analysis.py`, `live.py`, `chart.py` importeren niets uit
   `homeassistant`. Zo blijven ze zonder Home Assistant testbaar.
6. **Geen blokkerende I/O in de event loop.** Bestanden lezen en de analyse draaien via
   `hass.async_add_executor_job`.
7. **Bestaande entity_id's en unique_id's niet wijzigen.** Gebruikers hebben dashboards en
   statistieken op basis daarvan. unique_id-patroon: `f"{entry.entry_id}_{key}"`.
8. **Nooit gevoelige gegevens committen** (tokens, wachtwoorden, `.storage`, `secrets.yaml`,
   echte product-ID's).

## Repository-indeling
```
custom_components/dewarmte_stooklijn/
  __init__.py          setup/unload; start coordinator, laadt platforms, roept dashboardinstaller aan
  manifest.json        metadata; versie = releaseversie
  const.py             alle CONF_*-sleutels, DEFAULTS, EMITTERS, ADVICE_MODES, eenheidsfactoren
  config_flow.py       config flow (2 stappen) + options flow met secties
  discovery.py         zoekt stooklijn-number-entiteiten van platform "dewarmte" (S1/S2)
  coordinator.py       DataUpdateCoordinator: recorder-statistieken -> HourSample's -> analyse()
  analysis.py          REKENKERN (pure Python)
  live.py              live afgeleide waarden (pure Python)
  chart.py             SVG-stooklijngrafiek (pure Python)
  sensor.py            analyse-sensoren (SENSORS) + live-sensoren (LIVE_SENSORS)
  binary_sensor.py     "Warmtepomp draait"
  image.py             "Stooklijngrafiek" (image/svg+xml)
  button.py            "Herbereken"
  entity.py            gedeelde DeviceInfo
  dashboard_install.py registreert in-memory YAML-dashboard op /dewarmte-stooklijn
  dashboard/template.yaml        dashboard met @@key@@-placeholders
  dashboard/render_dashboard.py  ENTITIES-tabel, build_mapping(), render(); ook CLI
  translations/nl.json, en.json
dashboards/dewarmte_stooklijn.yaml   voorbeeldrender met standaardnamen (CI controleert actualiteit)
tests/                pytest; simulation.py = gesimuleerd stookseizoen met bekende woning
docs/images/          voorbeeldgrafiek voor README
hacs.json, README.md, CHANGELOG.md, LICENSE, requirements_test.txt
.github/workflows/validate.yml (tests, hassfest, hacs) en release.yml (tag == manifestversie)
```

## Gegevensstroom
1. Coordinator draait elke `update_hours` (standaard 6), bij een stateswijziging van een
   gekoppelde stooklijn-entiteit, en via Herbereken.
2. `statistics_during_period(..., "hour", types={"mean","min","max","sum"})` over
   `min(analyseperiode, grafiekperiode)`. Energie (sum) wordt per uur omgezet naar W.
3. Huidige stooklijn: `discovery.resolve_curve()` (ingesteld wint, leeg = automatisch) →
   lijn door S1/S2 uitgedrukt bij ontwerp- en voetpunt (`analysis.line_at`).
4. `analysis.analyse(ana_samples, Config, chart_samples)` → dict met alle resultaten.
5. Analyse-sensoren lezen `coordinator.data[key_res]`. Live-sensoren volgen de bronsensoren via
   `async_track_state_change_event` en rekenen met `live.compute(lv, data, opts)`.

## Rekenkern (analysis.py) – kort
- Warmteverlies: regressie daggemiddeld vermogen op (kamer − buiten): `P = H·ΔT − G`,
  stookgrens = `T_kamer − G/H`. Dagen: ≥ `min_day_hours` uur en daggemiddelde ≤ `max_day_temp`.
- Afgifte: alleen "continue uren" (`is_run`): `P = K·(T_water_gem − T_kamer)^n`, K = mediaan;
  `c` = mediaan(ΔT aanvoer-retour / P).
- Benodigde aanvoer: `T_kamer + (P/K)^(1/n) + c·P/2 + marge`.
- Minimale modulatie: ingesteld of percentiel van vermogen in continue uren; ondergrens anti-pendel.
- Advieslijn: rechte lijn ≥ benodigde aanvoer op elk punt van `design_temp` (S1) tot de stookgrens,
  minimale gewogen overschrijding (gewicht = voorkomen buitentemperatuur), exact via puntparen.
  Modus `weinig_starts` gebruikt ook de ondergrens.
- **Invariant:** het voetpunt (`foot_temp`, S2) is alleen een uitdrukpunt en mag de lijn nooit
  beïnvloeden. `design_temp` (S1) is zowel uitdrukpunt als ondergrens van het bereik waarover de
  lijn moet volstaan (`tests/test_curve_invariance.py`).
- Dashboard tab Stooklijn begint met het S1/S2-adviesblok (markdown, alleen-lezen); het leest
  `design_temp`/`foot_temp` uit de attributen van *Analysestatus* (`tests/test_dashboard_s1s2.py`).
- Pendelanalyse per 2 K buitentemperatuur.
Wijzig je formules: werk ook de sectie "De berekening in detail" in `README.md` bij en houd
`tests/test_analysis.py` groen (die herleidt de bekende woning uit de simulatie).

## Bekende valkuilen (eerder misgegaan)
- **DeWarmte-stooklijn is vlak buiten S1/S2.** Reken de huidige lijn nooit lineair door buiten
  S1..S2 (`live._piecewise`, `_current_line`). S2-advies = kruising advieslijn met ondergrens.
- **Kamertemperatuur is niet altijd 'goed'**: ontdooien laat de kamer afkoelen; gebruik zulke
  uren niet als bewijs dat de stooklijn te laag is.
- **`floor` in de code = ondergrens** (anti-pendel, `supply_floor`, `floor_upto`), géén
  vloerverwarming. Het afgiftesysteem is `emitter_type` (vloer/gemengd/radiator/...).
  Hernoem `supply_floor` niet: dat is een unique_id-sleutel met historie.
- **Datagedreven eerst** (`learn.py`): metingen gaan voor het model; voeg geen vaste aannames toe
  waar een meting mogelijk is. Nieuwe instellingen alleen onder Geavanceerd.
- **Ondergrens tot stookgrens** trok de lijn omhoog; de ondergrens geldt alleen tot `floor_upto` (P95 buitentemp. in stookuren).
- **Minimale modulatie meten** werkt niet als de pomp niet terugregelt (bijv. minimale aanvoer 30 °C):
  de meting valt veel te hoog uit. Volgorde: ingesteld > `models.MIN_MODULATION` > gemeten.
- **Pendelen**: start-/stopuur van een thermostaatcyclus is geen pendelen (aan-periode met een vol uur).
- **S1/S2 nooit begrenzen**: min./max. aanvoer begrenzen alleen *Advies-aanvoer nu*, anders
  verschuift de lijn.
- **Momentaan vs. gemiddeld**: zet op het dashboard geen momentaan vermogen naast een gemiddelde
  zonder label; gebruik de 24-uurssensoren.
- **NumberSelector zonder eenheid**: nooit `unit_of_measurement=None` doorgeven; HA geeft dan
  `400: Bad Request` bij het openen van Configureren. Gebruik `_num()` in `config_flow.py`.
- **Options flow**: geen eigen `__init__(config_entry)`; gebruik `self.config_entry`.
  Secties via `homeassistant.data_entry_flow.section`; invoer eerst `flatten()`.
- **Verschilwaarden** (delta's, ΔT, afwijkingen) tonen in °C maar **zonder**
  `device_class=temperature`, anders rekent HA ze verkeerd om naar °F.
- **manifest.json**: sleutels `domain`, `name` eerst, daarna alfabetisch (hassfest). Elke
  gebruikte HA-component moet in `dependencies` of `after_dependencies` (o.a. `recorder`,
  `lovelace`, `frontend`, `dewarmte`).
- **Lovelace**: `hass.data["lovelace"].dashboards` is een gewone `dict`, geen collectie.
  `dashboard_install.GeneratedDashboard` erft van `LovelaceConfig` en moet alle abstracte
  methoden implementeren (`mode`, `async_get_info`, `async_load`, `async_json`). Controleer dit
  bij nieuwe HA-versies; het is interne API. Schrijf nooit zelf in `.storage`.
- **hacs.json**: minimaal houden (`name`, optioneel `homeassistant`); onbekende sleutels laten
  de HACS-validatie falen. GitHub-topics zijn verplicht voor HACS.
- DeWarmte-sensoren: *Heat Output* (niet *Heat Input*) is geleverde warmte; *Actual
  Temperature* is de retour.

## Wijzigingen doorvoeren – checklists
**Nieuwe sensor**
1. Desc toevoegen in `sensor.py` (SENSORS of LIVE_SENSORS) met unieke `key`.
2. Waarde leveren in `analysis.py` (resultaatsleutel) of `live.py` (`KEYS` + `compute`).
3. Toevoegen aan `ENTITIES` in `dashboard/render_dashboard.py` (key → domein, naam).
4. Optioneel in `dashboard/template.yaml` als `@@key@@`.
5. Voorbeeldrender bijwerken:
   `python custom_components/dewarmte_stooklijn/dashboard/render_dashboard.py --config /nonexistent --output dashboards/dewarmte_stooklijn.yaml`
6. README-tabel "Entiteiten" bijwerken; tests draaien.

**Nieuwe optie**
1. `CONF_*` + default in `const.py` (`DEFAULTS`).
2. Veld in `ANALYSIS_FIELDS` of `ADVANCED_FIELDS` in `config_flow.py`
   (test eist: alle DEFAULTS-sleutels zijn instelbaar).
3. Label én omschrijving in **beide** `translations/nl.json` en `en.json`.
4. Doorgeven aan `Config` in `coordinator.py`; README-tabel bijwerken.

## Testen
```bash
pip install -r requirements_test.txt
python -m pytest -q tests
```
- `test_analysis.py` rekenkern, `test_live.py` live-waarden, `test_config_flow.py` (met stubs,
  incl. regressie 400), `test_dashboard.py` (read-only, ENTITIES == code, generator).
- CI draait daarnaast **hassfest** en de **HACS-action**. Alles moet groen zijn vóór een release.
- Echte HA-runtime wordt niet in CI getest; benoem dat eerlijk bij wijzigingen in
  `dashboard_install.py`, `coordinator.py` of HA-API-gebruik.

## Release
1. `version` in `manifest.json` verhogen (SemVer) en `CHANGELOG.md` aanvullen.
2. Commit + push naar `main`; wacht op groene *Validate*.
3. GitHub Release met tag `v<versie>` (release.yml controleert tag == manifest).
Wijzigt een sensoreenheid, meld in CHANGELOG dat gebruikers oude statistieken moeten verwijderen
(Ontwikkelhulpmiddelen → Statistieken), niet omrekenen.

## Stijl
- Python ≥ 3.12, `from __future__ import annotations`, type hints, logging via `_LOGGER`.
- Gebruikersteksten en logmeldingen in het Nederlands; code-identifiers in het Engels.
- Kleine, gerichte wijzigingen; geen herstructurering zonder aanleiding.
