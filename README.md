# DeWarmte Stooklijnanalyse voor Home Assistant

[![HACS Custom](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://hacs.xyz/docs/faq/custom_repositories)
[![Validate](https://github.com/promuta/DeWarmte-Stooklijnanalyse/actions/workflows/validate.yml/badge.svg)](https://github.com/promuta/DeWarmte-Stooklijnanalyse/actions/workflows/validate.yml)

Een custom integratie die uit je **eigen Home Assistant-meetdata** berekent wat je huis werkelijk
nodig heeft: warmteverlies, stookgrens en afgifte van je radiatoren of vloer. Daaruit volgt een
**onderbouwd stooklijnadvies**, met een stooklijngrafiek en een **read-only dashboard**.

Gemaakt voor de DeWarmte Pomp MP/AO met de community-integratie
[`dewarmte`](https://github.com/ronald-willems/dewarmte-homeassistant). Werkt ook met andere
warmtepompen als je de juiste sensoren kiest.

> **Alleen-lezen.** De integratie stuurt niets naar de warmtepomp. Het enige dat je kunt
> indrukken is **Herbereken**. Stooklijnwijzigingen doe je zelf in de DeWarmte-app.
> Dit is geen officieel product van DeWarmte.

![Voorbeeld stooklijngrafiek (gesimuleerde data)](docs/images/stooklijngrafiek_voorbeeld.png)

*Voorbeeld met gesimuleerde data: huidige stooklijn (oranje), advies (groen), benodigde aanvoer
per dag (punten per maand gekleurd), anti-pendel-ondergrens (rood).*

---

## Inhoud
1. [Functies](#functies)
2. [Vereisten](#vereisten)
3. [Installatie](#installatie)
4. [Configuratie](#configuratie)
5. [Dashboard](#dashboard)
6. [Entiteiten](#entiteiten)
7. [Hoe de integratie is opgebouwd](#hoe-de-integratie-is-opgebouwd)
8. [De berekening in detail](#de-berekening-in-detail)
9. [Werken met het advies](#werken-met-het-advies)
10. [Beperkingen](#beperkingen)
11. [Probleemoplossing](#probleemoplossing)
12. [Ontwikkeling en releases](#ontwikkeling-en-releases)

---

## Functies

| Onderdeel | Wat je krijgt |
|---|---|
| **Analyse** | Warmteverlies (W/K), stookgrens, warmtevraag bij −10 °C, afgifte van het verwarmingssysteem, gemeten COP |
| **Stooklijnadvies** | Aanvoertemperatuur bij ontwerp- en voetpunt (standaard −10 / +15 °C), vergeleken met je huidige DeWarmte-stooklijn |
| **Pendelen** | Minimale modulatie, anti-pendel-ondergrens, pendelaandeel per buitentemperatuur |
| **Grafiek** | Image-entiteit met huidige lijn, advies, benodigde aanvoer per dag en alle meetpunten van het stookseizoen |
| **Live** | Buiten-, binnen-, aanvoer- en retourtemperatuur, warmte- en stroomvermogen (W), COP, afstand tot de stooklijn |
| **Dashboard** | Kant-en-klaar, read-only, 4 tabbladen; generator vult zelf de juiste entity_id's in |
| **Automatisch** | Vindt de stooklijn van de DeWarmte-integratie; rekent opnieuw bij een stooklijnwijziging en elke 6 uur |

---

## Vereisten

- Home Assistant **2024.11** of nieuwer (getest op 2026.12).
- Sensoren met **langetermijnstatistieken** (`state_class: measurement` voor temperatuur/vermogen,
  `total_increasing` voor energie). Controleer onder *Ontwikkelhulpmiddelen → Statistieken*.
- Minimaal **7 volledige dagen** data voor het eerste advies; betrouwbaar na 2–3 weken wisselend weer.
- Aanbevolen: de [DeWarmte-integratie](https://github.com/ronald-willems/dewarmte-homeassistant)
  (voor de huidige stooklijn en de sensoren) en een kamertemperatuursensor (bijv. Tado).

---

## Installatie

### Via HACS / Marketplace (aanbevolen)
1. Open **HACS** (Marketplace) → menu **⋮** → **Aangepaste repositories**.
2. Repository: `https://github.com/promuta/DeWarmte-Stooklijnanalyse`, type **Integratie**.
3. Zoek *DeWarmte Stooklijnanalyse* → **Downloaden**.
4. Herstart Home Assistant.
5. **Instellingen → Apparaten & diensten → Integratie toevoegen → DeWarmte Stooklijnanalyse**.

Updates verschijnen daarna automatisch in HACS.

### Handmatig
Kopieer `custom_components/dewarmte_stooklijn` naar `/config/custom_components/` (op Home Assistant
OS via SSH: `/homeassistant/custom_components/`) en herstart.

### Overstappen van een handmatige installatie
Je bestaande configuratie (sensoren, instellingen, entity_id's) staat in Home Assistant zelf en
blijft behouden. Maak een backup van de oude map, voeg de repository toe in HACS en kies
**Downloaden**; HACS overschrijft de map. Herstart daarna.

```bash
mkdir -p /homeassistant/backups_stooklijn
cp -a /homeassistant/custom_components/dewarmte_stooklijn \
      /homeassistant/backups_stooklijn/dewarmte_stooklijn_$(date +%Y%m%d%H%M)
```

---

## Configuratie

### Stap 1 – bronsensoren

| Veld | DeWarmte-sensor | Verplicht |
|---|---|---|
| Buitentemperatuur | *Outdoor Temperature* | ja |
| Kamertemperatuur | Tado-/kamersensor | ja |
| Aanvoertemperatuur | *Supply Temperature* | ja |
| Retourtemperatuur | *Actual Temperature* | ja |
| Doel-aanvoertemperatuur | *Target Temperature* | nee (reserve) |
| Warmtevermogen | *Heat Output* (**niet** Heat Input) | vermogen óf energie |
| Warmte-energie | *Heat Output Energy* | vermogen óf energie |
| Elektrisch vermogen | *Electricity Consumption* | aanbevolen |
| Elektrische energie | *Electricity Consumption Energy* | nee |

Vermogen in W of kW en energie in Wh of kWh worden automatisch omgerekend.
Voor de live-sensoren en pendeldetectie zijn **warmtevermogen** en **elektrisch vermogen** nodig.

> Tado via HomeKit geeft de temperatuur vaak alleen als attribuut. Maak dan een template-sensor:
> ```yaml
> template:
>   - sensor:
>       - name: Woonkamer temperatuur
>         unique_id: woonkamer_temperatuur_stat
>         unit_of_measurement: "°C"
>         device_class: temperature
>         state_class: measurement
>         state: "{{ state_attr('climate.woonkamer', 'current_temperature') }}"
> ```

### Stap 2 – ingestelde stooklijn
De integratie zoekt bij de DeWarmte-integratie de `number`-entiteiten
`*_heat_curve_s1/s2_outside_temperature` en `*_heat_curve_s1/s2_target_temperature` en vult ze voor.
Je kunt ze altijd zelf wijzigen; leeg = automatisch zoeken.

### Opties (Instellingen → DeWarmte Stooklijnanalyse → Configureren)

**Analyse**

| Optie | Standaard | Betekenis |
|---|---|---|
| Adviesmodus | Efficiënt | *Efficiënt*: lijn volgt de benodigde aanvoer. *Weinig starts*: lijn blijft boven de anti-pendel-ondergrens |
| Minimale modulatie | 0 (= gemeten) | Laagste continu leverbare warmte. **Pomp MP: 2350 W** |
| Afgiftesysteem | Radiatoren | Bepaalt exponent *n*: vloer 1,1 · LT-radiator 1,25 · radiator 1,3 · convector 1,4 |
| Gewenste kamertemperatuur | 0 (= gemeten mediaan) | Doel voor de berekening |
| Veiligheidsmarge | 1 K | Bij elke benodigde aanvoer opgeteld |
| Ontwerp- / voetpunttemperatuur | −10 / +15 °C | De twee punten waarop advies en huidige lijn worden uitgedrukt |
| Min. / max. aanvoer advies | 20 / 55 °C | Begrenzing van het advies |
| Analyseperiode | 60 dagen | Data voor de berekening |
| Grafiekperiode | 0 (= vanaf 1 september) | Data voor de grafiekpunten |

**Geavanceerd**

| Optie | Standaard | Betekenis |
|---|---|---|
| Percentiel minimale modulatie | 10 | Percentiel van het vermogen in continue uren |
| Radiatorexponent *n* | 0 (= volgens afgiftesysteem) | Handmatige *n* |
| Pendeldrempel ΔT | 0,5 K | Aan + ΔT aanvoer−retour kleiner = pendeluur |
| Min. warmte / stroom "pomp draait" | 300 W / 80 W | Drempels voor "hele uur gedraaid" en *Warmtepomp draait* |
| Negeer aanvoer boven | 0 (uit) | Tapwateruren uitsluiten (bijv. 48 °C) |
| Min. dagen / uren per dag / afgifte-uren | 7 / 20 / 12 | Minimale hoeveelheid data |
| Max. daggemiddelde buiten | 16 °C | Warmere dagen tellen niet mee voor het warmteverlies |
| Herberekenen elke | 6 uur | Plus direct bij stooklijnwijziging en via de knop |

---

## Dashboard

Het dashboard gebruikt **alleen entiteiten van deze integratie**: sensoren, één binaire sensor,
de grafiek en de knop **Herbereken**. Er staan geen thermostaat-, `number`-, `select`- of
schakelaar-entiteiten op, dus je kunt vanaf het dashboard niets aan de warmtepomp wijzigen.
De generator controleert dit en weigert een dashboard met bedienbare entiteiten.

### Tabbladen

| Tab | Inhoud |
|---|---|
| **Nu** | Buiten/binnen/aanvoer/retour, ΔT, geleverde warmte en opgenomen stroom (W), COP-meter, *Warmtepomp draait*, stooklijn en advies bij de huidige buitentemperatuur, grafieken 24 uur |
| **Stooklijn** | Stooklijngrafiek, advies vs. ingesteld, S1/S2 uit DeWarmte (alleen tekst), berekende stooklijntabel, **Herbereken**, trend 30 dagen |
| **Analyse** | Warmteverlies, stookgrens, afgifte, gemeten COP, pendelen per buitentemperatuur, trends 7 dagen |
| **Status** | Analysestatus, meldingen, gebruikte data, stooklijnkoppeling |

### Installeren
De generator zoekt de echte entity_id's op in het entiteitenregister, dus het werkt ook als
Home Assistant andere namen heeft gekozen. Voer na het instellen van de integratie via SSH uit:

```bash
python3 /homeassistant/custom_components/dewarmte_stooklijn/dashboard/render_dashboard.py
```

Uitvoer: `/homeassistant/dashboards/dewarmte_stooklijn.yaml`. Daarna één van beide:

**A. Als YAML-dashboard** (wordt bijgewerkt als je de generator opnieuw draait). Voeg toe aan
`configuration.yaml` (samenvoegen als er al een `lovelace:`-blok is) en herstart:
```yaml
lovelace:
  dashboards:
    stooklijn-analyse:
      mode: yaml
      title: Stooklijn
      icon: mdi:heat-pump
      show_in_sidebar: true
      filename: dashboards/dewarmte_stooklijn.yaml
```

**B. In een bestaand UI-dashboard**: nieuw dashboard → ✏️ → **⋮ → Raw configuratie-editor** →
inhoud van het bestand plakken → opslaan.

`dashboards/dewarmte_stooklijn.yaml` in deze repository is een voorbeeld met standaardnamen
(`sensor.dewarmte_stooklijnanalyse_*`).

---

## Entiteiten

Alle entiteiten horen bij het apparaat **DeWarmte Stooklijnanalyse**.

**Analyse** (bijgewerkt per berekening)

| Entiteit | Eenheid | Betekenis |
|---|---|---|
| Advies aanvoer bij ontwerptemp / voetpunt | °C | Geadviseerde stooklijnpunten |
| Huidige aanvoer bij ontwerptemp / voetpunt | °C | Ingestelde DeWarmte-lijn, omgerekend naar dezelfde punten |
| Verschil advies-huidig ontwerptemp / voetpunt | °C | Negatief = lijn kan omlaag |
| Warmteverlies | W/K | Warmteverliescoëfficiënt *H* |
| Stookgrens | °C | Buitentemperatuur waarboven geen warmte nodig is |
| Warmtevraag bij ontwerptemp | W | *H* · (stookgrens − ontwerptemp) |
| Minimale modulatie (+ gemeten) | W | Gebruikte en gemeten minimale modulatie |
| Ondergrens aanvoer anti-pendel | °C | Laagste aanvoer waarbij de afgifte de minimale modulatie kwijt kan |
| Pendelen onvermijdelijk boven | °C | Boven deze buitentemperatuur is de vraag kleiner dan de minimale modulatie |
| Pendelaandeel | % | Deel van de uren met pomp aan dat een pendeluur was |
| Gemeten COP | – | Σ warmte / Σ stroom over de analyseperiode |
| Analysestatus | – | `ok` of `onvoldoende data`; attributen met alle details |
| Stooklijngrafiek (image) | SVG | Zie [Grafiek](#9-grafiek) |
| Herbereken (button) | – | Direct opnieuw berekenen |

**Live** (bijgewerkt bij elke wijziging van een bronsensor)

| Entiteit | Eenheid | Berekening |
|---|---|---|
| Buiten-, Binnen-, Aanvoer-, Retourtemperatuur | °C | Bronsensor |
| Delta-T aanvoer-retour | °C | aanvoer − retour |
| Geleverd warmtevermogen / Opgenomen elektrisch vermogen | W | Bronsensor, omgerekend naar W |
| COP actueel | – | warmte / stroom (alleen als stroom ≥ drempel) |
| Stooklijn-aanvoer nu / Advies-aanvoer nu | °C | Lijn bij de huidige buitentemperatuur |
| Aanvoer t.o.v. stooklijn | °C | aanvoer − stooklijn-aanvoer nu |
| Binnen t.o.v. gewenst | °C | binnen − gewenste kamertemperatuur |
| Geschatte warmtevraag nu | W | max(0, *H* · (stookgrens − buiten)) |
| Warmtepomp draait (binary) | – | stroom ≥ drempel (of warmte ≥ drempel) |

---

## Hoe de integratie is opgebouwd

```
custom_components/dewarmte_stooklijn/
├── __init__.py          setup: coordinator starten, platforms laden
├── manifest.json        metadata (domein, versie, afhankelijkheden)
├── const.py             configuratiesleutels en standaardwaarden
├── config_flow.py       instellingenscherm (secties: sensoren, stooklijn, analyse, geavanceerd)
├── discovery.py         vindt de stooklijn-entiteiten van de DeWarmte-integratie
├── coordinator.py       leest recorder-statistieken, leest stooklijn, roept analyse aan; live waarden
├── analysis.py          rekenkern (pure Python, zonder Home Assistant, volledig getest)
├── live.py              live afgeleide waarden (pure Python)
├── chart.py             SVG-stooklijngrafiek (pure Python)
├── sensor.py            analyse- en live-sensoren
├── binary_sensor.py     Warmtepomp draait
├── image.py             Stooklijngrafiek
├── button.py            Herbereken
├── entity.py            gedeelde apparaatinformatie
├── translations/        nl.json, en.json
└── dashboard/
    ├── template.yaml        dashboard met placeholders
    └── render_dashboard.py  vult entity_id's in uit het entiteitenregister
```

```mermaid
flowchart LR
  subgraph HA[Home Assistant]
    SRC[Bronsensoren<br/>DeWarmte + Tado] -->|uurstatistieken| REC[(Recorder)]
    SRC -->|actuele status| LIVE[live.py]
    DW[DeWarmte number-entiteiten<br/>S1/S2 stooklijn] --> DISC[discovery.py]
  end
  REC --> COORD[coordinator.py]
  DISC --> COORD
  COORD --> AN[analysis.py]
  AN --> SENS[Analyse-sensoren]
  AN --> CH[chart.py → Stooklijngrafiek]
  AN --> LIVE
  LIVE --> LS[Live-sensoren]
  SENS & LS & CH --> DASH[Read-only dashboard]
  BTN[Herbereken] --> COORD
```

**Verloop van een berekening**
1. De **coordinator** start elke 6 uur, bij een wijziging van een stooklijn-entiteit of via **Herbereken**.
2. Hij haalt de **uurstatistieken** (gemiddelde, minimum, maximum, som) van alle bronsensoren op
   uit de recorder, over de langste van analyse- en grafiekperiode.
3. Hij leest de **ingestelde stooklijn** (S1/S2) uit de DeWarmte-entiteiten.
4. **`analysis.py`** berekent alles (zie hieronder) in een aparte thread, zodat Home Assistant niet hapert.
5. Sensoren, grafiek en dashboard worden bijgewerkt. De **live-sensoren** volgen daarnaast direct
   de bronsensoren en gebruiken het laatste analyseresultaat (lijnen, warmteverlies).

De rekenkern heeft geen Home Assistant nodig en wordt in CI getest op een gesimuleerd stookseizoen
met bekende woningeigenschappen.

---

## De berekening in detail

### 1. Datavoorbereiding
- Per uur: gemiddelde buiten-, kamer-, aanvoer- en retourtemperatuur, warmtevermogen *P* en
  elektrisch vermogen. Bij energiesensoren: vermogen = toename van de som in dat uur (Wh/h = W).
- **Pomp draaide het hele uur** als het uurminimum van het warmtevermogen ≥ 300 W is, of (zonder
  warmtevermogen) het uurminimum van het elektrisch vermogen ≥ 80 W.
- **Dagen**: een dag telt mee bij ≥ 20 uur data en een daggemiddelde buitentemperatuur ≤ 16 °C.

### 2. Warmteverlies en stookgrens
Per dag het gemiddelde warmtevermogen tegen het verschil kamer − buiten (lineaire regressie):

$$P_{dag} = H \cdot (T_{kamer} - T_{buiten}) - G$$

- *H* = warmteverliescoëfficiënt (W/K), de helling.
- *G* = interne warmte en zonnewinst (W), het snijpunt.
- **Stookgrens**: $T_{stookgrens} = T_{kamer} - G/H$
- **Warmtevraag** bij buitentemperatuur *t*: $P(t) = H \cdot (T_{stookgrens} - t)$

Kamertemperatuur meenemen corrigeert voor dagen waarop het binnen kouder of warmer was.
De fitkwaliteit staat in *R²*; onder 0,6 volgt een waarschuwing.

### 3. Afgifte van het verwarmingssysteem
Alleen uren waarin de pomp het hele uur draaide (geen opwarm- of pendeluren):

$$P = K \cdot \left(\frac{T_{aanvoer} + T_{retour}}{2} - T_{kamer}\right)^{n}$$

- *K* = mediaan van alle uurwaarden (robuust tegen uitschieters); *n* volgt uit het afgiftesysteem.
- Het verschil aanvoer − retour per watt: $c = \text{mediaan}\left(\frac{T_{aanvoer} - T_{retour}}{P}\right)$ (K/W, bij constante flow).
- *Afgiftevermogen bij ΔT30* = $K \cdot 30^n$, ter vergelijking met radiatorspecificaties.

### 4. Benodigde aanvoertemperatuur
Voor elke buitentemperatuur *t* van ontwerp- tot voetpunt (stap 1 °C):

$$T_{aanvoer}(t) = T_{kamer} + \left(\frac{P(t)}{K}\right)^{1/n} + \frac{c \cdot P(t)}{2} + \text{marge}$$

De middelste term is de benodigde gemiddelde watertemperatuur boven kamertemperatuur; de derde
term zet die om naar aanvoertemperatuur (half het temperatuurverschil aanvoer−retour).

### 5. Minimale modulatie en anti-pendel-ondergrens
- **Minimale modulatie** $P_{min}$: ingesteld (Pomp MP: 2350 W) of het 10e percentiel van het
  vermogen in continue uren.
- **Ondergrens**: de laagste aanvoer waarbij de afgifte $P_{min}$ nog kwijt kan:

$$T_{ondergrens} = T_{kamer} + \left(\frac{P_{min}}{K}\right)^{1/n} + \frac{c \cdot P_{min}}{2} + \text{marge}$$

- **Pendelen onvermijdelijk boven** $T_{stookgrens} - P_{min}/H$: daar is de vraag van het huis
  kleiner dan wat de pomp minimaal levert, dus pendelt hij hoe dan ook.

In modus **Weinig starts** is de benodigde aanvoer $\max(T_{aanvoer}(t),\ T_{ondergrens})$.

### 6. Advieslijn
De stooklijn van DeWarmte is een rechte lijn door twee punten. Gezocht wordt de rechte lijn
$L(t)$ door ontwerp- en voetpunt die:
1. **nergens onder** de benodigde aanvoer komt: $L(t) \ge T_{aanvoer}(t)$ voor alle *t*;
2. daarboven **zo weinig mogelijk overschiet**, gewogen naar hoe vaak elke buitentemperatuur voorkomt:

$$\min \sum_t w_t \cdot \big(L(t) - T_{aanvoer}(t)\big), \qquad w_t = 1 + 100 \cdot \frac{\text{uren bij } t}{\text{totaal uren}}$$

Het ontwerppunt wordt in stappen van 0,1 K afgezocht (tot 15 K boven de benodigde waarde); bij elk
ontwerppunt is het laagste toegestane voetpunt exact te berekenen. Daarna wordt begrensd op
min./max. aanvoer. Zo loopt de lijn net boven de meetpunten in het temperatuurgebied dat het
meest voorkomt.

### 7. Huidige stooklijn
- Uit DeWarmte: lijn door $(S1_{buiten}, S1_{aanvoer})$ en $(S2_{buiten}, S2_{aanvoer})$,
  uitgedrukt bij ontwerp- en voetpunt. In vaste-aanvoermodus: de vaste temperatuur.
- Reserve: regressie van de *Target Temperature*-sensor, daarna van de gemeten aanvoer
  (alleen indicatief: Tado-uit en pendelen drukken de gemeten aanvoer).

### 8. Pendelanalyse
Per band van 2 °C buitentemperatuur, alleen uren met pomp **aan**:
- **pendeluur** = niet het hele uur gedraaid, of ΔT aanvoer−retour < 0,5 K;
- per band: aantal uren, pendelpercentage, mediane aanvoer in stabiele en pendeluren.

### 9. Grafiek
- **Dagpunten**: per dag de benodigde aanvoer volgens formule 4 met het *gemeten* dagvermogen
  (zonder marge), gekleurd per maand; gevuld = in de berekening, open = alleen in de grafiekperiode.
- **Grijze puntjes**: gemeten aanvoer in alle continue uren.
- **Lijnen**: huidige stooklijn, advies, benodigde aanvoer + marge, ondergrens.

### 10. COP
- **Gemeten COP** (analyseperiode): $\sum P_{warmte} / \sum P_{elektrisch}$ (energiegewogen, géén
  gemiddelde van momentwaarden).
- **COP actueel**: momentane verhouding warmte/stroom; alleen als de pomp draait.

---

## Werken met het advies
1. Laat de integratie minstens 2–3 weken met wisselend weer meten.
2. Vergelijk in de grafiek de **blauwe punten** met de **oranje lijn**: hoe verder de lijn erboven
   ligt, hoe meer ruimte om te verlagen.
3. Pas de stooklijn in stappen van **1–2 K** aan in de DeWarmte-app en wacht **2–3 dagen**.
4. Let op *Binnen t.o.v. gewenst* en *Pendelaandeel*. Wordt het te koud of nemen de pendeluren
   toe, ga dan een stap terug of kies adviesmodus *Weinig starts*.
5. Het advies bij −10 °C is doorgetrokken uit mildere dagen zolang er geen vorstdagen zijn gemeten:
   neem dat punt voorzichtig over.

Tip: zet de thermostaat iets boven de gewenste temperatuur, zodat de stooklijn regelt en niet de
aan/uit-thermostaat.

---

## Beperkingen
- **Hybride met cv-ketel / elektrische bijverwarming**: warmte die niet in *Heat Output* zit,
  ontbreekt. Op dagen waarop die bijspringt valt het warmteverlies te laag uit.
- **Tapwater** in het warmtevermogen verhoogt de warmtevraag; sluit uren uit met *Negeer aanvoer boven*.
- **Zon, wind, bezoek, open haard** geven spreiding (lagere R²); meer dagen middelt dat uit.
- De berekening veronderstelt een constante flow en een lineair warmteverlies.
- Alleen data die Home Assistant zelf heeft opgeslagen; oudere seizoenen ontbreken.

---

## Probleemoplossing

| Symptoom | Oplossing |
|---|---|
| Status *onvoldoende data* | Zie attribuut `messages` van *Analysestatus*; meestal te weinig dagen |
| *Geen statistieken voor …* | Sensor mist `state_class`; zie *Ontwikkelhulpmiddelen → Statistieken* |
| Huidige lijn klopt niet | Controleer de koppeling (tab *Status*) en de sectie *Ingestelde stooklijn* |
| `400: Bad Request` bij Configureren | Opgelost in 0.5.0 |
| Live-waarden *onbekend* | Warmtevermogen en elektrisch vermogen moeten als **vermogen**sensor zijn ingesteld |
| Dashboardtegel *niet gevonden* | Generator opnieuw draaien na instellen en herstart |

Logging:
```yaml
logger:
  logs:
    custom_components.dewarmte_stooklijn: info
```

---

## Ontwikkeling en releases

```bash
pip install -r requirements_test.txt
python -m pytest -q tests
```

| Test | Controleert |
|---|---|
| `test_analysis.py` | Rekenkern herleidt bekend warmteverlies en afgifte; advies nooit onder de benodigde aanvoer |
| `test_live.py` | Live-berekeningen |
| `test_config_flow.py` | Instellingenscherm, stooklijn-detectie, regressie HTTP 400 |
| `test_dashboard.py` | Dashboard read-only, entiteitenlijst gelijk aan de code |

CI (GitHub Actions) draait de tests, **hassfest** en de **HACS-validatie** bij elke push.

**Nieuwe versie uitbrengen**
1. Verhoog `version` in `custom_components/dewarmte_stooklijn/manifest.json` en vul `CHANGELOG.md` aan.
2. Commit en push; wacht tot *Validate* groen is.
3. GitHub → **Releases → Draft a new release** → tag `v<versie>` (bijv. `v0.5.0`) → **Publish**.
   De workflow *Release check* controleert dat tag en manifest overeenkomen.

HACS biedt de nieuwe release daarna als update aan.

---

## Licentie
MIT – zie [LICENSE](LICENSE). Geen officiële software van DeWarmte; gebruik op eigen risico.

## Dashboard automatisch installeren (v0.5.1)

Na installatie en configuratie registreert de integratie een eigen dashboard
**Stooklijnanalyse** op `/dewarmte-stooklijn`, zichtbaar in de zijbalk.
Geen SSH, YAML-kopie of `configuration.yaml` nodig. De bestaande vier tabbladen
blijven behouden, inclusief de knop **Herbereken**. Alle andere entiteiten
zijn read-only.

Bij een update wordt uitsluitend het door de integratie beheerde dashboard
vernieuwd. Een dashboard dat al hetzelfde URL-pad gebruikt, wordt niet overschreven.
De integratie verwijdert het dashboard niet bij de-installatie. Pas je het beheerde
dashboard handmatig aan, dan kunnen je wijzigingen bij een volgende update
worden vervangen; maak voor eigen aanpassingen een kopie via de UI.

**Let op:** dit onderdeel gebruikt Home Assistants interne Lovelace-opslag-API.
Test op je HA-versie en controleer bij fouten het logboek onder
`custom_components.dewarmte_stooklijn.dashboard_install`. De stooklijnanalyse
blijft beschikbaar als dashboardinstallatie mislukt.
