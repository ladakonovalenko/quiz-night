#!/bin/sh
# One-time Google Cloud setup for Quiz Night on Cloud Run (docs/CLOUD_GUIDE.md, "Your part").
# Run it yourself, in Cloud Shell or with gcloud signed in as the project owner. It
# creates paid resources only where marked [$]. Nothing here is run by CI.
#
#   PROJECT_ID=my-quiz-123 REGION=europe-west1 GITHUB_REPO=owner/quiz-night sh setup.sh
#
# Secrets are read from your terminal (hidden) and go straight into Secret Manager;
# they are never written to a file or passed on the command line.
set -eu

: "${PROJECT_ID:?set PROJECT_ID}"
: "${REGION:?set REGION, e.g. europe-west1}"
: "${GITHUB_REPO:?set GITHUB_REPO as owner/name}"
DB_INSTANCE="${DB_INSTANCE:-quiz-db}"
REPO="${REPO:-quiz-night}"
RUNTIME_SA="quiz-night-run@${PROJECT_ID}.iam.gserviceaccount.com"
DEPLOY_SA="quiz-night-deploy@${PROJECT_ID}.iam.gserviceaccount.com"
POOL=github
PROVIDER=quiz-night

gcloud config set project "$PROJECT_ID"
PROJECT_NUMBER="$(gcloud projects describe "$PROJECT_ID" --format='value(projectNumber)')"

echo "== APIs"
gcloud services enable run.googleapis.com artifactregistry.googleapis.com \
  sqladmin.googleapis.com secretmanager.googleapis.com iamcredentials.googleapis.com \
  sts.googleapis.com

echo "== Artifact Registry (images; storage beyond the free amount is billed) [\$]"
gcloud artifacts repositories create "$REPO" --repository-format=docker \
  --location="$REGION" --description="Quiz Night images" || true

echo "== Cloud SQL: the smallest shared-core Postgres, no high availability [\$]"
gcloud sql instances create "$DB_INSTANCE" --database-version=POSTGRES_16 \
  --region="$REGION" --tier=db-f1-micro --edition=enterprise --storage-size=10 \
  --backup-start-time=03:00 || true
gcloud sql databases create quiz --instance="$DB_INSTANCE" || true
printf 'Password for the database user "quiz" (hidden): '
stty -echo; read -r DB_PASSWORD; stty echo; echo
gcloud sql users create quiz --instance="$DB_INSTANCE" --password="$DB_PASSWORD" 2>/dev/null \
  || gcloud sql users set-password quiz --instance="$DB_INSTANCE" --password="$DB_PASSWORD"

echo "== Service accounts: one runs the app, one deploys it (least privilege)"
gcloud iam service-accounts create quiz-night-run --display-name="Quiz Night runtime" || true
gcloud iam service-accounts create quiz-night-deploy --display-name="Quiz Night deploy (GitHub)" || true
gcloud projects add-iam-policy-binding "$PROJECT_ID" \
  --member="serviceAccount:$RUNTIME_SA" --role=roles/cloudsql.client --condition=None
gcloud projects add-iam-policy-binding "$PROJECT_ID" \
  --member="serviceAccount:$DEPLOY_SA" --role=roles/run.developer --condition=None
gcloud artifacts repositories add-iam-policy-binding "$REPO" --location="$REGION" \
  --member="serviceAccount:$DEPLOY_SA" --role=roles/artifactregistry.writer
# The deployer may start revisions that run as the runtime account, and nothing more.
gcloud iam service-accounts add-iam-policy-binding "$RUNTIME_SA" \
  --member="serviceAccount:$DEPLOY_SA" --role=roles/iam.serviceAccountUser

echo "== Secrets (Secret Manager); only the runtime account can read them"
secret() {
  name="$1"; prompt="$2"
  printf '%s (hidden): ' "$prompt"
  stty -echo; read -r value; stty echo; echo
  gcloud secrets create "$name" --replication-policy=automatic 2>/dev/null || true
  printf '%s' "$value" | gcloud secrets versions add "$name" --data-file=-
  gcloud secrets add-iam-policy-binding "$name" \
    --member="serviceAccount:$RUNTIME_SA" --role=roles/secretmanager.secretAccessor >/dev/null
}
random() { python3 -c 'import secrets; print(secrets.token_urlsafe(48))'; }
for name in quiz-jwt-secret quiz-django-secret-key quiz-metrics-token; do
  gcloud secrets create "$name" --replication-policy=automatic 2>/dev/null || true
  random | tr -d '\n' | gcloud secrets versions add "$name" --data-file=-
  gcloud secrets add-iam-policy-binding "$name" \
    --member="serviceAccount:$RUNTIME_SA" --role=roles/secretmanager.secretAccessor >/dev/null
done
CONNECTION="$PROJECT_ID:$REGION:$DB_INSTANCE"
gcloud secrets create quiz-database-url --replication-policy=automatic 2>/dev/null || true
ENCODED="$(DB_PASSWORD="$DB_PASSWORD" python3 -c 'import os, urllib.parse; print(urllib.parse.quote(os.environ["DB_PASSWORD"], safe=""))')"
printf 'postgresql://quiz:%s@/quiz?host=/cloudsql/%s' "$ENCODED" "$CONNECTION" \
  | gcloud secrets versions add quiz-database-url --data-file=-
gcloud secrets add-iam-policy-binding quiz-database-url \
  --member="serviceAccount:$RUNTIME_SA" --role=roles/secretmanager.secretAccessor >/dev/null
unset DB_PASSWORD ENCODED
secret quiz-redis-url "Redis URL (rediss://... from your Redis provider, or redis://<Memorystore IP>:6379/0)"

echo "== Workload Identity Federation: GitHub Actions of $GITHUB_REPO, branch main only"
gcloud iam workload-identity-pools create "$POOL" --location=global \
  --display-name="GitHub Actions" || true
gcloud iam workload-identity-pools providers create-oidc "$PROVIDER" --location=global \
  --workload-identity-pool="$POOL" --display-name="quiz-night repo" \
  --issuer-uri="https://token.actions.githubusercontent.com" \
  --attribute-mapping="google.subject=assertion.sub,attribute.repository=assertion.repository,attribute.ref=assertion.ref" \
  --attribute-condition="assertion.repository == '$GITHUB_REPO' && assertion.ref == 'refs/heads/main'" || true
gcloud iam service-accounts add-iam-policy-binding "$DEPLOY_SA" \
  --role=roles/iam.workloadIdentityUser \
  --member="principalSet://iam.googleapis.com/projects/$PROJECT_NUMBER/locations/global/workloadIdentityPools/$POOL/attribute.repository/$GITHUB_REPO"

cat <<EOF

Done. Add these as GitHub repository VARIABLES (Settings → Secrets and variables →
Actions → Variables); none of them is a secret:
  GCP_PROJECT_ID        $PROJECT_ID
  GCP_REGION            $REGION
  GCP_WIF_PROVIDER      projects/$PROJECT_NUMBER/locations/global/workloadIdentityPools/$POOL/providers/$PROVIDER
  GCP_DEPLOY_SA         $DEPLOY_SA
  GCP_RUNTIME_SA        $RUNTIME_SA
  GCP_CLOUDSQL_INSTANCE $CONNECTION
  GCP_ARTIFACT_REPO     $REPO
  APP_HOST              quiz-night-$PROJECT_NUMBER.$REGION.run.app   (or your domain)
Then: Actions → "Deploy to Cloud Run" → Run workflow.
EOF
