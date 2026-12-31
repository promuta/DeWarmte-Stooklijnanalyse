# DeWarmte Stooklijnanalyse voor Home Assistant

[![HACS Custom](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://hacs.xyz/docs/faq/custom_repositories)
[![Validate](https://github.com/promuta/DeWarmte-Stooklijnanalyse/actions/workflows/validate.yml/badge.svg)](https://github.com/promuta/DeWarmte-Stooklijnanalyse/actions/workflows/validate.yml)

Een custom integratie die uit je **eigen Home Assistant-meetdata** berekent wat je huis werkelijk
nodig heeft: warmteverlies, stookgrens en afgifte van je radiatoren of vloer. Daaruit volgt een
**onderbouwd stooklijnadvies**, met een stooklijngrafiek en een **read-only dashboard dat
automatisch wordt geïnstalleerd**.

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
| **Dashboard** | Wordt automatisch aangemaakt in de zijbalk (**Stooklijnanalyse**), read-only, 4 tabbladen |
| **Automatisch** | Vindt de stooklijn van de DeWarmte-integratie; rekent opnieuw bij een stooklijnwijziging en elke 6 uur |

---

## Vereisten

- Home Assistant **2024.11** of nieuwer (in gebruik op 2026.12).
- Sensoren met **langetermijnstatistieken** (`state_class: measurement` voor temperatuur/vermogen,
  `total_increasing` voor energie). Controleer onder *Ontwikkelhulpmiddelen → Statistieken*.
- Minimaal **7 volledige dagen** data voor het eerste advies; betrouwbaar na 2–3 weken wisselend weer.
- Aanbevolen: de [DeWarmte-integratie](https://github.com/ronald-willems/dewarmte-homeassistant)
  (voor de huidige stooklijn en de sensoren) en een kamertemperatuursensor (bijv. Tado).

---

## Installatie

1. Open **HACS** (Marketplace) → menu **⋮** → **Aangepaste repositories**.
2. Repository: `https://github.com/promuta/DeWarmte-Stooklijnanalyse`, type **Integratie**.
3. Zoek *DeWarmte Stooklijnanalyse* → **Downloaden**.
4. Herstart Home Assistant.
5. **Instellingen → Apparaten & diensten → Integratie toevoegen → DeWarmte Stooklijnanalyse**
   en doorloop de twee stappen (zie [Configuratie](#configuratie)).

Daarna verschijnt **Stooklijnanalyse** in de zijbalk. Ververs de browser (Ctrl+F5) als je het niet
direct ziet. Updates verschijnen automatisch in HACS; na een update en herstart is ook het
dashboard bijgewerkt.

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
Voor de live-sensoren, *Warmtepomp draait* en de pendeldetectie zijn **warmtevermogen** en
**elektrisch vermogen** nodig.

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

Het instellingenscherm heeft vier secties: *Bronsensoren*, *Ingestelde stooklijn (DeWarmte)*,
*Analyse* en *Geavanceerd*. Bij het toevoegen van de integratie zie je alleen de eerste twee;
de rest stel je daarna in via **Configureren**.

**Analyse**

| Optie | Standaard | Betekenis |
|---|---|---|
| Adviesmodus | Efficiënt | *Efficiënt*: lijn volgt de benodigde aanvoer. *Weinig starts*: lijn blijft boven de anti-pendel-ondergrens |
| Warmtepompmodel | Automatisch | Herkend uit de DeWarmte-entiteiten; bepaalt de standaard minimale modulatie |
| Minimale modulatie | 0 (= modelwaarde) | Laagste continu leverbare warmte. **Pomp MP: 2350 W, Pomp AO: 1400 W**. Is het model onbekend, dan gemeten uit je data (kan te hoog uitvallen) |
| Afgiftesysteem | Radiatoren | Bepaalt exponent *n*: vloer 1,1 · gemengd 1,2 · LT-radiator 1,25 · radiator 1,3 · convector 1,4 (startwaarde; uit je data verfijnd binnen ±0,15) |
| Gewenste kamertemperatuur | 0 (= gemeten mediaan) | Doel voor de berekening |
| Veiligheidsmarge | 1 K | Bij elke benodigde aanvoer opgeteld |
| Ontwerptemperatuur buiten (S1) | −10 °C | Koudste buitentemperatuur waarvoor het advies moet volstaan; tevens het S1-punt in de DeWarmte-app |
| Voetpunttemperatuur buiten (S2) | +15 °C | Het S2-punt waarop de lijn wordt uitgedrukt; geen invloed op de lijn zelf |
| Min. / max. aanvoer advies | 20 / 55 °C | Begrenzen *Advies-aanvoer nu*; S1/S2 blijven de rechte lijn |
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

### Automatisch geïnstalleerd
Bij elke start registreert de integratie zelf een dashboard **Stooklijnanalyse** op
`/dewarmte-stooklijn`, zichtbaar in de zijbalk. Je hoeft niets te kopiëren of in
`configuration.yaml` op te nemen.

- **Juiste entiteiten.** De integratie zoekt haar eigen entiteiten op in het entiteitenregister,
  dus het dashboard werkt ook als Home Assistant andere entity_id's heeft gekozen of je ze hebt hernoemd.
- **Altijd actueel.** Het dashboard wordt bij elke start opnieuw opgebouwd uit het meegeleverde
  template. Na een update van de integratie zie je dus direct de nieuwe versie.
- **Niets in `.storage`.** Er wordt niets in je Home Assistant-opslag geschreven. Verwijder je de
  integratie, dan verdwijnt het dashboard ook.
- **Bestaande dashboards blijven ongemoeid.** Gebruik je zelf al het pad `/dewarmte-stooklijn`,
  dan wordt er niets overschreven en staat er een waarschuwing in het logboek.

### Read-only
Het dashboard gebruikt **alleen entiteiten van deze integratie**: sensoren, één binaire sensor,
de grafiek en de knop **Herbereken**. Er staan geen thermostaat-, `number`-, `select`- of
schakelaar-entiteiten op, dus vanaf het dashboard kun je niets aan de warmtepomp wijzigen.
Het dashboard zelf is ook niet te bewerken: het draait in YAML-modus en opslaan wordt geweigerd.
De generator controleert bij het opbouwen dat er geen bedienbare entiteiten in staan.

### Historie in de grafieken
De historiegrafieken (temperaturen en vermogen) gebruiken de **bronsensoren** die je bij de
integratie hebt ingesteld, zoals de DeWarmte- en Tado-sensoren. Daardoor tonen ze ook de periode
van vóór de installatie van Stooklijnanalyse. Vermogen staat in de grafieken in de eenheid van de
bronsensor (bij DeWarmte kW); de tegels en meters tonen W. Grafieken van berekende waarden
(COP actueel, stooklijn-aanvoer nu, advies en warmtevraag) hebben pas historie vanaf de installatie.
De stooklijngrafiek en de analyse gebruiken altijd al de volledige historie van de bronsensoren.

### Tabbladen

| Tab | Inhoud |
|---|---|
| **Nu** | Buiten/binnen/aanvoer/retour, gewenste kamertemperatuur (berekening), ΔT, geleverde warmte en opgenomen stroom (W), COP-meter, *Warmtepomp draait*, stooklijn en advies bij de huidige buitentemperatuur, grafieken 24 uur |
| **Stooklijn** | **S1/S2-adviesblok** om over te nemen in de DeWarmte-app, stooklijngrafiek, advies vs. ingesteld, S1/S2 uit DeWarmte (alleen tekst), berekende stooklijntabel, **Herbereken**, trend 30 dagen |
| **Analyse** | Warmteverlies, stookgrens, afgifte, gemeten COP, pendelen per buitentemperatuur, trends 7 dagen |
| **Status** | Analysestatus, meldingen, gebruikte data, stooklijnkoppeling |

### Eigen aanpassingen
Wil je het dashboard aanpassen of kaarten in een ander dashboard gebruiken, genereer dan een
YAML-bestand met je eigen entity_id's en gebruik dat als basis:

```bash
python3 /homeassistant/custom_components/dewarmte_stooklijn/dashboard/render_dashboard.py
```

Uitvoer: `/homeassistant/dashboards/dewarmte_stooklijn.yaml`. Plak de inhoud in een nieuw dashboard
via ✏️ → **⋮ → Raw configuratie-editor**. Dat dashboard is van jou en wordt bij updates niet aangeraakt.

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
| Gewenste kamertemperatuur (berekening) | °C | Kamertemperatuur waarmee het advies is berekend; attribuut *bron* = ingesteld of gemeten mediaan |
| Gemeten kamertemperatuur (mediaan) | °C | Mediaan van de gemeten kamertemperatuur in de analyseperiode (diagnose) |
| Stookgrens | °C | Buitentemperatuur waarboven geen warmte nodig is |
| Warmtevraag bij ontwerptemp | W | *H* · (stookgrens − ontwerptemp) |
| Minimale modulatie (+ gemeten) | W | Gebruikte en gemeten minimale modulatie; attribuut *bron* = ingesteld of gemeten |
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

Verschilwaarden (delta's en afwijkingen) staan in °C, maar zonder temperatuurklasse. Zo rekent
Home Assistant ze niet om alsof het absolute temperaturen zijn.

---

## Hoe de integratie is opgebouwd

```
custom_components/dewarmte_stooklijn/
├── __init__.py            setup: coordinator starten, platforms laden, dashboard registreren
├── manifest.json          metadata (domein, versie, afhankelijkheden)
├── const.py               configuratiesleutels en standaardwaarden
├── config_flow.py         instellingenscherm (secties: sensoren, stooklijn, analyse, geavanceerd)
├── discovery.py           vindt de stooklijn-entiteiten van de DeWarmte-integratie
├── coordinator.py         leest recorder-statistieken, leest stooklijn, roept analyse aan; live waarden
├── analysis.py            rekenkern (pure Python, zonder Home Assistant, volledig getest)
├── live.py                live afgeleide waarden (pure Python)
├── chart.py               SVG-stooklijngrafiek (pure Python)
├── sensor.py              analyse- en live-sensoren
├── binary_sensor.py       Warmtepomp draait
├── image.py               Stooklijngrafiek
├── button.py              Herbereken
├── entity.py              gedeelde apparaatinformatie
├── dashboard_install.py   registreert het read-only dashboard in de zijbalk
├── translations/          nl.json, en.json
└── dashboard/
    ├── template.yaml          dashboard met placeholders
    └── render_dashboard.py    vult entity_id's in; ook los te draaien voor eigen dashboards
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
  TPL[dashboard/template.yaml] --> DI[dashboard_install.py]
  SENS & LS & CH --> DI
  DI --> DASH[Read-only dashboard<br/>/dewarmte-stooklijn]
  BTN[Herbereken] --> COORD
```

**Verloop**
1. Bij het starten laadt de integratie haar entiteiten en registreert daarna het dashboard
   (`dashboard_install.py`). Mislukt dat, dan wordt het gelogd en draait de analyse gewoon door.
2. De **coordinator** rekent elke 6 uur, bij een wijziging van een stooklijn-entiteit of via **Herbereken**.
3. Hij haalt de **uurstatistieken** (gemiddelde, minimum, maximum, som) van alle bronsensoren op
   uit de recorder, over de langste van analyse- en grafiekperiode.
4. Hij leest de **ingestelde stooklijn** (S1/S2) uit de DeWarmte-entiteiten.
5. **`analysis.py`** berekent alles (zie hieronder) in een aparte thread, zodat Home Assistant niet hapert.
6. Sensoren en grafiek worden bijgewerkt. De **live-sensoren** volgen daarnaast direct de
   bronsensoren en gebruiken het laatste analyseresultaat (lijnen, warmteverlies).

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
Voor elke buitentemperatuur *t* van de ontwerptemperatuur tot de stookgrens (stap 1 °C):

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

In modus **Weinig starts** is de benodigde aanvoer $\max(T_{aanvoer}(t),\ T_{ondergrens})$, tot de buitentemperatuur waaronder 95 % van de uren met draaiende pomp valt (`floor_upto`). Daarboven stookt de pomp zelden en geldt alleen de benodigde aanvoer.

### 6. Advieslijn
De stooklijn van DeWarmte is een rechte lijn door twee punten, S1 (koud) en S2 (warm). Gezocht wordt
de rechte lijn $L(t)$ die, over het bereik van de **ontwerptemperatuur** (S1, standaard −10 °C) tot
de **stookgrens**:
1. **nergens onder** de benodigde aanvoer komt: $L(t) \ge T_{aanvoer}(t)$ voor alle *t* (stap 1 °C);
2. daarboven **zo weinig mogelijk overschiet**, gewogen naar hoe vaak elke buitentemperatuur voorkomt:

$$\min \sum_t w_t \cdot \big(L(t) - T_{aanvoer}(t)\big), \qquad w_t = 1 + 100 \cdot \frac{\text{uren bij } t}{\text{totaal uren}}$$

Dit is een klein lineair programma; het optimum is een lijn door twee punten van de benodigde
aanvoer en wordt exact bepaald. Boven de stookgrens is geen warmte nodig, dus daar geldt geen eis.

**Ontwerptemperatuur (S1)** heeft twee rollen: het is de koudste buitentemperatuur waarvoor het
advies moet volstaan, en het S1-punt dat je in de DeWarmte-app invult. Een koudere ontwerptemperatuur
geeft dus een lijn die verder doorloopt en vaak iets steiler is. Dat is bewust: onder S1 is de lijn
niet meer gegarandeerd voldoende.

**Voetpunt (S2)** heeft geen invloed op de lijn. Het is alleen het tweede punt waarop de lijn wordt
uitgedrukt. Kies je +10 in plaats van +15, dan krijg je dezelfde lijn in andere getallen. Houd de
standaard −10/+15 aan, tenzij de DeWarmte-app andere punten vraagt. Valt het advies bij een punt
onder de minimale of boven de maximale aanvoer, dan wordt de waarde daar begrensd en verschijnt er
een melding.

### 7. Huidige stooklijn
- Uit DeWarmte: lijn door $(S1_{buiten}, S1_{aanvoer})$ en $(S2_{buiten}, S2_{aanvoer})$,
  uitgedrukt bij ontwerp- en voetpunt. In vaste-aanvoermodus: de vaste temperatuur.
- Reserve: regressie van de *Target Temperature*-sensor, daarna van de gemeten aanvoer
  (alleen indicatief: thermostaat-uit en pendelen drukken de gemeten aanvoer).

### 8. Pendelanalyse
Een **aan-periode** is een reeks aaneengesloten uren waarin de pomp draaide.
- Bevat een aan-periode minstens één uur waarin de pomp het hele uur draaide, dan is het een
  normale cyclus: de thermostaat zet de pomp na uren draaien uit. Het start- en stopuur tellen dan
  **niet** als pendelen.
- **Pendeluren** zijn uren in aan-perioden zonder één volledig uur (kort aan en uit), en volle uren
  waarin aanvoer en retour vrijwel gelijk zijn (ΔT < 0,5 K).
- *Aan-perioden per dag* en *Gemiddelde lengte aan-periode* geven het ritme van de pomp. Starts
  binnen één uur zijn in uurstatistieken niet te zien; het aantal is daarom een ondergrens.

### 8b. Leren uit metingen (vanaf 0.7.0)
Het fysische model (stap 2–5) is de basis; waar metingen zijn, gaan die voor.
- **Afgifte-exponent** *n*: gefit met $\ln P = \ln K + n \ln \Delta T$ op uren met continu draaiende
  pomp (minimaal 30 uren, begrensd op 1,0–1,6). Anders de waarde van het afgiftesysteem.
- **Ondergrens tegen pendelen**: uit 5-minutendata wordt per uur geteld hoe vaak de pomp start.
  Zijn er pendeluren (≥ 2 starts), dan is de ondergrens het 90e percentiel van de aanvoer in die
  uren + 0,5 K. Pendelt de pomp niet, dan hooguit de laagste aanvoer waarbij hij rustig draaide.
  Zonder metingen: het model met de minimale modulatie.
- **Benodigde aanvoer per band van 2 °C**: draaide de pomp het hele uur en bleef de kamer op
  temperatuur, dan was die aanvoer genoeg (bovengrens, 25e percentiel). Zakte de kamer weg, dan
  was hij te laag (ondergrens). Banden met minstens 6 uur metingen heten *gemeten*, de rest *model*.
- Waarnemingen worden per uur bewaard in `.storage` (max. 400 dagen), omdat Home Assistant
  5-minutendata zelf maar ~10 dagen bewaart.
- **Reset leerdata** wist die waarnemingen en laat de analyse alleen nog data vanaf dat moment
  gebruiken. Gebruik dit na een fysieke wijziging (radiatoren, isolatie, andere pomp), niet na een
  stooklijnwijziging: metingen bij een andere stooklijn blijven gewoon bruikbaar.

### 8c. S1 en S2 voor DeWarmte (vanaf 0.8.0)
DeWarmte volgt de stooklijn alleen **tussen** S1 en S2. Kouder dan S1 en warmer dan S2 blijft de
aanvoer gelijk aan die van het punt. De integratie kiest de punten op de advieslijn:
- **S1** = ontwerptemperatuur (standaard −10 °C). Wil je dat de lijn bij nog kouder weer doorloopt,
  zet de ontwerptemperatuur lager.
- **S2** = de buitentemperatuur waar de advieslijn de ondergrens tegen pendelen bereikt. Daarboven
  blijft de aanvoer op de ondergrens: de pomp kan zijn minimale vermogen kwijt en maakt lange
  runs in plaats van kort aan/uit. Bereikt de lijn de ondergrens pas boven de stookgrens, dan
  ligt S2 op de stookgrens.
- Buitentemperaturen worden naar de koude kant afgerond en aanvoertemperaturen naar boven, op de
  stapgrootte van de DeWarmte-entiteiten, zodat de ingestelde lijn nergens onder het advies komt.

**Ontdooien.** Uren waarin de pomp draait maar geen warmte levert (warmte ≤ 0 of aanvoer onder
retour) en de 2 uur erna tellen niet mee om de benodigde aanvoer per buitentemperatuur te bepalen:
een koude kamer na ontdooien zegt niets over de stooklijn. Het warmteverlies gebruikt de gemeten
kamertemperatuur per dag en blijft daardoor kloppen, ook als de kamer afkoelt.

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
3. Pas de stooklijn in stappen van **1–2 °C** aan in de DeWarmte-app en wacht **2–3 dagen**.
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
- De automatische dashboardregistratie gebruikt interne onderdelen van Home Assistant (Lovelace).
  Na een grote Home Assistant-update kan die tijdelijk niet werken; de analyse en sensoren blijven
  dan gewoon beschikbaar.

---

## Probleemoplossing

| Symptoom | Oplossing |
|---|---|
| Geen **Stooklijnanalyse** in de zijbalk | Home Assistant volledig herstarten, browser verversen (Ctrl+F5) en het logboek controleren (zie hieronder) |
| Logmelding *er bestaat al een dashboard op /dewarmte-stooklijn* | Je hebt zelf een dashboard op dat pad; geef dat een ander pad |
| Vreemd advies | Druk op **Exporteer data** (tab *Status*), download het bestand via de link en voeg het toe aan je vraag of issue. Het bevat geen wachtwoorden |
| Status *onvoldoende data* | Zie attribuut `messages` van *Analysestatus*; meestal te weinig dagen |
| *Geen statistieken voor …* | Sensor mist `state_class`; zie *Ontwikkelhulpmiddelen → Statistieken* |
| Huidige lijn klopt niet | Controleer de koppeling (tab *Status*) en de sectie *Ingestelde stooklijn* |
| Minimale modulatie wordt niet gebruikt | Attribuut *bron* van *Minimale modulatie* moet `ingesteld` zijn; zet de waarde onder Configureren → Analyse |
| Live-waarden *onbekend* | Warmtevermogen en elektrisch vermogen moeten als **vermogen**sensor zijn ingesteld |
| Melding *eenheid gewijzigd* in Statistieken | Na een eenheidswijziging de oude statistieken **verwijderen**, niet omrekenen |

Logboek van de dashboardinstallatie bekijken (SSH):
```bash
ha core logs --lines 3000 | grep -A 25 "dashboard_install" | tail -40
```

Uitgebreide logging:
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
| `test_curve_invariance.py` | Voetpunt zonder invloed op de lijn; ontwerptemperatuur bepaalt het bereik; nooit onder de benodigde aanvoer; begrenzing gemeld |
| `test_dashboard_s1s2.py` | S1/S2-adviesblok: eerste kaart op tab Stooklijn, juiste tabel, terugval zonder advies |
| `test_config_flow.py` | Instellingenscherm, stooklijn-detectie, regressie HTTP 400 |
| `test_dashboard.py` | Dashboard read-only, entiteitenlijst gelijk aan de code |

CI (GitHub Actions) draait de tests, **hassfest** en de **HACS-validatie** bij elke push.
De automatische dashboardregistratie wordt niet in CI getest, alleen in een draaiende Home Assistant.

Voor AI-codeerassistenten staan de onderhoudsregels in [`AGENTS.md`](AGENTS.md)
(en [`CLAUDE.md`](CLAUDE.md) voor Claude Code).

**Nieuwe versie uitbrengen**
1. Verhoog `version` in `custom_components/dewarmte_stooklijn/manifest.json` en vul `CHANGELOG.md` aan.
2. Commit en push; wacht tot *Validate* groen is.
3. GitHub → **Releases → Draft a new release** → tag `v<versie>` (bijv. `v0.5.4`) → **Publish**.
   De workflow *Release check* controleert dat tag en manifest overeenkomen.

HACS biedt de nieuwe release daarna als update aan.

---

## Licentie
MIT – zie [LICENSE](LICENSE). Geen officiële software van DeWarmte; gebruik op eigen risico.
