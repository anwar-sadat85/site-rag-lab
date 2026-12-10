# Runs eval/questions.jsonl through the Foundry agent and writes results to eval/results/.
# Usage (from anywhere):  .\eval\run-eval.ps1 -Label baseline [-AgentVersion 3]
# Needs: foundry deployed, search up (search/scripts/up.ps1), agent deployed (deploy-agent.ps1).
# Works in Windows PowerShell 5.1 and PowerShell 7.
param(
    [Parameter(Mandatory = $true)][string]$Label,
    [string]$AgentVersion,
    [string]$Questions = (Join-Path $PSScriptRoot 'questions.jsonl')
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot '..\agent\scripts\common.ps1')

$c = Get-FoundryConfig
Assert-AzLogin $c.Subscription
$agent = Get-Content (Join-Path $RepoRoot 'agent\agent.json') -Raw | ConvertFrom-Json

$arguments = @(
    '--project-endpoint', (Get-ProjectEndpoint $c),
    '--agent-name', $agent.name,
    '--label', $Label,
    '--questions', $Questions,
    '--out-dir', (Join-Path $PSScriptRoot 'results')
)
if ($AgentVersion) { $arguments += @('--agent-version', $AgentVersion) }

Invoke-Python (Join-Path $PSScriptRoot 'run_eval.py') $arguments
