$ErrorActionPreference = 'Stop'
$Base = 'http://localhost:8000'

function Assert-Status([string]$Name, [int]$Actual, [int]$Expected) {
    if ($Actual -ne $Expected) { throw "$Name expected HTTP $Expected but got HTTP $Actual" }
    Write-Host "PASS $Name (HTTP $Actual)" -ForegroundColor Green
}

Write-Host 'Checking ClaimSense API...' -ForegroundColor Cyan
$health = Invoke-WebRequest "$Base/health" -Method GET
Assert-Status 'GET /health' $health.StatusCode 200
$metrics = Invoke-WebRequest "$Base/metrics" -Method GET
Assert-Status 'GET /metrics' $metrics.StatusCode 200
$claimsResponse = Invoke-WebRequest "$Base/claims" -Method GET
Assert-Status 'GET /claims' $claimsResponse.StatusCode 200
$claims = @($claimsResponse.Content | ConvertFrom-Json)
if ($claims.Count -lt 1) { throw 'GET /claims returned no claims.' }
Write-Host "PASS claims returned: $($claims.Count)" -ForegroundColor Green
$claimId = $claims[0].claim_id
$detail = Invoke-WebRequest "$Base/claims/$claimId" -Method GET
Assert-Status 'GET /claims/{claim_id}' $detail.StatusCode 200

$preflight = Invoke-WebRequest "$Base/claims" -Method OPTIONS -Headers @{
    Origin = 'http://localhost:5173'
    'Access-Control-Request-Method' = 'GET'
}
Assert-Status 'OPTIONS /claims (CORS)' $preflight.StatusCode 200
if ($preflight.Headers['Access-Control-Allow-Origin'] -ne 'http://localhost:5173') {
    throw 'CORS allow-origin header is missing or incorrect.'
}
Write-Host 'PASS CORS origin' -ForegroundColor Green

try {
    Invoke-WebRequest "$Base/claims/$claimId/triage" -Method GET | Out-Null
    throw 'GET /claims/{claim_id}/triage unexpectedly succeeded.'
} catch {
    $status = $_.Exception.Response.StatusCode.value__
    Assert-Status 'GET /claims/{claim_id}/triage (expected 405)' $status 405
}

Write-Host ''
Write-Host 'Read endpoints and CORS checks passed.' -ForegroundColor Green
Write-Host "Swagger UI: $Base/docs" -ForegroundColor Cyan
Write-Host 'Triage is POST-only. Use the React Start triage button or:'
Write-Host "curl.exe -N -X POST $Base/claims/$claimId/triage -H 'Accept: text/event-stream'"
