# Follo vraag-monitor

Meet per zoekvraag hoe een klant presteert in Google, en zet alles op één rij per vraag in één tabblad van de klantsheet: de vraag, de metingen, een signaal met toelichting, GA4-omzet van de rankende pagina en het effect van acties. Geen formules en geen dashboards, maar platte data die een consultant kan filteren en een AI-model direct kan lezen.

Eén repo voor alle consultants. Consultants komen nooit in GitHub: ze gebruiken alleen de artifact **Vraag-monitor instellen**.

## Voor consultants

1. Open de artifact *Vraag-monitor instellen* in Claude.
2. Kies de website, plak de URL van de klantsheet en sleep het vragenbestand erin (Ahrefs, AlsoAsked, een PAA-export of een eigen lijst; de vraag- en volumekolom worden herkend).
3. Klik **Starten**. De artifact deelt de sheet met het Follo service account en zet de instellingen in de sheet.
4. Alleen de eerste keer per klant: voeg het service account toe in Search Console (en GA4). De artifact geeft het adres met een kopieerknop en een directe link.

Binnen het uur staat het tabblad **Vraag-monitor** in de sheet, gevuld. Daarna ververst het elke nacht.

Vragen toevoegen kan via de artifact (*Mijn sets*, *Vragen toevoegen*) of door ze onderaan in het tabblad te plakken: de monitor geeft ze een Vraag-ID en meet ze bij de volgende run.

### Het tabblad

| Kopkleur | Wie vult in | Kolommen |
|-|-|-|
| Paars | consultant | Vraag, Zoekvolume, Cluster, Doelpagina, Prioriteit, Status, Actiedatum, Actie, Actie omschrijving |
| Grijs | monitor | Vraag-ID, Signaal, Toelichting, vertoningen, kliks en positie met verschil t.o.v. 3, 6 en 12 maanden, CTR, Top-URL, rankende URL's met aandeel, GA4-sessies en -omzet van de Top-URL, trend per maand, actiemeting en actiehistorie |

Elke kop heeft een notitie met de definitie. De monitor schrijft nooit in paarse kolommen. Sorteren en filteren mag; doe dat liever niet terwijl de meting draait (06:41 en op werkdagen rond kwart over het uur).

**Signalen** (één per vraag, in deze volgorde): *Geen data*, *Weinig data* (overal onder 20 vertoningen), *Kannibalisatie* (2e URL ≥ 20% van de vertoningen), *Doelpagina rankt niet*, *Nieuw*, *Daler* (≤ −20% of ≥ 3 plaatsen verlies t.o.v. 12 maanden), *Stijger* (≥ +30% of ≥ 3 plaatsen winst), *Kans* (positie 4 tot 15), *Stabiel*. Daarnaast *Variant* (zelfde zoekopdrachten als een andere vraag, cijfers tellen daar) en *Gepauzeerd*. Onder 10 kliks vergelijkt de monitor vertoningen in plaats van kliks.

**Acties:** vul Actiedatum, Actie en omschrijving in. De monitor meet kliks en positie in de 28 dagen ervoor en in de 28 dagen tot 90 dagen erna. Een nieuwe actie later? Overschrijf de drie velden; de vorige blijft met zijn effect in *Actiehistorie*.

**Koppeling zoekopdracht en vraag:** een zoekopdracht telt mee als hij na normalisatie dezelfde woorden heeft als de vraag (hoofdletters, leestekens en lidwoorden tellen niet). Search Console laat zeldzame zoekopdrachten weg, dus lange vragen hebben vaak geen data.

## Hoe het werkt

- **Aanmelden = delen.** De artifact zet de instellingen als ontwikkelaarsmetadata in de klantsheet (`vraagmonitor.set`) en deelt de sheet met het service account. De monitor zoekt zelf alle sheets die met hem gedeeld zijn. Er staat geen klantenlijst in deze repo.
- **Status terug.** Na elke run zet de monitor de status in de sheet (`vraagmonitor.status.<set-id>`; de artifact toont die) en in het **Vraag-monitor register** (overzicht voor de beheerder).
- **Meten** draait in GitHub Actions met het Follo service account, nooit met het account van een consultant. Alles blijft werken als iemand vertrekt.

| Onderdeel | Map |
|-|-|
| Sets vinden, meten, status | `src/vraagmonitor/monitor.py` |
| Het tabblad (kolommen, opmaak, lezen en schrijven) | `src/vraagmonitor/tabel.py` |
| Search Console, GA4, signalen, koppeling vraag | `gsc.py`, `ga4.py`, `signalen.py`, `matcher.py` |
| Artifact [Vraag-monitor instellen](https://claude.ai/artifact/R1ZrLev1k4F3s4DZGJx7PR) | `wizard/index.html` |

## Beheer (eenmalig)

1. Cloud Shell: `bash setup/installeer.sh follo-planner finnkops-folloagency/vraag-monitor` (zet ook de Drive- en GA4-API aan).
2. `installatie.yml` bevat het service account, de inlogkoppeling en het ID van het register.
3. Deel de artifact met de organisatie. Consultants hebben de connectoren Google Sheets, Google Drive, Google Search Console en Google Analytics nodig.

Handmatig draaien: *Actions*, *Meting*, *Run workflow* (optioneel één set-ID, optioneel droog).

```bash
pip install -e ".[dev]" && pytest -q
GOOGLE_SERVICE_ACCOUNT_JSON="$(cat sleutel.json)" vraagmonitor sets
GOOGLE_SERVICE_ACCOUNT_JSON="$(cat sleutel.json)" vraagmonitor run <set-id> --droog
```

## Kosten

Search Console-, Sheets-, Drive- en GA4-API: gratis binnen de quota. GitHub Actions: gratis voor een public repo.

## Roadmap

1. **SERP-posities** voor vragen zonder Search Console-data, plus AI Overview-bronnen.
2. **GEO:** mentions en citaties in ChatGPT, Perplexity en Gemini. Nieuwe kolommen komen vanzelf rechts in bestaande tabbladen.
3. **Omzet per vraag** verfijnen: de omzet van de Top-URL verdelen naar aandeel kliks.
