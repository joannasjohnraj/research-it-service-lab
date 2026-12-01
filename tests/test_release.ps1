# Non-destructive checks for the real deployment script. Commands are mocked.
param([string]$ProjectRoot = (Split-Path $PSScriptRoot -Parent))
$ErrorActionPreference = 'Stop'
$originalLocation = Get-Location
$originalComSpec = $env:ComSpec
$oldMockState = Get-Variable -Name ReleaseMockState -Scope Global -ErrorAction SilentlyContinue
$tempParent = [IO.Path]::GetFullPath([IO.Path]::GetTempPath()).TrimEnd([IO.Path]::DirectorySeparatorChar)
$fixtureName = 'research-tracker-release-tests-' + [guid]::NewGuid().ToString()
$fixture = Join-Path $tempParent $fixtureName
function Assert-Release([bool]$Condition, [string]$Message) {
    if (-not $Condition) { throw "Assertion failed: $Message" }
}
function New-ReleaseState([bool]$ImageExists = $false, [bool]$BackupFails = $false) {
    $global:ReleaseMockState = @{
        ImageExists = $ImageExists
        BackupFails = $BackupFails
        Events = New-Object 'System.Collections.Generic.List[string]'
        AppliedImages = New-Object 'System.Collections.Generic.List[string]'
    }
}
function Add-ReleaseMockEvent([string]$Event) { $global:ReleaseMockState.Events.Add($Event) }
function Count-ReleaseEvent([string]$Event) { return @($global:ReleaseMockState.Events | Where-Object { $_ -eq $Event }).Count }
function Expect-ReleaseFailure([scriptblock]$Action, [string]$Expected) {
    $failure = $null
    try { & $Action | Out-Null } catch { $failure = $_ }
    Assert-Release ($null -ne $failure) 'operation should have been rejected'
    Assert-Release ($failure.Exception.Message -like "*$Expected*") "expected rejection: $Expected; actual: $($failure.Exception.Message)"
}
# Script-scoped functions shadow native commands only while this test runs.
function docker {
    $a = @($args | ForEach-Object { $_ }); $global:LASTEXITCODE = 0
    if ($a[0] -eq 'ps') { 'desktop-control-plane'; return }
    if ($a[0] -eq 'image' -and $a[1] -eq 'ls') { if ($global:ReleaseMockState.ImageExists) { 'mock-image-id' }; return }
    if ($a[0] -eq 'image' -and $a[1] -eq 'inspect') {
        $tag = ($a[2] -split ':')[-1]
        @{ Config = @{ Labels = @{ 'org.opencontainers.image.version' = $tag } } } | ConvertTo-Json -Depth 5
        return
    }
    if ($a[0] -in @('build', 'save')) { Add-ReleaseMockEvent $a[0]; return }
    throw "Unexpected mocked Docker command: $($a -join ' ')"
}
function kubectl {
    $a = @($args | ForEach-Object { $_ }); $global:LASTEXITCODE = 0; $command = $a -join ' '
    if ($command -eq 'config current-context') { 'docker-desktop'; return }
    if ($command -match ' get deployment research-tracker ') { 'deployment.apps/research-tracker'; return }
    if ($command -match ' apply -f ') {
        Add-ReleaseMockEvent 'apply'
        $path = $a[[Array]::IndexOf($a, '-f') + 1]
        $image = [regex]::Match((Get-Content -LiteralPath $path -Raw), '(?m)^\s*image:\s*(\S+)\s*$')
        Assert-Release $image.Success 'applied manifest must contain an image'
        $global:ReleaseMockState.AppliedImages.Add($image.Groups[1].Value); return
    }
    if ($command -match ' rollout restart ') { Add-ReleaseMockEvent 'restart'; return }
    if ($command -match ' rollout status ' -or $command -match ' get deployment(?:,| )pods(?:,| )service(?:,| )pvc ') { return }
    throw "Unexpected mocked kubectl command: $command"
}
function git {
    $global:LASTEXITCODE = 0
    if (($args -join ' ') -eq 'rev-parse HEAD') { '0123456789abcdef0123456789abcdef01234567'; return }
    if (($args -join ' ') -eq 'status --porcelain') { return }
    throw "Unexpected mocked Git command: $($args -join ' ')"
}
function Invoke-ReleaseImportMock { Add-ReleaseMockEvent 'import'; $global:LASTEXITCODE = 0 }
function Invoke-ReleaseBackupMock {
    Add-ReleaseMockEvent 'backup'
    if ($global:ReleaseMockState.BackupFails) { throw 'Mock backup verification failed.' }
}
try {
    New-Item -ItemType Directory -Path (Join-Path $fixture 'scripts'), (Join-Path $fixture 'k8s') -Force | Out-Null
    Copy-Item -LiteralPath (Join-Path $ProjectRoot 'scripts/deploy-local.ps1') -Destination (Join-Path $fixture 'scripts/deploy-local.ps1')
    Copy-Item -LiteralPath (Join-Path $ProjectRoot 'k8s/tracker.yaml') -Destination (Join-Path $fixture 'k8s/tracker.yaml')
    'param([string]$Target)', 'Invoke-ReleaseBackupMock' | Set-Content -LiteralPath (Join-Path $fixture 'scripts/backup.ps1') -Encoding UTF8
    $fixtureScript = Join-Path $fixture 'scripts/deploy-local.ps1'
    $env:ComSpec = 'Invoke-ReleaseImportMock'

    New-ReleaseState -ImageExists $true
    Expect-ReleaseFailure { & $fixtureScript -Version v1.0.0 } 'already exists'
    Assert-Release ((Count-ReleaseEvent 'build') -eq 0 -and (Count-ReleaseEvent 'apply') -eq 0) 'existing release must not be rebuilt or applied'
    Write-Host 'PASS existing release cannot be rebuilt'

    New-ReleaseState -ImageExists $true
    & $fixtureScript -Version v1.0.0 -UseExistingImage | Out-Null
    Assert-Release ((Count-ReleaseEvent 'build') -eq 0 -and (Count-ReleaseEvent 'backup') -eq 0) 'rollback must not build or require a new backup'
    Assert-Release ((Count-ReleaseEvent 'apply') -eq 1 -and $global:ReleaseMockState.AppliedImages[0] -eq 'research-it-tracker:v1.0.0') 'rollback must apply the requested existing image once'
    Assert-Release ((Count-ReleaseEvent 'restart') -eq 0) 'rollback must not force another restart'
    Write-Host 'PASS rollback activates existing image without rebuilding'

    New-ReleaseState -BackupFails $true
    Expect-ReleaseFailure { & $fixtureScript -Version v1.1.0 } 'Mock backup verification failed'
    Assert-Release ((Count-ReleaseEvent 'backup') -eq 1 -and (Count-ReleaseEvent 'apply') -eq 0) 'failed pre-update backup must block application'
    Write-Host 'PASS failed backup blocks update'

    New-ReleaseState
    & $fixtureScript -Version v1.1.0 | Out-Null
    Assert-Release ((Count-ReleaseEvent 'build') -eq 1 -and (Count-ReleaseEvent 'backup') -eq 1) 'new release requires one build and backup'
    Assert-Release ((Count-ReleaseEvent 'apply') -eq 1 -and $global:ReleaseMockState.AppliedImages[0] -eq 'research-it-tracker:v1.1.0') 'only the requested release is applied'
    Assert-Release ($global:ReleaseMockState.Events.IndexOf('backup') -lt $global:ReleaseMockState.Events.IndexOf('apply')) 'backup must precede application'
    Assert-Release ((Count-ReleaseEvent 'restart') -eq 0) 'changed image must not force an additional restart'
    Write-Host 'PASS new release backs up before one application'
    Write-Host '4 release safety checks passed. No live Docker or Kubernetes commands ran.'
} finally {
    Set-Location $originalLocation
    $env:ComSpec = $originalComSpec
    if ($oldMockState) { $global:ReleaseMockState = $oldMockState.Value } else { Remove-Variable -Name ReleaseMockState -Scope Global -ErrorAction SilentlyContinue }
    if (Test-Path -LiteralPath $fixture) {
        $resolvedFixture = (Resolve-Path -LiteralPath $fixture).ProviderPath
        $expectedFixture = [IO.Path]::GetFullPath((Join-Path $tempParent $fixtureName))
        $parentMatches = [IO.Path]::GetDirectoryName($resolvedFixture).TrimEnd([IO.Path]::DirectorySeparatorChar) -eq $tempParent
        if ($resolvedFixture -ne $expectedFixture -or -not $parentMatches -or -not [IO.Path]::GetFileName($resolvedFixture).StartsWith('research-tracker-release-tests-')) { throw 'Refusing to remove an unexpected fixture path.' }
        Remove-Item -LiteralPath $resolvedFixture -Recurse -Force
    }
}
