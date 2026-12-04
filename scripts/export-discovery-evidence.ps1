<# Read-only, on-demand evidence export. No scanning, service, credentials or API calls. #>
[CmdletBinding(DefaultParameterSetName='Arp')]
param(
    [Parameter(Mandatory=$true)][string]$Cidr,
    [Parameter(Mandatory=$true)][string]$OutputPath,
    [Parameter(Mandatory=$true,ParameterSetName='Arp')][int]$InterfaceIndex,
    [Parameter(Mandatory=$true,ParameterSetName='Dhcp')][string]$DhcpServer,
    [Parameter(Mandatory=$true,ParameterSetName='Dhcp')][ipaddress]$DhcpScopeId
)
$ErrorActionPreference='Stop'
$parts=$Cidr.Split('/')
if ($parts.Count -ne 2) { throw 'An explicit IPv4 CIDR is required.' }
$networkAddress=[ipaddress]::Parse($parts[0])
$prefix=[int]$parts[1]
if ($networkAddress.AddressFamily -ne [System.Net.Sockets.AddressFamily]::InterNetwork -or $prefix -lt 22 -or $prefix -gt 32) {
    throw 'Only IPv4 scopes with at most 1024 addresses are supported.'
}
function Convert-IpNumber([ipaddress]$Address) {
    $bytes=$Address.GetAddressBytes()
    if ($bytes.Length -ne 4) { throw 'IPv4 required.' }
    return ([uint64]$bytes[0]*16777216+[uint64]$bytes[1]*65536+[uint64]$bytes[2]*256+[uint64]$bytes[3])
}
$blockSize=[uint64][math]::Pow(2,32-$prefix)
$networkNumber=Convert-IpNumber $networkAddress
if (($networkNumber % $blockSize) -ne 0) { throw 'CIDR must use its canonical network address.' }
function In-Scope([string]$Value) {
    $address=$null
    if (-not [ipaddress]::TryParse($Value,[ref]$address) -or $address.AddressFamily -ne [System.Net.Sockets.AddressFamily]::InterNetwork) { return $false }
    $number=Convert-IpNumber $address
    return ($number -ge $networkNumber -and $number -lt ($networkNumber+$blockSize))
}
if (Test-Path -LiteralPath $OutputPath) { throw 'Output already exists; choose a new file to preserve earlier evidence.' }
$observedAt=[datetime]::UtcNow.ToString('o')
if ($PSCmdlet.ParameterSetName -eq 'Arp') {
    $adapter=Get-NetAdapter -Physical | Where-Object { $_.ifIndex -eq $InterfaceIndex -and $_.Status -eq 'Up' }
    if (@($adapter).Count -ne 1) { throw 'Select one Up physical adapter explicitly. Virtual/Docker/WSL adapters are not eligible.' }
    $local=Get-NetIPAddress -InterfaceIndex $InterfaceIndex -AddressFamily IPv4 | Where-Object { In-Scope $_.IPAddress }
    if (-not $local) { throw 'The selected physical adapter has no IPv4 address in the requested CIDR.' }
    $raw=Get-NetNeighbor -InterfaceIndex $InterfaceIndex -AddressFamily IPv4 |
        Where-Object { $_.State -in @('Reachable','Stale','Delay','Probe','Permanent') -and (In-Scope $_.IPAddress) }
    $rows=@($raw | ForEach-Object { @{ip=$_.IPAddress;mac=$_.LinkLayerAddress.Replace('-',':').ToLower()} })
    $source='host.arp';$origin="$env:COMPUTERNAME / $($adapter.Name) / ifIndex $InterfaceIndex"
} else {
    if (-not (In-Scope $DhcpScopeId.ToString())) { throw 'DHCP scope ID must lie inside the requested CIDR.' }
    # Requires the administrator's existing Windows DHCP module and server permissions.
    $raw=Get-DhcpServerv4Lease -ComputerName $DhcpServer -ScopeId $DhcpScopeId |
        Where-Object { $_.AddressState -eq 'Active' -and (In-Scope $_.IPAddress.ToString()) }
    $rows=@($raw | ForEach-Object { @{ip=$_.IPAddress.ToString();mac=$_.ClientId.Replace('-',':').ToLower();hostname=$_.HostName} })
    $source='dhcp.lease';$origin="$DhcpServer / DHCP scope $DhcpScopeId"
}
$rows=@($rows | Where-Object { $_.mac -match '^[0-9a-f]{2}(:[0-9a-f]{2}){5}$' -and $_.mac -ne '00:00:00:00:00:00' -and (([Convert]::ToInt32($_.mac.Substring(0,2),16) -band 1) -eq 0) } | Select-Object -First 1024)
if (-not $rows.Count) { throw 'No valid in-scope MAC/IP cache entries; no output written.' }
$payload=@{source=$source;origin=$origin;observed_at=$observedAt;physical_lan_confirmed=$true;rows=$rows}
$json=ConvertTo-Json -InputObject $payload -Depth 6
$resolvedOutput=$ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($OutputPath)
[System.IO.File]::WriteAllText($resolvedOutput,$json,[System.Text.UTF8Encoding]::new($false))
Write-Output "Exported $($rows.Count) cache observations to $resolvedOutput. Import within 15 minutes and confirm the source in Network Discovery. Cache entries do not prove liveness."
