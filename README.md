# Follo vraag-monitor

Meet per zoekvraag hoe een klant presteert in Google, en zet alles op één rij per vraag in één tabblad van de klantsheet: de vraag, de metingen, een signaal met toelichting, GA4-omzet van de rankende pagina en het effect van acties. Geen formules en geen dashboards, maar platte data die een consultant kan filteren en een AI-model direct kan lezen.

Eén repo voor alle consultants. Consultants komen nooit in GitHub: ze gebruiken alleen de artifact **Vraag-monitor instellen**.

## Voor consultants

1. Open de artifact *Vraag-monitor instellen* in Claude.
2. Kies de website, plak de URL van de klantsheet en sleep het vragenbestand erin (Ahrefs, AlsoAsked, een PAA-export of een eigen lijst; de vraag- en volumekolom worden herkend).
3. Klik **Starten**, daarna **Activeer met mijn Google-account**. De eerste keer vraagt Google om toestemming; daarna is het één klik.

De monitor meet met het eigen @folloagency.com-account van de consultant: het account dat de klant al toegang gaf in Search Console en GA4. Er komt niets bij de klant bij.

Direct na het activeren laat de artifact zien of jouw account bij de sheet, Search Console en GA4 kan, met de oplossing als iets ontbreekt. Meteen daarna start een meting voor alleen die set; binnen een kwartier staat het tabblad **Vraag-monitor** gevuld. Daarna ververst het elke nacht om 05:00.

Vragen toevoegen kan via de artifact (*Mijn sets*, *Vragen toevoegen*) of door ze onderaan in het tabblad te plakken: de monitor geeft ze een Vraag-ID en meet ze bij de volgende run.

### Het tabblad

| Kopkleur | Wie vult in | Kolommen |
|-|-|-|
| Paars | consultant | Vraag, Zoekvolume, Cluster, Doelpagina, Prioriteit, Status, Actiedatum, Actie, Actie omschrijving |
| Grijs | monitor | Vraag-ID, Signaal, Toelichting, vertoningen, kliks en positie met verschil t.o.v. 3, 6 en 12 maanden, CTR, Top-URL, rankende URL's met aandeel, GA4-sessies en -omzet van de Top-URL, trend per maand, actiemeting en actiehistorie |

Elke kop heeft een notitie met de definitie. De monitor schrijft nooit in paarse kolommen. Sorteren en filteren mag; doe dat liever niet terwijl de meting draait (rond 05:00; vragen die je overdag toevoegt, worden dan meegenomen).

**Signalen** (één per vraag, in deze volgorde): *Geen data*, *Weinig data* (overal onder 20 vertoningen), *Kannibalisatie* (2e URL ≥ 20% van de vertoningen), *Doelpagina rankt niet*, *Nieuw*, *Daler* (≤ −20% of ≥ 3 plaatsen verlies t.o.v. 12 maanden), *Stijger* (≥ +30% of ≥ 3 plaatsen winst), *Kans* (positie 4 tot 15), *Stabiel*. Daarnaast *Variant* (zelfde zoekopdrachten als een andere vraag, cijfers tellen daar) en *Gepauzeerd*. Onder 10 kliks vergelijkt de monitor vertoningen in plaats van kliks.

**Acties:** vul Actiedatum, Actie en omschrijving in. De monitor meet kliks en positie in de 28 dagen ervoor en in de 28 dagen tot 90 dagen erna. Een nieuwe actie later? Overschrijf de drie velden; de vorige blijft met zijn effect in *Actiehistorie*.

**Koppeling zoekopdracht en vraag:** een zoekopdracht telt mee als hij na normalisatie dezelfde woorden heeft als de vraag (hoofdletters, leestekens en lidwoorden tellen niet). Search Console laat zeldzame zoekopdrachten weg, dus lange vragen hebben vaak geen data.

## Hoe het werkt

- **Activeren = toestemming geven.** De artifact zet de vragen en instellingen in de klantsheet en stuurt de consultant naar de **koppelservice** (map `koppeling/`, Cloud Run). Daar logt hij in met Google. De service bewaart zijn toestemming (refresh token) versleuteld in Google Secret Manager, test meteen de toegang tot sheet, Search Console en GA4 (uitkomst als metadata `vraagmonitor.koppeling.<set-id>` in de sheet, die de artifact toont) en zet de set in het **Vraag-monitor register**. Er staat geen klantenlijst in deze repo.
- **Meten** draait in GitHub Actions. Per set haalt de monitor de toestemming van de eigen consultant uit de kluis en meet daarmee Search Console, GA4 en de sheet. Het Follo service account komt alleen bij het register en de kluis, nooit bij klanten. Sets worden met vier tegelijk gemeten. Trekt iemand zijn toestemming in of verdwijnt het account, dan meldt de monitor "Koppeling verlopen" en toont de artifact de knop Activeer opnieuw.
- **Status terug.** Na elke run staat de status in de sheet (`vraagmonitor.status.<set-id>`; de artifact toont die) en in het register (kolom L t/m S).
- **Een consultant vertrekt?** Een collega activeert de set opnieuw met zijn eigen account (Mijn sets, Koppeling vernieuwen) en past in het register de e-mail aan.

| Onderdeel | Map |
|-|-|
| Sets uit het register, meten, status | `src/vraagmonitor/monitor.py` |
| Toestemming per consultant | `src/vraagmonitor/kluis.py`, `koppeling/app.py` |
| Het tabblad (kolommen, opmaak, lezen en schrijven) | `src/vraagmonitor/tabel.py` |
| Search Console, GA4, signalen, koppeling vraag | `gsc.py`, `ga4.py`, `signalen.py`, `matcher.py` |
| Artifact [Vraag-monitor instellen](https://claude.ai/artifact/R1ZrLev1k4F3s4DZGJx7PR) | `wizard/index.html` |

## Beheer (eenmalig)

1. Cloud Shell: `bash setup/installeer.sh follo-planner finnkops-folloagency/vraag-monitor` (inloggen van GitHub bij Google).
2. Cloud Shell, vanuit de repo: `bash setup/koppelservice.sh` (koppelservice, kluis en OAuth-client; het script legt de twee consoleklikken uit).
3. De artifact gebruikt het vaste adres `https://vraag-monitor-koppeling-631039866491.europe-west4.run.app` (`KOPPEL` in `wizard/index.html`). Wijzigingen rolt GitHub daarna zelf uit (workflow *Uitrollen naar Google Cloud*): de koppelservice en de Cloud Run Job `vraag-monitor-meting`, die de koppelservice start om een nieuwe set direct te meten.
4. `installatie.yml` bevat het service account, de inlogkoppeling, het project en het ID van het register.
5. Deel de artifact met de organisatie. Consultants hebben de connectoren Google Sheets, Google Search Console en Google Analytics nodig.

Handmatig draaien: *Actions*, *Meting*, *Run workflow* (optioneel één set-ID, optioneel droog).

```bash
pip install -e ".[dev]" && pytest -q
GOOGLE_SERVICE_ACCOUNT_JSON="$(cat sleutel.json)" vraagmonitor sets
GOOGLE_SERVICE_ACCOUNT_JSON="$(cat sleutel.json)" vraagmonitor run <set-id> --droog
```

## Kosten

Search Console-, Sheets- en GA4-API: gratis binnen de quota. Cloud Run: gratis binnen het gratis gebruik. Secret Manager: circa € 0,06 per consultant per maand. GitHub Actions: gratis voor een public repo.

## Roadmap

1. **SERP-posities** voor vragen zonder Search Console-data, plus AI Overview-bronnen.
2. **GEO:** mentions en citaties in ChatGPT, Perplexity en Gemini. Nieuwe kolommen komen vanzelf rechts in bestaande tabbladen.
3. **Omzet per vraag** verfijnen: de omzet van de Top-URL verdelen naar aandeel kliks.
