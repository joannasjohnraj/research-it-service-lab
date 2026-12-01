# Build locally, load into Docker Desktop's single kind node, and deploy.
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
function Confirm-Native { if ($LASTEXITCODE -ne 0) { throw "Previous command failed (exit $LASTEXITCODE)." } }
$context = kubectl config current-context
Confirm-Native
if ($context.Trim() -ne 'docker-desktop') { throw 'Select the docker-desktop Kubernetes context before running this script.' }
$nodes = @(docker ps --filter 'name=desktop-control-plane' --format '{{.Names}}')
Confirm-Native
if ($nodes.Count -ne 1 -or $nodes[0] -ne 'desktop-control-plane') { throw 'Expected one visible Docker Desktop kind node named desktop-control-plane. Enable Settings > Kubernetes > Show system containers, then retry. No cluster changes made.' }
docker build -t research-it-tracker:v1 .
Confirm-Native
$archive = Join-Path ([IO.Path]::GetTempPath()) ('tracker-' + [guid]::NewGuid().ToString() + '.tar')
try {
    docker save --output $archive research-it-tracker:v1
    Confirm-Native
    # cmd.exe redirects the archive as raw bytes. Do not pipe binary image
    # archives through Windows PowerShell 5.1, which can transform them.
    $importCommand = 'docker exec -i desktop-control-plane ctr --namespace k8s.io images import - < "' + $archive + '"'
    & $env:ComSpec /d /s /c $importCommand
    Confirm-Native
} finally {
    if (Test-Path -LiteralPath $archive) { Remove-Item -LiteralPath $archive }
}
kubectl --context docker-desktop apply -f k8s/tracker.yaml
Confirm-Native
kubectl --context docker-desktop rollout restart deployment/research-tracker
Confirm-Native
kubectl --context docker-desktop rollout status deployment/research-tracker --timeout=180s
Confirm-Native
kubectl --context docker-desktop get deployment,pods,service,pvc -l app=research-tracker
Confirm-Native
Write-Host 'Next: kubectl --context docker-desktop port-forward service/research-tracker 8083:80'
