# Shared helpers for the agent and eval wrapper scripts. Dot-source it; it defines functions only.
# Works in Windows PowerShell 5.1 and PowerShell 7.

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path

# Loads foundry/scripts/config.ps1 (names only) and returns its $Config.
function Get-FoundryConfig {
    $path = Join-Path $RepoRoot 'foundry\scripts\config.ps1'
    if (-not (Test-Path $path)) {
        throw "Missing $path. Copy foundry\scripts\config.sample.ps1 to config.ps1 and fill it in."
    }
    . $path
    return $Config
}

# Loads search/scripts/config.ps1 (names only) and returns its $Config.
function Get-SearchConfig {
    . (Join-Path $RepoRoot 'search\scripts\config.ps1')
    return $Config
}

function Get-ProjectEndpoint($foundryConfig) {
    return "https://$($foundryConfig.CustomSubDomainName).services.ai.azure.com/api/projects/$($foundryConfig.ProjectName)"
}

# Makes sure the repo's .venv exists with agent/requirements.txt installed, and returns its python.exe.
# Reinstalls only when requirements.txt changes.
function Initialize-Python {
    $venv = Join-Path $RepoRoot '.venv'
    $python = Join-Path $venv 'Scripts\python.exe'
    $requirements = Join-Path $RepoRoot 'agent\requirements.txt'
    $stamp = Join-Path $venv '.requirements.sha256'

    if (-not (Test-Path $python)) {
        Write-Host 'Creating Python virtual environment in .venv...'
        if (Get-Command py -ErrorAction SilentlyContinue) { & py -3 -m venv $venv }
        elseif (Get-Command python -ErrorAction SilentlyContinue) { & python -m venv $venv }
        else { throw 'Python 3 is required (py or python on PATH).' }
        if ($LASTEXITCODE -ne 0) { throw 'Creating .venv failed.' }
    }

    $hash = (Get-FileHash $requirements -Algorithm SHA256).Hash
    if (-not (Test-Path $stamp) -or (Get-Content $stamp -Raw).Trim() -ne $hash) {
        Write-Host 'Installing Python packages from agent\requirements.txt...'
        & $python -m pip install --quiet --disable-pip-version-check -r $requirements
        if ($LASTEXITCODE -ne 0) { throw 'pip install failed.' }
        Set-Content -Path $stamp -Value $hash -Encoding ascii
    }
    return $python
}

# Runs a Python script with the .venv interpreter and stops on a non-zero exit code.
function Invoke-Python {
    param([string]$Script, [string[]]$Arguments)
    $python = Initialize-Python
    & $python $Script @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$(Split-Path $Script -Leaf) failed (exit $LASTEXITCODE)" }
}

# Fails early, with a clear message, if az isn't signed in. The Python scripts use the same sign-in.
function Assert-AzLogin($subscription) {
    if ($subscription) {
        & az account set --subscription $subscription
        if ($LASTEXITCODE -ne 0) { throw "az account set failed. Run az login first." }
    }
    $null = & az account show --query id -o tsv
    if ($LASTEXITCODE -ne 0) { throw 'Not signed in to Azure. Run az login first.' }
}
