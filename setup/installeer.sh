#!/usr/bin/env bash
# Eenmalig, in de gratis Google Cloud Shell. Geeft deze repo sleutelloos toegang tot het
# bestaande Follo service account (hetzelfde als de SEO-wachter), zodat klanten maar één
# adres hoeven toe te voegen in Search Console en hun sheet maar met één adres delen.
#
#   bash setup/installeer.sh <gcp-project-id> <github-eigenaar/repo> [service-account-e-mail]
#   bash setup/installeer.sh follo-planner finnkops-folloagency/vraag-monitor
set -euo pipefail
PROJECT="${1:?gebruik: installeer.sh <gcp-project-id> <github-eigenaar/repo> [service-account-e-mail]}"
REPO="${2:?geef de GitHub-repo op, bijvoorbeeld finnkops-folloagency/vraag-monitor}"
SA="${3:-seo-wachter@${PROJECT}.iam.gserviceaccount.com}"
POOL=github
PROVIDER=vraag-monitor

gcloud config set project "$PROJECT" >/dev/null
echo "API's aanzetten…"
gcloud services enable searchconsole.googleapis.com sheets.googleapis.com drive.googleapis.com analyticsdata.googleapis.com iamcredentials.googleapis.com sts.googleapis.com >/dev/null

if ! gcloud iam service-accounts describe "$SA" >/dev/null 2>&1; then
  echo "Service account aanmaken…"
  gcloud iam service-accounts create "${SA%%@*}" --display-name="Follo SEO-tools" >/dev/null
fi
if ! gcloud iam workload-identity-pools describe "$POOL" --location=global >/dev/null 2>&1; then
  echo "Identiteitspool voor GitHub aanmaken…"
  gcloud iam workload-identity-pools create "$POOL" --location=global --display-name="GitHub Actions" >/dev/null
fi
if ! gcloud iam workload-identity-pools providers describe "$PROVIDER" --location=global \
     --workload-identity-pool="$POOL" >/dev/null 2>&1; then
  echo "GitHub als inlogbron toevoegen (alleen repo $REPO)…"
  gcloud iam workload-identity-pools providers create-oidc "$PROVIDER" --location=global \
    --workload-identity-pool="$POOL" \
    --issuer-uri="https://token.actions.githubusercontent.com" \
    --attribute-mapping="google.subject=assertion.sub,attribute.repository=assertion.repository" \
    --attribute-condition="assertion.repository=='${REPO}'" >/dev/null
fi
NUM="$(gcloud projects describe "$PROJECT" --format='value(projectNumber)')"
gcloud iam service-accounts add-iam-policy-binding "$SA" \
  --role=roles/iam.workloadIdentityUser \
  --member="principalSet://iam.googleapis.com/projects/${NUM}/locations/global/workloadIdentityPools/${POOL}/attribute.repository/${REPO}" \
  >/dev/null

cat <<OUT

Klaar. Zet deze twee regels in installatie.yml en commit:
service_account_email: "${SA}"
workload_identity_provider: "projects/${NUM}/locations/global/workloadIdentityPools/${POOL}/providers/${PROVIDER}"
OUT
