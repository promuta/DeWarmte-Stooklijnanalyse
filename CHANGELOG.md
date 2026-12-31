## 0.6.0
- Nieuwe optie *Warmtepompmodel* (automatisch herkend). Minimale modulatie: ingesteld >
  modelwaarde (MP 2350 W, AO 1400 W) > gemeten, met waarschuwing bij een te hoge meting.
- Pendelen: thermostaatcycli tellen niet meer mee; nieuwe sensoren *Aan-perioden per dag* en
  *Gemiddelde lengte aan-periode*.
- Min./max. aanvoer verschuiven de advieslijn niet meer; *Advies-aanvoer nu* wordt begrensd.
- Nieuwe sensoren *Benodigde aanvoer nu*, *Gemiddeld geleverd vermogen 24 uur* en
  *Warmtevraag huis 24 uur*.
- Dashboard: kaart *Waarom verschillen deze waarden?*, duidelijkere labels (nu vs. gemiddeld)
  en een nieuw tabblad *Uitleg* met werkwijze en woordenlijst.

## 0.5.8
- Dashboard, tab Stooklijn: S1/S2-adviesblok met buitentemperatuur, geadviseerde aanvoer,
  huidige DeWarmte-lijn en wijziging per punt.
- De ontwerptemperatuur (S1) is ook de laagste buitentemperatuur voor het advies; de aparte
  optie *Laagste buitentemperatuur voor advies* uit 0.5.7 vervalt. Het voetpunt (S2) heeft
  geen invloed op de lijn. Had je die optie anders dan de ontwerptemperatuur ingesteld,
  controleer dan de ontwerptemperatuur.

## 0.5.7
- Fix: advieslijn hing af van de gekozen ontwerp- en voetpunttemperatuur (vooral in modus
  *weinig starts*). De lijn wordt nu bepaald over een vast bereik: nieuwe optie *Laagste
  buitentemperatuur voor advies* (standaard −10 °C) tot de stookgrens. Ontwerp- en voetpunt
  zijn alleen nog uitdrukpunten.
- Advieslijn wordt exact berekend in plaats van met een raster van 0,1 K.
- Melding als het advies op min./max. aanvoer wordt begrensd.

## 0.5.6
- Historiegrafieken op het dashboard gebruiken de ingestelde bronsensoren (DeWarmte/Tado),
  zodat ze ook de periode van vóór de installatie van deze integratie tonen.

## 0.5.5
- Sensoren *Gewenste kamertemperatuur (berekening)* (attribuut *bron*: ingesteld of gemeten mediaan)
  en *Gemeten kamertemperatuur (mediaan)*.
- Dashboard toont de kamertemperatuur waarmee gerekend wordt op de tabs Nu, Analyse en Status.

## 0.5.1
- Automatische installatie en updates van read-only dashboard via Lovelace.
- Herbereken-knop behouden; bestaande dashboards worden beschermd.

# Changelog

## 0.8.1
- Advies overal als *Stel in de DeWarmte-app in: S1 … → … · S2 … → …* (nieuwe sensor
  *Stooklijnadvies*, dashboard en logboek). *Advies aanvoer bij ontwerptemp/voetpunt* heten nu
  *Advieslijn bij …* en staan onder Diagnose.
- Knop *Exporteer data*: export van meetdata, leerdata, instellingen (zonder wachtwoorden) en
  analyse naar `/config/dewarmte_stooklijn_export/`. Download via een ondertekende link (1 uur
  geldig) op het dashboard (tab Status) en in een melding.

## 0.8.0
- S1/S2 voor DeWarmte: S1 = ontwerptemperatuur, S2 = waar de lijn de ondergrens tegen pendelen
  bereikt. DeWarmte houdt de aanvoer buiten S1/S2 vast; daardoor zakt hij boven S2 niet meer
  onder de ondergrens. Advies afgerond op de stapgrootte van de DeWarmte-entiteiten.
- Huidige DeWarmte-lijn buiten S1/S2 vlak gerekend.
- Leren: uren met ontdooien en de 2 uur erna tellen niet mee voor de benodigde aanvoer.
- Dashboard: S1/S2-blok met buiten- en aanvoertemperatuur; COP-meter toont 'Niet beschikbaar'
  als de pomp niet draait. Voetpunttemperatuur naar Geavanceerd.

## 0.7.1
- Afgiftesysteem: nieuwe keuze *Gemengd (radiatoren + vloer)*; staat weer onder Analyse.
- Gefitte afgifte-exponent blijft binnen ±0,15 van het gekozen afgiftesysteem.

## 0.7.0
- Datagedreven: afgifte-exponent gefit, anti-pendel-ondergrens uit waargenomen starts per uur,
  benodigde aanvoer per buitentemperatuurband begrensd door metingen; per punt 'gemeten' of 'model'.
- 5-minutenwaarnemingen worden per uur blijvend bewaard (max. 400 dagen).
- Knop *Reset leerdata* (met bevestiging op het dashboard) voor na een fysieke wijziging.
- Instellingen: Analyse bevat alleen nog adviesmodus, pompmodel, gewenste kamertemperatuur, S1 en S2.

## 0.6.1
- Fix: in adviesmodus *weinig starts* trok de anti-pendel-ondergrens de advieslijn tot de
  stookgrens omhoog. De ondergrens geldt nu tot de buitentemperatuur waaronder 95 % van de
  stookuren valt (attribuut `floor_upto` van *Analysestatus*).

## 0.5.0
- Read-only dashboard (4 tabbladen: Nu, Stooklijn, Analyse, Status) met eigen entity_id's.
- 13 live dashboard-sensoren (buiten/binnen/aanvoer/retour, ΔT, warmte- en stroomvermogen in W,
  COP actueel, stooklijn- en advies-aanvoer bij de huidige buitentemperatuur, afwijkingen,
  geschatte warmtevraag) en binaire sensor *Warmtepomp draait*.
- Dashboard-generator die entity_id's uit het entiteitenregister haalt en bedienbare entiteiten weigert.
- Geschikt als HACS/Marketplace custom repository (`hacs.json`, manifest-metadata, CI met hassfest/HACS/tests).
- Engelse vertaling van het configuratiescherm.
- Fix: configuratiescherm gaf `400: Bad Request` door een getalveld zonder eenheid.

## 0.4.2
- Grafiek toont alle dagpunten en continue uren over een instelbare grafiekperiode (standaard stookseizoen).

## 0.4.1
- Advieslijn volgt de benodigde aanvoer, gewogen naar voorkomende buitentemperaturen; adviesmodus *efficiënt* / *weinig starts*.

## 0.4.0
- Stooklijngrafiek als image-entiteit.

## 0.3.0
- Stooklijn-entiteiten en alle parameters instelbaar; secties in het instellingenscherm.

## 0.2.x
- Huidige stooklijn automatisch uit de DeWarmte-integratie (S1/S2); anti-pendel-ondergrens; pendelanalyse.

## 0.1.0
- Eerste versie: warmteverlies, stookgrens, afgifte en stooklijnadvies uit recorder-statistieken.
