#!/usr/bin/env bash
# Eenmalig, in de Google Cloud Shell, vanuit de map van deze repo:
#   bash setup/koppelservice.sh
# Zet de koppelservice neer waarmee consultants met hun eigen @folloagency.com-account
# toestemming geven. Halverwege vraagt het script om de Client-ID en het Client-secret van
# de OAuth-client die je in de console aanmaakt (het script vertelt precies hoe). Latere
# wijzigingen in koppeling/ rolt GitHub zelf uit (workflow Koppelservice uitrollen).
set -euo pipefail
PROJECT="${PROJECT:-follo-planner}"
REGIO="${REGIO:-europe-west4}"
SA="seo-wachter@${PROJECT}.iam.gserviceaccount.com"
REGISTER="$(grep '^register_id:' installatie.yml | cut -d'"' -f2)"
DIENST=vraag-monitor-koppeling

gcloud config set project "$PROJECT" >/dev/null
echo "1/4 API's aanzetten…"
gcloud services enable run.googleapis.com secretmanager.googleapis.com cloudbuild.googleapis.com \
  artifactregistry.googleapis.com >/dev/null
NUM="$(gcloud projects describe "$PROJECT" --format='value(projectNumber)')"

echo "2/4 Rechten: het service account beheert de kluis en mag de koppelservice bijwerken vanuit GitHub…"
for ROL in secretmanager.admin run.admin cloudbuild.builds.editor artifactregistry.admin storage.admin \
           serviceusage.serviceUsageConsumer; do
  gcloud projects add-iam-policy-binding "$PROJECT" --member="serviceAccount:${SA}" \
    --role="roles/${ROL}" --condition=None >/dev/null
done
gcloud iam service-accounts add-iam-policy-binding "$SA" --member="serviceAccount:${SA}" \
  --role=roles/iam.serviceAccountUser >/dev/null
# De bouwstraat van Cloud Run bouwt met het standaard compute-account: dat moet de broncode kunnen lezen.
gcloud projects add-iam-policy-binding "$PROJECT" --member="serviceAccount:${NUM}-compute@developer.gserviceaccount.com" \
  --role=roles/run.builder --condition=None >/dev/null
# GitHub (als het service account) mag bouwen met dat compute-account, voor automatisch uitrollen.
gcloud iam service-accounts add-iam-policy-binding "${NUM}-compute@developer.gserviceaccount.com" \
  --member="serviceAccount:${SA}" --role=roles/iam.serviceAccountUser >/dev/null
echo "   even wachten tot de rechten overal gelden…"; sleep 45

echo "3/4 Koppelservice bouwen en starten (duurt een paar minuten)…"
gcloud run deploy "$DIENST" --source koppeling --region "$REGIO" --service-account "$SA" \
  --no-invoker-iam-check --memory 256Mi --max-instances 2 \
  --set-env-vars "GCP_PROJECT=${PROJECT},REGISTER_ID=${REGISTER},DOMEIN=folloagency.com" --quiet
URL="$(gcloud run services describe "$DIENST" --region "$REGIO" --format='value(status.url)')"

cat <<UITLEG

4/4 OAuth-client aanmaken (twee minuten, in de console):
  a. Open https://console.cloud.google.com/auth/overview?project=${PROJECT}
     Nog niet ingesteld? Klik Get started: naam "Follo vraag-monitor", jouw e-mail,
     Audience: Internal, contact: jouw e-mail, Create.
  b. Ga naar Clients, Create client, type Web application, naam "vraag-monitor".
     Authorized redirect URI:  ${URL}/callback
     Klik Create en kopieer Client ID en Client secret.
UITLEG
read -rp "Client ID: " CID
read -rsp "Client secret (wordt niet getoond): " CSEC; echo
printf '{"client_id":"%s","client_secret":"%s"}' "$CID" "$CSEC" > /tmp/vm-client.json
gcloud secrets create vm-oauth-client --replication-policy=automatic --data-file=/tmp/vm-client.json >/dev/null 2>&1 \
  || gcloud secrets versions add vm-oauth-client --data-file=/tmp/vm-client.json >/dev/null
rm -f /tmp/vm-client.json

cat <<KLAAR

Klaar. De koppelservice draait op:
  ${URL}
Controle: ${URL}/gezond moet {"ok": true} tonen. Laat Claude weten dat het klaar is.
KLAAR
