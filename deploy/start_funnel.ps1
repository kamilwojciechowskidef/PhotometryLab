# Public activation is intentionally an explicit operator action, never Compose startup.
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
$approvalPath = Join-Path $PSScriptRoot 'private/funnel-approval.json'
$reportPath = Join-Path $PSScriptRoot 'private/funnel-security-report.json'
if (!(Test-Path -LiteralPath $approvalPath) -or !(Test-Path -LiteralPath $reportPath)) {
    throw 'Missing private approval or completed gateway security report.'
}
$approval = Get-Content -LiteralPath $approvalPath -Raw | ConvertFrom-Json
foreach ($key in @('securityAccepted', 'dataRightsConfirmed', 'databaseExposureChecked', 'publishApproved')) {
    if ($approval.$key -ne $true) { throw "Required approval missing: $key" }
}
$report = Get-Content -LiteralPath $reportPath -Raw | ConvertFrom-Json
if ($report.result -ne 'PASS') { throw 'Gateway security tests have not passed.' }
if ((Get-FileHash -LiteralPath 'deploy/Caddyfile.funnel' -Algorithm SHA256).Hash.ToLowerInvariant() -ne $report.config_sha256) {
    throw 'Gateway config changed after security tests; repeat them.'
}
if ((Get-FileHash -LiteralPath $report.users_file -Algorithm SHA256).Hash.ToLowerInvariant() -ne $report.users_sha256) {
    throw 'Credentials changed after security tests; repeat them.'
}
if ($report.test_only -ne $false) { throw 'Test-only credentials are not approved for public deployment.' }
$docker = Get-Command docker.exe -ErrorAction SilentlyContinue
if ($docker) { $dockerPath = $docker.Source }
else { $dockerPath = Join-Path $env:LOCALAPPDATA 'Programs\DockerDesktop\resources\bin\docker.exe' }
if (!(Test-Path -LiteralPath $dockerPath)) { throw 'Docker CLI is unavailable.' }
foreach ($check in @(
    @{ Path = '/run/secrets/funnel_users'; Hash = $report.users_sha256 },
    @{ Path = '/etc/caddy/Caddyfile'; Hash = $report.config_sha256 }
)) {
    $currentHash = & $dockerPath exec photometrylab-auth-gateway-1 sha256sum $check.Path
    if ($LASTEXITCODE -ne 0 -or ($currentHash -split '\s+')[0] -ne $check.Hash) {
        throw 'Running gateway differs from the accepted configuration/credentials.'
    }
}
# Only the explicitly tested loopback gateway is eligible; raw Streamlit is never a target.
$tailscale = Get-Command tailscale.exe -ErrorAction SilentlyContinue
if (!$tailscale) {
    $tailscalePath = 'C:\Program Files\Tailscale\tailscale.exe'
    if (!(Test-Path -LiteralPath $tailscalePath)) { throw 'Install/login to Tailscale first.' }
} else { $tailscalePath = $tailscale.Source }
$statusText = & $tailscalePath status --json
if ($LASTEXITCODE -ne 0) { throw 'Tailscale status failed.' }
$status = $statusText | ConvertFrom-Json
$dnsName = $status.Self.DNSName.TrimEnd('.')
if ($dnsName -notlike '*.ts.net' -or $dnsName -ne $approval.hostname) {
    throw 'Approved hostname differs from current Tailscale node.'
}
$existingText = & $tailscalePath serve status --json
if ($LASTEXITCODE -ne 0) { throw 'Cannot inspect existing Tailscale Serve/Funnel routes.' }
$existing = $existingText | ConvertFrom-Json
foreach ($section in @('TCP', 'Web')) {
    $value = $existing.$section
    if ($null -ne $value -and @($value.PSObject.Properties).Count -gt 0) {
        throw 'Existing Serve/Funnel routes require operator review; do not expose another private route.'
    }
}
$probe = [System.Net.HttpWebRequest]::Create('http://127.0.0.1:8080/_stcore/health')
$probe.AllowAutoRedirect = $false
try { $response = $probe.GetResponse(); $response.Close(); throw 'Gateway allowed an anonymous request.' }
catch [System.Net.WebException] {
    if (!$_.Exception.Response -or [int]$_.Exception.Response.StatusCode -ne 401) { throw 'Expected gateway authentication challenge.' }
    $_.Exception.Response.Close()
}
& $tailscalePath funnel --bg --https=443 http://127.0.0.1:8080
if ($LASTEXITCODE -ne 0) { throw 'Funnel activation failed.' }
