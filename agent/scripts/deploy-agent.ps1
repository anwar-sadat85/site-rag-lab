# Creates or updates the Foundry agent from agent/agent.json and agent/instructions.md.
# A new agent version is created only when the definition has changed; otherwise nothing happens.
# Usage (from anywhere):  .\agent\scripts\deploy-agent.ps1
# Needs: foundry deployed (deploy.ps1 -Apply). Search doesn't need to be up to deploy the agent.
# Works in Windows PowerShell 5.1 and PowerShell 7.
$ErrorActionPreference = 'Stop'
. "$PSScriptRoot\common.ps1"

$c = Get-FoundryConfig
Assert-AzLogin $c.Subscription
$endpoint = Get-ProjectEndpoint $c
Write-Host "Project: $endpoint"

Invoke-Python (Join-Path $PSScriptRoot 'deploy_agent.py') @(
    '--project-endpoint', $endpoint,
    '--agent-file', (Join-Path $RepoRoot 'agent\agent.json')
)
