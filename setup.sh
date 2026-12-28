#!/bin/sh
# Run once, in Cloud Shell. After this, GitHub Actions can deploy without a key file.
set -eu
PROJECT=$1        # your project id
REPO=$2           # your-name/handbook-gateway
REGION=asia-southeast2
NUMBER=$(gcloud projects describe "$PROJECT" --format='value(projectNumber)')
gcloud config set project "$PROJECT"

gcloud services enable run.googleapis.com artifactregistry.googleapis.com \
  iamcredentials.googleapis.com sts.googleapis.com secretmanager.googleapis.com

# where the images live; keep the last three, delete the rest
gcloud artifacts repositories create apps --repository-format=docker --location=$REGION
echo '[{"name":"keep3","action":{"type":"Keep"},"mostRecentVersions":{"keepCount":3}},
{"name":"old","action":{"type":"Delete"},"condition":{"olderThan":"1d"}}]' > policy.json
gcloud artifacts repositories set-cleanup-policies apps --location=$REGION --policy=policy.json

# two identities: one deploys, one runs. The running one gets no rights in the project.
gcloud iam service-accounts create deployer
gcloud iam service-accounts create gateway-run
DEPLOYER=deployer@$PROJECT.iam.gserviceaccount.com
RUNNER=gateway-run@$PROJECT.iam.gserviceaccount.com
sleep 10

gcloud projects add-iam-policy-binding "$PROJECT" --member="serviceAccount:$DEPLOYER" --role=roles/run.developer --condition=None > /dev/null
gcloud artifacts repositories add-iam-policy-binding apps --location=$REGION --member="serviceAccount:$DEPLOYER" --role=roles/artifactregistry.writer > /dev/null
gcloud iam service-accounts add-iam-policy-binding "$RUNNER" --member="serviceAccount:$DEPLOYER" --role=roles/iam.serviceAccountUser > /dev/null

# trust GitHub, but only this repository
gcloud iam workload-identity-pools create github --location=global
gcloud iam workload-identity-pools providers create-oidc github --location=global --workload-identity-pool=github \
  --issuer-uri=https://token.actions.githubusercontent.com \
  --attribute-mapping=google.subject=assertion.sub,attribute.repository=assertion.repository \
  --attribute-condition="assertion.repository == '$REPO' && assertion.ref == 'refs/heads/main'"
gcloud iam service-accounts add-iam-policy-binding "$DEPLOYER" --role=roles/iam.workloadIdentityUser \
  --member="principalSet://iam.googleapis.com/projects/$NUMBER/locations/global/workloadIdentityPools/github/attribute.repository/$REPO" > /dev/null

# the customers' keys: made here, stored in Secret Manager, never in GitHub
printf '%s:acme:6000:8,%s:tiny:600:2' "$(openssl rand -hex 16)" "$(openssl rand -hex 16)" |
  gcloud secrets create tenants --data-file=-
gcloud secrets add-iam-policy-binding tenants --member="serviceAccount:$RUNNER" --role=roles/secretmanager.secretAccessor > /dev/null

echo "DONE. Project number: $NUMBER"
