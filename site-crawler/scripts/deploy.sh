#!/usr/bin/env bash
# Deploy/refresh the site-crawler infrastructure and image.
#
#   ./scripts/deploy.sh <subscription-id> [env] [location]
#
# 1. First run only: deploys the infrastructure with a placeholder image (the
#    registry has to exist before the image can be pushed to it).
# 2. Builds the image in ACR (az acr build, no local Docker needed).
# 3. Deploys again with the new image tag, so Bicep stays the source of truth.
set -euo pipefail

SUBSCRIPTION_ID="${1:?usage: deploy.sh <subscription-id> [env] [location]}"
ENV_NAME="${2:-dev}"
LOCATION="${3:-australiaeast}"
PREFIX="srl"
RG="rg-${PREFIX}-crawler-${ENV_NAME}"
PARAMS="infra/main.${ENV_NAME}.bicepparam"
PLACEHOLDER="mcr.microsoft.com/k8se/quickstart-jobs:latest"
TAG="$(git rev-parse --short HEAD 2>/dev/null || date +%Y%m%d%H%M%S)"

cd "$(dirname "$0")/.."
az account set --subscription "$SUBSCRIPTION_ID"
az extension add --name containerapp --upgrade --only-show-errors

deploy() {  # $1 = image
  az deployment sub create \
    --name "site-crawler-${ENV_NAME}-$(date +%Y%m%d%H%M%S)" \
    --location "$LOCATION" \
    --template-file infra/main.bicep \
    --parameters "$PARAMS" \
    --parameters location="$LOCATION" environmentName="$ENV_NAME" containerImage="$1" \
    --query properties.outputs -o json
}

if [[ "$(az group exists --name "$RG")" != "true" ]]; then
  echo ">> First deployment: creating infrastructure with placeholder image"
  deploy "$PLACEHOLDER" > /dev/null
fi

ACR_NAME="$(az acr list -g "$RG" --query '[0].name' -o tsv)"
if [[ -z "$ACR_NAME" ]]; then
  echo ">> Registry missing, deploying infrastructure"
  deploy "$PLACEHOLDER" > /dev/null
  ACR_NAME="$(az acr list -g "$RG" --query '[0].name' -o tsv)"
fi
ACR_SERVER="$(az acr show -n "$ACR_NAME" --query loginServer -o tsv)"
IMAGE="${ACR_SERVER}/site-crawler:${TAG}"

echo ">> Building ${IMAGE} in ACR"
az acr build --registry "$ACR_NAME" --image "site-crawler:${TAG}" --image "site-crawler:latest" .

echo ">> Deploying job with ${IMAGE}"
deploy "$IMAGE"

echo ">> Done. Start a crawl with: ./scripts/run-crawl.sh ${ENV_NAME}"
