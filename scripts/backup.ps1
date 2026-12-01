param([ValidateSet('compose','kubernetes')][string]$Target = 'compose')
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
$stamp = (Get-Date).ToUniversalTime().ToString('yyyyMMddTHHmmssfffZ')
$name = "tracker-$stamp.sqlite3"
New-Item -ItemType Directory -Force backups | Out-Null
if ($Target -eq 'compose') {
    docker compose exec -T tracker python app.py --backup "/data/backups/$name"
    if ($LASTEXITCODE -ne 0) { throw 'Database backup failed.' }
    docker compose cp "tracker:/data/backups/$name" "./backups/$name"
} else {
    if ((kubectl config current-context).Trim() -ne 'docker-desktop') { throw 'Expected docker-desktop context.' }
    $pod = kubectl --context docker-desktop get pods -l app=research-tracker -o jsonpath='{.items[0].metadata.name}'
    if ($LASTEXITCODE -ne 0 -or -not $pod) { throw 'Tracker Pod not found.' }
    kubectl --context docker-desktop exec $pod -- python app.py --backup "/data/backups/$name"
    if ($LASTEXITCODE -ne 0) { throw 'Database backup failed.' }
    kubectl --context docker-desktop cp "${pod}:/data/backups/$name" "./backups/$name"
}
if ($LASTEXITCODE -ne 0) { throw 'Copying backup to host failed.' }
python scripts/verify-backup.py "./backups/$name"
if ($LASTEXITCODE -ne 0) { throw 'Host backup verification failed.' }
Write-Host "Verified host backup: backups/$name"
