param(
    [ValidateSet('Setup', 'Start', 'Status', 'Stop')]
    [string]$Action = 'Start',
    [switch]$ResetCredentials
)

$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$privateDir = Join-Path $projectRoot 'data/chatgpt-tunnel'
$idFile = Join-Path $privateDir 'tunnel-id.txt'
$keyFile = Join-Path $privateDir 'runtime.key'
$mcpAuthorizationFile = Join-Path $privateDir 'mcp-authorization.key'
$previousTunnelId = $env:NETOPS_TUNNEL_ID
$composeArgs = @('compose', '-f', 'compose.yaml')

Push-Location $projectRoot
try {
    if ($Action -in @('Setup', 'Start')) {
        $envFile = Join-Path $projectRoot '.env'
        if (!(Test-Path -LiteralPath $envFile)) {
            throw 'Create .env from .env.example and configure the core services first.'
        }
        New-Item -ItemType Directory -Path $privateDir -Force | Out-Null
        if (!(Test-Path -LiteralPath $mcpAuthorizationFile)) {
            $randomBytes = New-Object byte[] 48
            $randomSource = [Security.Cryptography.RandomNumberGenerator]::Create()
            try { $randomSource.GetBytes($randomBytes) } finally { $randomSource.Dispose() }
            $mcpToken = [Convert]::ToBase64String($randomBytes).TrimEnd('=').Replace('+','-').Replace('/','_')
            [IO.File]::WriteAllText($mcpAuthorizationFile, 'Bearer ' + $mcpToken)
            $mcpToken = $null
        }
        if ($ResetCredentials -or !(Test-Path -LiteralPath $idFile)) {
            $tunnelId = (Read-Host 'Paste Tunnel ID from OpenAI Platform').Trim()
            if ($tunnelId -notmatch '^tunnel_(?:[a-z0-9]{4}_)?[a-z0-9]{32}$') {
                throw 'Invalid Tunnel ID. Copy the complete ID from Platform.'
            }
            [IO.File]::WriteAllText($idFile, $tunnelId)
        }
        if ($ResetCredentials -or !(Test-Path -LiteralPath $keyFile)) {
            $secureKey = Read-Host 'Paste OpenAI runtime API key (hidden)' -AsSecureString
            $keyPointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secureKey)
            try {
                $runtimeKey = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($keyPointer).Trim()
                if (!$runtimeKey.StartsWith('sk-') -or $runtimeKey -match '\s') {
                    throw 'Invalid OpenAI API key. No key was saved.'
                }
                [IO.File]::WriteAllText($keyFile, $runtimeKey)
            } finally {
                $runtimeKey = $null
                [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($keyPointer)
                $secureKey.Dispose()
            }
        }
    }

    if (Test-Path -LiteralPath $idFile) {
        $env:NETOPS_TUNNEL_ID = [IO.File]::ReadAllText($idFile).Trim()
    }
    if ($Action -in @('Setup', 'Start')) {
        if ($env:NETOPS_TUNNEL_ID -notmatch '^tunnel_(?:[a-z0-9]{4}_)?[a-z0-9]{32}$') {
            throw 'Invalid saved Tunnel ID. Run with -ResetCredentials to replace it.'
        }
        # Persist only the non-secret ID so plain docker compose up works in a fresh shell.
        $envText = [IO.File]::ReadAllText($envFile)
        $idLine = 'NETOPS_TUNNEL_ID=' + $env:NETOPS_TUNNEL_ID
        if ([regex]::IsMatch($envText, '(?m)^NETOPS_TUNNEL_ID=.*$')) {
            $envText = [regex]::Replace($envText, '(?m)^NETOPS_TUNNEL_ID=[^\r\n]*', $idLine)
        } else {
            $envText = $envText.TrimEnd([char[]]"`r`n") + "`r`n" + $idLine + "`r`n"
        }
        [IO.File]::WriteAllText($envFile, $envText)
    }
    switch ($Action) {
        'Setup' {
            Write-Host 'ChatGPT settings saved. Services were not started.'
            Write-Host 'Start all services: docker compose up -d --build --wait'
            Write-Host 'Stop and remove all containers: docker compose down'
        }
        'Start' {
            & docker @composeArgs up -d --build --wait
            if ($LASTEXITCODE -ne 0) { throw 'Could not start the NetOps stack.' }
            Write-Host 'Stack started. This does not yet confirm OpenAI connectivity.'
            Write-Host 'Open http://localhost:8012/ui and confirm readiness and active polling.'
        }
        'Status' {
            & docker @composeArgs ps chatgpt-mcp chatgpt-tunnel
            if ($LASTEXITCODE -ne 0) { throw 'Could not inspect the tunnel container.' }
            Write-Host 'Local status: http://localhost:8012/ui'
        }
        'Stop' {
            & docker @composeArgs stop chatgpt-tunnel chatgpt-mcp
            if ($LASTEXITCODE -ne 0) { throw 'Could not stop the tunnel container.' }
        }
    }
} finally {
    $env:NETOPS_TUNNEL_ID = $previousTunnelId
    Pop-Location
}
