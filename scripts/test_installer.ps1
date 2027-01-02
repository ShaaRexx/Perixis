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

# Only the isolated GitHub VM runs installed binaries. The frontend consumes
# just_updated.json after the JS bridge has loaded settings and device panels.
function Test-InstalledWindow($Location, $PreviousVersion) {
    $appdata = Join-Path $lab 'smoke-data'
    $folder = Join-Path $appdata 'Perixis'
    $marker = Join-Path $folder 'just_updated.json'
    $config = Join-Path $folder 'config.json'
    @{from=$PreviousVersion;to=$Version} | ConvertTo-Json | Set-Content $marker -Encoding utf8NoBOM
    $process = Start-Process -FilePath "$Location\Perixis.exe" -WindowStyle Hidden -PassThru -Environment @{APPDATA=$appdata}
    try {
        $deadline = [DateTime]::UtcNow.AddSeconds(60)
        while (Test-Path -LiteralPath $marker) {
            if ($process.HasExited -or [DateTime]::UtcNow -gt $deadline) {
                if (Test-Path "$folder\crash.log") { Get-Content "$folder\crash.log" }
                throw 'Installed WebView did not finish initialization'
            }
            Start-Sleep -Milliseconds 250
        }
        Start-Sleep -Seconds 2
        $saved = Get-Content -LiteralPath $config -Raw | ConvertFrom-Json
        if ($process.HasExited -or $saved.app.last_seen_version -ne $Version -or
            $saved.app.hotkeys[0].enabled -isnot [bool] -or !$saved.app.hotkeys[0].enabled -or
            $saved.app.hotkeys[1].enabled -isnot [bool] -or $saved.app.hotkeys[1].enabled -or
            !$saved.app.prefer_foreground -or $saved.app.theme -ne 'light' -or $saved.g733.sidetone -ne 17 -or
            $saved.hidden_devices[0] -ne 'FFFF:1234' -or $saved.profiles[0].id -ne 'smoke') {
            throw 'Upgrade settings or application startup check failed'
        }
        Write-Host "Installed EXE loaded WebView and preserved settings after $PreviousVersion -> $Version"
    } finally {
        if (!$process.HasExited) { $process.Kill($true); $process.WaitForExit() }
    }
}

Install-TestBuild $setup "$lab\clean" $Version
Uninstall-TestBuild "$lab\clean"
foreach ($source in 'tags/v2.4.2', 'tags/v2.9.0', 'tags/v3.0.0', 'latest') {
    $release = Invoke-RestMethod "https://api.github.com/repos/ShaaRexx/Perixis/releases/$source"
    $tag = $release.tag_name
    if ($tag -notmatch '^v\d+\.\d+\.\d+$' -or [version]$tag.Substring(1) -ge [version]$Version) {
        throw 'Expected an earlier stable release'
    }
    $previous = "$lab\previous-$tag.exe"
    $asset = $release.assets | Where-Object name -eq 'Perixis-Setup.exe'
    Invoke-WebRequest -Uri "https://github.com/ShaaRexx/Perixis/releases/download/$tag/Perixis-Setup.exe" -OutFile $previous
    $hash = (Get-FileHash -LiteralPath $previous).Hash
    if ($asset.digest -ne "sha256:$hash" -or !$release.body.Contains($hash)) { throw 'Previous installer hash mismatch' }
    Install-TestBuild $previous "$lab\upgrade-$tag" $tag.Substring(1)
    $folder = New-Item -ItemType Directory -Path "$lab\smoke-data\Perixis" -Force
    @{
        app=@{theme='light';last_seen_version=$tag.Substring(1);auto_game_profiles=$false;auto_reapply=$false;hotkeys_enabled=$false
            prefer_foreground=$true
            hotkeys=@(
                @{action='mic_toggle';combo='Ctrl+F7';label='Mic'}
                @{action='profile:smoke';combo='Ctrl+F8';label='Smoke';enabled=$false}
            )
        }
        g733=@{sidetone=17}
        hidden_devices=@('FFFF:1234')
        profiles=@(@{id='smoke';name='Smoke';exe_triggers=@()})
    } | ConvertTo-Json -Depth 5 | Set-Content "$folder\config.json" -Encoding utf8NoBOM
    Install-TestBuild $setup "$lab\upgrade-$tag" $Version
    Test-InstalledWindow "$lab\upgrade-$tag" $tag.Substring(1)
    Uninstall-TestBuild "$lab\upgrade-$tag"
    Write-Host "$tag -> $Version and uninstall passed"
}
