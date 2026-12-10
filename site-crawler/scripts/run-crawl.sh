#!/usr/bin/env bash
# Manually trigger the crawler job and print how to follow it.
#   ./scripts/run-crawl.sh [env]
set -euo pipefail
ENV_NAME="${1:-dev}"
RG="rg-srl-crawler-${ENV_NAME}"
JOB="$(az containerapp job list -g "$RG" --query '[0].name' -o tsv)"

EXEC="$(az containerapp job start -g "$RG" -n "$JOB" --query name -o tsv)"
echo "Started execution: $EXEC"
echo
echo "Status:  az containerapp job execution show -g $RG -n $JOB --job-execution-name $EXEC --query properties.status -o tsv"
echo "History: az containerapp job execution list -g $RG -n $JOB -o table"
echo "Logs (Log Analytics, may lag a few minutes):"
echo "  ContainerAppConsoleLogs_CL | where ContainerJobName_s == '$JOB' | where ContainerGroupName_s startswith '$EXEC' | project TimeGenerated, Log_s | order by TimeGenerated asc"
