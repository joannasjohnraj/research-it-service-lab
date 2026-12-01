param(
    [ValidatePattern('^v[0-9]+\.[0-9]+\.[0-9]+$')][string]$Version,
    [switch]$UseExistingImage
)
# Build/import a local image and apply a single desired configuration.
# Versioned tags are built once. UseExistingImage activates an existing release
# without rebuilding it and can be used to recover from a failed image update.
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
function Confirm-Native { if ($LASTEXITCODE -ne 0) { throw "Previous command failed (exit $LASTEXITCODE)." } }
$context = kubectl config current-context
Confirm-Native
if ($context.Trim() -ne 'docker-desktop') { throw 'Select the docker-desktop Kubernetes context before running this script.' }
if ($UseExistingImage -and -not $Version) { throw 'UseExistingImage requires a version such as -Version v1.0.0.' }
$nodes = @(docker ps --filter 'name=desktop-control-plane' --format '{{.Names}}')
Confirm-Native
if ($nodes.Count -ne 1 -or $nodes[0] -ne 'desktop-control-plane') { throw 'Expected one visible Docker Desktop kind node named desktop-control-plane. Enable Settings > Kubernetes > Show system containers, then retry. No cluster changes made.' }

$tag = if ($Version) { $Version } else { 'v1' }
$image = "research-it-tracker:$tag"
if ($Version) {
    $existingIds = @(docker image ls --quiet --filter "reference=$image")
    Confirm-Native
    $exists = $existingIds.Count -gt 0
    if ($exists -and -not $UseExistingImage) { throw "Release $image already exists. Choose a new version, or use -UseExistingImage to activate it unchanged." }
    if (-not $exists -and $UseExistingImage) { throw "Release $image is not available locally. Rollback must not rebuild an old release." }
    if ($UseExistingImage) {
        $existingJson = docker image inspect $image
        Confirm-Native
        $existing = @($existingJson | ConvertFrom-Json)[0]
        if ($existing.Config.Labels.'org.opencontainers.image.version' -ne $Version) { throw 'Existing image version label does not match the requested release.' }
    }
}
if (-not $UseExistingImage) {
    $revision = git rev-parse HEAD
    Confirm-Native
    $changes = git status --porcelain
    Confirm-Native
    if ($Version -and $changes) { throw 'Commit or discard local changes before building a versioned release so its source revision is reproducible.' }
    if ($changes) { $revision = "$revision-dirty" }
    $buildVersion = if ($Version) { $Version } else { 'development' }
    docker build --build-arg "APP_VERSION=$buildVersion" --build-arg "SOURCE_REVISION=$revision" -t $image .
    Confirm-Native
}

$archive = Join-Path ([IO.Path]::GetTempPath()) ('tracker-' + [guid]::NewGuid().ToString() + '.tar')
$manifest = Join-Path ([IO.Path]::GetTempPath()) ('tracker-' + [guid]::NewGuid().ToString() + '.yaml')
try {
    docker save --output $archive $image
    Confirm-Native
    # Raw-byte redirection avoids Windows PowerShell 5.1 binary pipeline conversion.
    $importCommand = 'docker exec -i desktop-control-plane ctr --namespace k8s.io images import - < "' + $archive + '"'
    & $env:ComSpec /d /s /c $importCommand
    Confirm-Native

    if ($Version -and -not $UseExistingImage) {
        $deployment = kubectl --context docker-desktop get deployment research-tracker --ignore-not-found -o name
        Confirm-Native
        if ($deployment) {
            # Abort a new update if its pre-update database backup cannot be verified.
            & (Join-Path $PSScriptRoot 'backup.ps1') -Target kubernetes
        }
    }
    $yaml = Get-Content -LiteralPath 'k8s/tracker.yaml' -Raw
    $expectedImage = 'image: research-it-tracker:v1'
    if ([regex]::Matches($yaml, [regex]::Escape($expectedImage)).Count -ne 1) { throw 'Expected exactly one tracker image in the manifest template.' }
    $yaml = $yaml.Replace($expectedImage, "image: $image")
    [IO.File]::WriteAllText($manifest, $yaml, [Text.UTF8Encoding]::new($false))
    kubectl --context docker-desktop apply -f $manifest
    Confirm-Native
    # Legacy v1 may be rebuilt under the same mutable tag, so it needs a restart.
    # A changed release tag already triggers a rollout; do not apply v1 first.
    if (-not $Version) {
        kubectl --context docker-desktop rollout restart deployment/research-tracker
        Confirm-Native
    }
    kubectl --context docker-desktop rollout status deployment/research-tracker --timeout=180s
    Confirm-Native
    kubectl --context docker-desktop get deployment,pods,service,pvc -l app=research-tracker
    Confirm-Native
    Write-Host "Selected image: $image"
    Write-Host 'Next: kubectl --context docker-desktop port-forward service/research-tracker 8083:80'
} finally {
    if (Test-Path -LiteralPath $archive) { Remove-Item -LiteralPath $archive }
    if (Test-Path -LiteralPath $manifest) { Remove-Item -LiteralPath $manifest }
}
