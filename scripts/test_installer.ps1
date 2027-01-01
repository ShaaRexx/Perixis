# Run exclusively in the disposable Windows release job, never against a user's install.
param([Parameter(Mandatory)][string]$Version)
$ErrorActionPreference = 'Stop'
if ($env:GITHUB_ACTIONS -ne 'true' -or $env:RUNNER_ENVIRONMENT -ne 'github-hosted') {
    throw 'Requires a disposable GitHub-hosted runner'
}
$key = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\{8D6B4A2E-1F3C-4B9E-9A7D-2C5E8F1A3B90}_is1'
if (Test-Path -LiteralPath $key) { throw 'Expected a clean runner' }
$lab = Join-Path $env:RUNNER_TEMP ('Perixis Smoke ' + [guid]::NewGuid())
New-Item -ItemType Directory -Path $lab | Out-Null
$setup = (Resolve-Path 'dist\Perixis-Setup.exe').Path
$expected = (Get-FileHash 'dist\Perixis\Perixis.exe').Hash

function Install-TestBuild($File, $Location, $ExpectedVersion) {
    $params = '/VERYSILENT /SUPPRESSMSGBOXES /NOICONS /TASKS="" /NORESTART /PERIXISUPDATE=1 /DIR="' + $Location + '"'
    $result = Start-Process -FilePath $File -ArgumentList $params -WindowStyle Hidden -PassThru -Wait
    if ($result.ExitCode -ne 0) { throw "Installer exit $($result.ExitCode)" }
    $record = Get-ItemProperty -LiteralPath $key
    if ($record.DisplayVersion -ne $ExpectedVersion -or $record.InstallLocation.TrimEnd('\') -ne $Location) {
        throw 'Incorrect version or installation path'
    }
    if (!(Test-Path -LiteralPath "$Location\unins000.exe")) { throw 'In-app setup detection would fail' }
    if ($ExpectedVersion -eq $Version) {
        if ((Get-FileHash "$Location\Perixis.exe").Hash -ne $expected) { throw 'EXE mismatch' }
        foreach ($asset in Get-ChildItem 'dist\Perixis\_internal\ui' -Recurse -File) {
            $relative = [IO.Path]::GetRelativePath((Resolve-Path 'dist\Perixis').Path, $asset.FullName)
            if ((Get-FileHash -LiteralPath $asset.FullName).Hash -ne (Get-FileHash -LiteralPath (Join-Path $Location $relative)).Hash) {
                throw "UI mismatch $relative"
            }
        }
    }
}

function Uninstall-TestBuild($Location) {
    $result = Start-Process -FilePath "$Location\unins000.exe" -ArgumentList '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART' -WindowStyle Hidden -PassThru -Wait
    if ($result.ExitCode -or (Test-Path -LiteralPath $key) -or (Test-Path "$Location\Perixis.exe")) {
        throw 'Uninstall failed'
    }
}

Install-TestBuild $setup "$lab\clean" $Version
Uninstall-TestBuild "$lab\clean"
$release = Invoke-RestMethod 'https://api.github.com/repos/ShaaRexx/Perixis/releases/latest'
$tag = $release.tag_name
if ($tag -notmatch '^v\d+\.\d+\.\d+$' -or [version]$tag.Substring(1) -ge [version]$Version) {
    throw 'Expected an earlier stable release'
}
$previous = "$lab\previous.exe"
$asset = $release.assets | Where-Object name -eq 'Perixis-Setup.exe'
Invoke-WebRequest -Uri "https://github.com/ShaaRexx/Perixis/releases/download/$tag/Perixis-Setup.exe" -OutFile $previous
$hash = (Get-FileHash -LiteralPath $previous).Hash
if ($asset.digest -ne "sha256:$hash" -or !$release.body.Contains($hash)) { throw 'Previous installer hash mismatch' }
Install-TestBuild $previous "$lab\upgrade" $tag.Substring(1)
Install-TestBuild $setup "$lab\upgrade" $Version
Uninstall-TestBuild "$lab\upgrade"
Write-Host "Clean install, $tag -> $Version and uninstall passed"
