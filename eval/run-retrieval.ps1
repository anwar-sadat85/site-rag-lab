# Runs eval/questions.jsonl directly against the search index (no LLM) and writes results to eval/results/.
# Usage (from anywhere):  .\eval\run-retrieval.ps1 -Label baseline
# Needs: search up (search/scripts/up.ps1 also grants you Search Index Data Reader).
# Works in Windows PowerShell 5.1 and PowerShell 7.
param(
    [Parameter(Mandatory = $true)][string]$Label,
    [int]$K = 50,
    [int]$Top = 5,
    [string]$Questions = (Join-Path $PSScriptRoot 'questions.jsonl')
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot '..\agent\scripts\common.ps1')

$s = Get-SearchConfig
Assert-AzLogin $null

Invoke-Python (Join-Path $PSScriptRoot 'run_retrieval.py') @(
    '--endpoint', "https://$($s.SearchServiceName).search.windows.net",
    '--index', "$($s.Prefix)-index",
    '--semantic-config', "$($s.Prefix)-semantic-config",
    '--label', $Label,
    '--questions', $Questions,
    '--out-dir', (Join-Path $PSScriptRoot 'results'),
    '--k', "$K",
    '--top', "$Top"
)
