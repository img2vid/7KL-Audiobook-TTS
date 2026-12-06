param([ValidateSet('CPU')][string]$Compute='CPU', [string]$InstallTo='')
$ErrorActionPreference='Stop'
$ProgressPreference='SilentlyContinue'
$env:PYTHONUTF8='1'
[Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12
$Root=$PSScriptRoot
$Cache=Join-Path $Root '.build-cache'
$Stage=Join-Path $Root 'stage'
$Dist=Join-Path $Root 'dist'
$Commit='3cc2094d9c7123336eda7e299ac0bc90319ca9ff'
New-Item -ItemType Directory -Force $Cache,$Dist | Out-Null
Start-Transcript -Path (Join-Path $Root 'build.log') -Force | Out-Null
function Run([string]$Exe,[string[]]$ArgList) {
    Write-Host "Running: $Exe $($ArgList -join ' ')"
    & $Exe @ArgList
    if ($LASTEXITCODE -ne 0) { throw "$Exe failed (exit $LASTEXITCODE)" }
}
function Download([string]$Url,[string]$File,[string]$Sha256) {
    if ((Test-Path -LiteralPath $File) -and (Get-FileHash -LiteralPath $File -Algorithm SHA256).Hash -eq $Sha256) {
        return
    }
    $partial="$File.part"
    try {
        Write-Host "Downloading $Url"
        Invoke-WebRequest -UseBasicParsing -Uri $Url -OutFile $partial
        if ((Get-FileHash -LiteralPath $partial -Algorithm SHA256).Hash -ne $Sha256) {
            throw "Checksum mismatch for $Url"
        }
        Move-Item -LiteralPath $partial -Destination $File -Force
    } finally {
        Remove-Item -LiteralPath $partial -Force -ErrorAction SilentlyContinue
    }
}
try {
    if (![Environment]::Is64BitOperatingSystem -or $env:PROCESSOR_ARCHITECTURE -ne 'AMD64') { throw 'This builder targets Windows x64. Run 64-bit Windows PowerShell on an x64 PC.' }
    $drive=(Get-Item $Root).PSDrive
    if ($drive.Free -lt 2GB) { Write-Warning 'Less than 2 GB free. Installation may require more space.' }
    if (Test-Path $Stage) { Remove-Item -Recurse -Force $Stage }
    New-Item -ItemType Directory -Force $Stage | Out-Null
    Copy-Item (Join-Path $Root '*.py'),(Join-Path $Root 'README.md'),(Join-Path $Root 'LICENSE'),(Join-Path $Root 'NOTICE.md'),(Join-Path $Root 'THIRD_PARTY.md'),(Join-Path $Root 'UPSTREAM-LICENSE.txt'),(Join-Path $Root 'requirements-cpu.txt') $Stage
    if (!(Test-Path (Join-Path $Root 'vendor\voices'))) {
        throw 'Bundled voice missing. Use the GitHub release installer or run packaging/prepare_vendor.py first.'
    }
    Copy-Item -Recurse (Join-Path $Root 'vendor\voices') $Stage
    Copy-Item (Join-Path $Root '7kl.svg') $Stage
    Set-Content -Encoding ASCII (Join-Path $Stage 'compute.txt') $Compute
    # uv provides a relocatable managed CPython with pip-compatible wheel installation.
    $uvdir=Join-Path $Cache 'uv';$uv=Join-Path $uvdir 'uv.exe';$uvzip=Join-Path $Cache 'uv-0.8.22.zip'
    if (!(Test-Path $uvzip) -and (Test-Path (Join-Path $Root 'vendor\runtime\uv-x86_64-pc-windows-msvc.zip'))) { Copy-Item (Join-Path $Root 'vendor\runtime\uv-x86_64-pc-windows-msvc.zip') $uvzip }
    if (!(Test-Path $uv)) {
        Download 'https://github.com/astral-sh/uv/releases/download/0.8.22/uv-x86_64-pc-windows-msvc.zip' $uvzip '5049375aa2a5162f132b2c1cb992e25d42d47d934cab8c174dbe6f60973dcc12'
        Expand-Archive -LiteralPath $uvzip -DestinationPath $uvdir -Force
    }
    if (!(Test-Path $uv)) {$uv=(Get-ChildItem $uvdir -Recurse -Filter uv.exe | Select-Object -First 1).FullName}
    $env:UV_PYTHON_INSTALL_DIR=Join-Path $Cache 'managed-python'
    $env:UV_CACHE_DIR=Join-Path $Cache 'uv-cache'
    $env:UV_LINK_MODE='copy'
    # Keep Python executable registration private; never overwrite ~/.local/bin.
    $env:UV_PYTHON_BIN_DIR=Join-Path $Cache 'python-bin'
    $env:UV_PYTHON_INSTALL_BIN='0'
    $runtime=Join-Path $Stage 'runtime'
    $pythonArchive=Join-Path $Root 'vendor\runtime\python.tar.gz'
    if (Test-Path $pythonArchive) {
        Write-Host 'Using bundled private Python runtime'
        Run 'tar.exe' @('-xzf',$pythonArchive,'-C',$Stage)
        Move-Item -LiteralPath (Join-Path $Stage 'python') -Destination $runtime
    } else {
        Run $uv @('python','install','3.10','--no-bin')
        $foundOutput=(& $uv python find --managed-python 3.10 | Select-Object -Last 1)
        if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace($foundOutput)) { throw 'Could not locate managed CPython 3.10' }
        $found=$foundOutput.Trim()
        if (!(Test-Path -LiteralPath $found -PathType Leaf)) { throw "Managed CPython executable not found: $found" }
        Copy-Item -Recurse (Split-Path $found -Parent) $runtime
    }
    $py=Join-Path $runtime 'python.exe'
    if (!(Test-Path $py)) { throw 'Managed Python layout unexpected' }
    # The stage runtime is a disposable private COPY, not the uv-managed original.
    # Explicit opt-in applies only to the two install commands targeting $py.
    $links=Join-Path $Root 'vendor\wheels'
    $wheels=@(Get-ChildItem -LiteralPath $links -Filter '*.whl' | ForEach-Object {$_.FullName})
    Run $uv (@('pip','install','--break-system-packages','--python',$py,'--no-deps','--no-index') + $wheels)
    Run $uv @('pip','install','--break-system-packages','--python',$py,'--find-links',$links,'-r',(Join-Path $Stage 'requirements-cpu.txt'))
    Copy-Item -Recurse (Join-Path $Root 'vendor\licenses') (Join-Path $Stage 'ThirdPartyLicenses')
    Copy-Item (Join-Path $Root 'vendor\manifest.json') $Stage
    Run $uv @('pip','check','--python',$py)
    # Official 1.52.0 x64 asset uses a generic filename. SHA256 from Microsoft winget manifest.
    $msi=Join-Path $Cache 'espeak-ng-1.52.0-x64.msi'
    $expected='7F673C709EA5DD579D3B5EBB98688CC575328A6AB7438D2BC405B88CEDAEAFB9'
    Download 'https://github.com/espeak-ng/espeak-ng/releases/download/1.52.0/espeak-ng.msi' $msi $expected
    $espeak=Join-Path $Stage 'espeak';New-Item -ItemType Directory -Force $espeak|Out-Null
    $p=Start-Process -FilePath 'msiexec.exe' -ArgumentList @('/a',"`"$msi`"",'/qn',"TARGETDIR=`"$espeak`"") -Wait -PassThru
    if ($p.ExitCode -notin @(0,3010)) {throw "eSpeak extraction failed: $($p.ExitCode)"}
    $dll=Get-ChildItem $espeak -Recurse -File | Where-Object {$_.Name -in @('libespeak-ng.dll','espeak-ng.dll','libespeak.dll')} | Select-Object -First 1
    if (!$dll) {throw 'eSpeak DLL not found after extraction'}
    $env:PHONEMIZER_ESPEAK_LIBRARY=$dll.FullName
    $env:PATH="$($dll.DirectoryName);$env:PATH"
    if (!(Test-Path (Join-Path $Root '7kl.ico'))) {
        Run $py @((Join-Path $Root 'packaging\make_icon.py'),(Join-Path $Root '7kl.ico'))
    }
    Copy-Item (Join-Path $Root '7kl.ico') $Stage
    $env:QT_QPA_PLATFORM='offscreen'
    Push-Location $Stage
    try {
        Run $py @('-m','unittest','discover')
        Run $py @('-c',"from PyQt5.QtWidgets import QApplication;from desktop import Window;app=QApplication([]);w=Window();assert len(w.langs)>10;import importlib.util;assert importlib.util.find_spec('torch') is None")
    } finally { Pop-Location }
    Remove-Item Env:QT_QPA_PLATFORM -ErrorAction SilentlyContinue
    # Inventory installed wheels for downstream license review.
    $env:SEVENKL_STAGE=$Stage
    Run $py @('-c',"import importlib.metadata as m,json,os;from pathlib import Path;Path(os.environ['SEVENKL_STAGE'],'dependencies.json').write_text(json.dumps([{'name':d.metadata.get('Name'),'version':d.version,'license':d.metadata.get('License'),'license_expression':d.metadata.get('License-Expression')} for d in m.distributions()],indent=2),encoding='utf-8')")
    # Online setup downloads dependencies locally, then installs the checked stage without compiling another EXE.
    if ($InstallTo) {
        $target=[IO.Path]::GetFullPath($InstallTo)
        if ($target.TrimEnd('\') -ne (Split-Path $Root -Parent).TrimEnd('\')) { throw 'InstallTo must be the parent of the bootstrap directory.' }
        foreach ($name in @('runtime','espeak','voices','ThirdPartyLicenses')) {
            $old=Join-Path $target $name
            if (Test-Path -LiteralPath $old) { Remove-Item -LiteralPath $old -Recurse -Force }
        }
        Get-ChildItem -LiteralPath $Stage | ForEach-Object { Copy-Item -LiteralPath $_.FullName -Destination $target -Recurse -Force }
        if (!(Test-Path (Join-Path $target 'runtime\pythonw.exe'))) { throw 'Installed runtime not found' }
        # Retain the original source archives, license notices and manifests.
        # Discard only the now-installed duplicate binary payloads in bootstrap.
        foreach ($name in @('runtime','wheels','voices')) {
            $duplicate=Join-Path $Root "vendor\$name"
            if (Test-Path -LiteralPath $duplicate) { Remove-Item -LiteralPath $duplicate -Recurse -Force -ErrorAction SilentlyContinue }
        }
        Remove-Item -Recurse -Force $Stage,$Cache -ErrorAction SilentlyContinue
        Write-Host "SUCCESS: $target" -ForegroundColor Green
        return
    }
    # Local full-installer builds also retain supplied corresponding sources.
    if (Test-Path (Join-Path $Root 'vendor\sources')) {
        Copy-Item -Recurse (Join-Path $Root 'vendor\sources') (Join-Path $Stage 'ThirdPartySources')
    }
    # Install Inno Setup locally if missing; compiler creates a single self-extracting EXE.
    $iscc=Join-Path $Cache 'inno\ISCC.exe'
    if (!(Test-Path $iscc)) {
        $existing=@("${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe","$env:ProgramFiles\Inno Setup 6\ISCC.exe","$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe") | Where-Object {(Test-Path $_) -and ([version](Get-Item $_).VersionInfo.FileVersion -ge [version]'6.5.2')} | Select-Object -First 1
        if ($existing) {$iscc=$existing} else {
            $innoExe=Join-Path $Cache 'innosetup-6.5.4.exe'
            Download 'https://github.com/jrsoftware/issrc/releases/download/is-6_5_4/innosetup-6.5.4.exe' $innoExe 'fa73bf47a4da250d185d07561c2bfda387e5e20db77e4570004cf6a133cc10b1'
            $innoDir=Join-Path $Cache 'inno';$p=Start-Process -FilePath $innoExe -ArgumentList @('/CURRENTUSER','/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART',"/DIR=`"$innoDir`"") -Wait -PassThru
            if ($p.ExitCode -ne 0 -or !(Test-Path $iscc)) {throw 'Inno Setup installation failed'}
        }
    }
    Run $iscc @("/DStage=$Stage","/DDist=$Dist","/DCompute=$Compute",(Join-Path $Root 'installer.iss'))
    $output=Join-Path $Dist "7KL-Audiobook-TTS-Piper-Setup.exe"
    if (!(Test-Path $output)) {throw 'Installer not produced'}
    (Get-FileHash -Algorithm SHA256 $output).Hash | Set-Content "$output.sha256.txt"
    Write-Host "SUCCESS: $output" -ForegroundColor Green
} catch {Write-Host $_ -ForegroundColor Red;exit 1} finally {Stop-Transcript | Out-Null}
