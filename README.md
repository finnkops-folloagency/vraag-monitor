# Follo vraag-monitor

Meet elke nacht per zoekvraag hoe een klant presteert in Google (en later in AI-engines), en zet dat in de werksheet van de klant. Het doel is rapporteren per individuele vraag: welke vraag stijgt of daalt, welke pagina's erop ranken, en welke actie tot welk effect leidde. Totalen zijn een bijproduct voor de klant.

De monitor draait volledig in GitHub Actions. Er zit geen taalmodel in de nachtelijke run.

## Hoe het werkt

Per **set** (één lijst vragen voor één website, met één werksheet) doet de monitor elke nacht dit:

1. Hij leest het tabblad **PAA vragen**. Vragen met status *Gepauzeerd* slaat hij over.
2. Hij haalt uit Search Console de laatste 28 dagen op en dezelfde 28 dagen 3, 6 en 12 maanden eerder (91, 182 en 364 dagen terug, zodat de weekdagen gelijk blijven).
3. Hij ververst **PAA data**: één rij per vraag, met vertoningen, kliks, positie, de rankende pagina's en het aandeel van elke pagina.
4. Hij schrijft **PAA historie**: per vraag per kalendermaand, zo ver terug als Search Console gaat (16 maanden; alleen volledige maanden).
5. Hij vult in **PAA acties** de lege meetcellen: kliks en positie in de 28 dagen vóór de actie en in de 28 dagen tot 90 dagen erna. Een ingevulde cel wordt nooit overschreven.

De tabbladen **PAA rankings** (dashboard) en **PAA analyse** (rekenblad) rekenen met formules op deze data en worden door de monitor niet aangeraakt.

### Wanneer telt een zoekopdracht mee voor een vraag?

Een zoekopdracht uit Search Console hoort bij een vraag als beide na normalisatie precies dezelfde woorden bevatten. Hoofdletters, leestekens, lidwoorden en een paar vulwoorden tellen niet mee (`matcher.py`). Zo horen "Wat is een goede bellyboat?" en "wat is goede bellyboat" bij elkaar, maar "hoe oud wordt een karper" en "hoe oud worden karpers" niet. Dat is bewust streng: liever een vraag zonder data dan cijfers van een andere vraag.

Search Console laat zeldzame zoekopdrachten weg (anonimisering). Lange vragen hebben daarom vaak geen data. Fase 2 vult dat aan met SERP-posities.

### Rankende pagina's en kannibalisatie

Een pagina telt als rankend vanaf 5% van de vertoningen van een vraag. In *PAA data* staan de top 3 met hun aandeel, het aantal rankende pagina's en het aandeel van de tweede pagina. Het dashboard markeert kannibalisatie vanaf een instelbare drempel. Doelpagina en Top-URL staan allebei als pad (`/vishengels/`), zodat ze vergelijkbaar zijn.

## Een klant of set toevoegen

1. **Werksheet:** kopieer de tabbladen *PAA rankings*, *PAA vragen*, *PAA acties*, *PAA analyse* en *PAA data* uit een bestaande werksheet naar de sheet van de klant (rechtsklik op het tabblad, *Kopiëren naar*). Haal de *Kopie van* uit de namen. Leeg *PAA vragen* en *PAA acties* onder de koprij.
2. **Toegang:** voeg `seo-wachter@follo-planner.iam.gserviceaccount.com` toe als gebruiker (Beperkt) in de Search Console-property van de klant, en deel de werksheet met dat adres als Bewerker. Draait de klant al in de SEO-wachter, dan is Search Console al geregeld.
3. **Set:** kopieer `sets/_voorbeeld.yml` naar `sets/<klant>-<set>.yml`, vul klant, site, property en sheet-ID in en commit. De volgende nacht draait hij mee.

Meerdere sets voor één klant kan op twee manieren: aparte werksheets, of één werksheet met eigen tabbladnamen per set (zie `tabbladen:` in het voorbeeld). Een andere website of property per set kan ook.

### Vragen toevoegen of stoppen

Plak nieuwe vragen onderaan in *PAA vragen* met het volgende vrije Vraag-ID. De volgende nacht worden ze gemeten, met direct 16 maanden historie uit Search Console. Vraag-ID's zijn vast: nooit hernummeren, want alle historie hangt eraan. Een vraag stoppen doe je met de status *Gepauzeerd*.

## Installatie (eenmalig, beheerder)

1. Draai in de Google Cloud Shell:
   ```bash
   bash setup/installeer.sh follo-planner finnkops-folloagency/vraag-monitor
   ```
   Dit geeft deze repo sleutelloos toegang tot het bestaande Follo service account, via een eigen inlogkoppeling naast die van de SEO-wachter.
2. Zet de regel `workload_identity_provider` die het script toont in `installatie.yml` en commit.
3. Test via *Actions*, *Nachtelijke meting*, *Run workflow*, met een set-ID en *Droog draaien* aan.

Er zijn geen GitHub secrets nodig.

## Lokaal proefdraaien

```bash
pip install -e ".[dev]"
vraagmonitor check
pytest -q
GOOGLE_SERVICE_ACCOUNT_JSON="$(cat sleutel.json)" vraagmonitor run fishstorexl-paa --droog
```

## Kosten

Fase 1 gebruikt alleen de Search Console API en de Sheets API: gratis binnen de quota. GitHub Actions valt ruim binnen de gratis minuten.

## Roadmap

1. **Fase 1, Search Console (gebouwd):** vertoningen, kliks, positie, rankende pagina's, historie per maand, actiemeting.
2. **Fase 2, SERP:** posities voor vragen die Search Console niet toont, plus de bronnen in AI Overviews. Vult *Positie* (met *Positiebron* SERP) en *AI Overview citatie*. Instellingen komen onder `serp:` in de set.
3. **Fase 3, GEO:** de vragen periodiek aan ChatGPT, Perplexity en Gemini stellen, te beginnen met prioriteit 1. Vult *GEO mentions*, *GEO citations* en *AI-engines met vermelding*. Instellingen onder `geo:`. Hier is geen terugwerkende historie: hoe eerder het draait, hoe eerder er een vergelijking is.
4. **Actiemeting per URL:** acties zonder Vraag-ID koppelen aan alle vragen waarop die URL rankt of doelpagina is.
5. **Instellen zonder GitHub:** een set aanmaken vanuit een Claude-artifact, zoals de wizard van de SEO-wachter.
