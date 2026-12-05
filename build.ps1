param([ValidateSet('CPU','CUDA')][string]$Compute='CPU', [string]$InstallTo='')
$ErrorActionPreference='Stop'
$ProgressPreference='SilentlyContinue'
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
function Download([string]$Url,[string]$File) {
    if (!(Test-Path $File)) {
        Write-Host "Downloading $Url"
        Invoke-WebRequest -UseBasicParsing -Uri $Url -OutFile "$File.part"
        Move-Item -Force "$File.part" $File
    }
}
try {
    if (![Environment]::Is64BitOperatingSystem -or $env:PROCESSOR_ARCHITECTURE -ne 'AMD64') { throw 'This builder targets Windows x64. Run 64-bit Windows PowerShell on an x64 PC.' }
    $drive=(Get-Item $Root).PSDrive
    if ($drive.Free -lt 12GB) { Write-Warning 'Less than 12 GB free. CUDA builds or large temporary files may need much more.' }
    if (Test-Path $Stage) { Remove-Item -Recurse -Force $Stage }
    New-Item -ItemType Directory -Force $Stage | Out-Null
    # Retrieve exact audited upstream source rather than a moving branch.
    $zip=Join-Path $Cache "upstream-$Commit.zip"
    $bundled=Join-Path $Root "vendor\IMS-Toucan-$Commit.tar.gz"
    if ((Test-Path $bundled) -and !(Test-Path (Join-Path $Cache "source-$Commit\IMS-Toucan-$Commit\README.md"))) {
        New-Item -ItemType Directory -Force (Join-Path $Cache "source-$Commit") | Out-Null
        Run 'tar.exe' @('-xzf',$bundled,'-C',(Join-Path $Cache "source-$Commit"))
    }
    if (!(Test-Path (Join-Path $Cache "source-$Commit\IMS-Toucan-$Commit\README.md"))) { Download "https://codeload.github.com/DigitalPhonetics/IMS-Toucan/zip/$Commit" $zip }
    $extract=Join-Path $Cache "source-$Commit"
    if (!(Test-Path (Join-Path $extract "IMS-Toucan-$Commit\README.md"))) { Expand-Archive -LiteralPath $zip -DestinationPath $extract -Force }
    Copy-Item -Recurse (Join-Path $extract "IMS-Toucan-$Commit") (Join-Path $Stage 'upstream')
    Copy-Item (Join-Path $Root 'desktop.py'),(Join-Path $Root 'worker.py'),(Join-Path $Root 'audiobook.py'),(Join-Path $Root 'test_audiobook.py'),(Join-Path $Root 'test_worker.py'),(Join-Path $Root 'README.md'),(Join-Path $Root 'production.py'),(Join-Path $Root 'studio.py'),(Join-Path $Root 'test_production.py'),(Join-Path $Root 'LICENSE'),(Join-Path $Root 'NOTICE.md'),(Join-Path $Root 'THIRD_PARTY.md'),(Join-Path $Root 'UPSTREAM-LICENSE.txt') $Stage
    $core=Join-Path $Root 'vendor\core-models.zip'
    if (Test-Path $core) {
        Write-Host 'Extracting bundled core speech models (no model download)'
        Expand-Archive -LiteralPath $core -DestinationPath $Stage -Force
    }
    Copy-Item (Join-Path $Root '7kl.svg') $Stage
    Set-Content -Encoding ASCII (Join-Path $Stage 'compute.txt') $Compute
    # uv provides a relocatable managed CPython with pip-compatible wheel installation.
    $uvdir=Join-Path $Cache 'uv';$uv=Join-Path $uvdir 'uv.exe';$uvzip=Join-Path $Cache 'uv-0.8.22.zip'
    if (!(Test-Path $uvzip) -and (Test-Path (Join-Path $Root 'vendor\runtime\uv-x86_64-pc-windows-msvc.zip'))) { Copy-Item (Join-Path $Root 'vendor\runtime\uv-x86_64-pc-windows-msvc.zip') $uvzip }
    if (!(Test-Path $uv)) { Download 'https://github.com/astral-sh/uv/releases/download/0.8.22/uv-x86_64-pc-windows-msvc.zip' $uvzip; Expand-Archive -LiteralPath $uvzip -DestinationPath $uvdir -Force }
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
    $index=if($Compute -eq 'CUDA'){'https://download.pytorch.org/whl/cu121'}else{'https://download.pytorch.org/whl/cpu'}
    $links=Join-Path $Root 'vendor\wheels'
    $wheelArgs=@()
    if (Test-Path $links) { $wheelArgs=@('--find-links',$links) }
    Run $uv (@('pip','install','--break-system-packages','--python',$py,'torch==2.4.0','torchaudio==2.4.0','--index-url',$index) + $wheelArgs)
    # Upstream pins conflict: Gradio 5.23.2 needs a newer HF Hub; older datasets needs PyArrow's legacy extension API.
    $req=Join-Path $Stage 'requirements-windows.txt'
    $lines=Get-Content (Join-Path $Stage 'upstream\requirements.txt') | Where-Object {$_ -notmatch '^(torch|torchaudio|huggingface-hub)[~=<>!]'}
    $lines += @('huggingface-hub==0.30.2','pyarrow==14.0.2','fsspec==2024.12.0','setuptools<81','pypdf==5.9.0','imageio-ffmpeg==0.6.0')
    Set-Content -Encoding ASCII $req $lines
    Run $uv (@('pip','install','--break-system-packages','--python',$py,'-r',$req) + $wheelArgs)
    if (Test-Path (Join-Path $Root 'vendor\licenses')) {
        Copy-Item -Recurse (Join-Path $Root 'vendor\licenses') (Join-Path $Stage 'ThirdPartyLicenses')
        Copy-Item (Join-Path $Root 'vendor\manifest.json'),(Join-Path $Root 'vendor\not-bundled.json') $Stage
    }
    Run $uv @('pip','check','--python',$py)
    # Official 1.52.0 x64 asset uses a generic filename. SHA256 from Microsoft winget manifest.
    $msi=Join-Path $Cache 'espeak-ng-1.52.0-x64.msi'
    $expected='7F673C709EA5DD579D3B5EBB98688CC575328A6AB7438D2BC405B88CEDAEAFB9'
    if ((Test-Path $msi) -and (Get-FileHash -Algorithm SHA256 $msi).Hash -ne $expected) {Remove-Item -Force $msi}
    Download 'https://github.com/espeak-ng/espeak-ng/releases/download/1.52.0/espeak-ng.msi' $msi
    if ((Get-FileHash -Algorithm SHA256 $msi).Hash -ne $expected) {throw 'eSpeak MSI checksum mismatch; do not install.'}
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
    # Lightweight smoke tests; no multi-gigabyte model download at build time.
    Push-Location (Join-Path $Stage 'upstream')
    try {
        Run $py @('-c','import torch, torchaudio, soundfile, PyQt5.QtWidgets, speechbrain, gradio, transphone; from phonemizer.backend import EspeakBackend; assert EspeakBackend.is_available(); print(torch.__version__); from InferenceInterfaces.ToucanTTSInterface import ToucanTTSInterface; from InferenceInterfaces.ControllableInterface import ControllableInterface')
    } finally {Pop-Location}
    Run $py @('-m','py_compile',(Join-Path $Stage 'desktop.py'),(Join-Path $Stage 'worker.py'),(Join-Path $Stage 'audiobook.py'))
    $env:QT_QPA_PLATFORM='offscreen'
    Push-Location $Stage
    try { Run $py @('-c',"from desktop import languages;from PyQt5.QtWidgets import QApplication;from desktop import Window;app=QApplication([]);w=Window();assert len(languages())>7000;import pypdf,imageio_ffmpeg; print('GUI smoke test:',len(languages()),'languages');print(imageio_ffmpeg.get_ffmpeg_exe())") } finally { Pop-Location }
    Remove-Item Env:QT_QPA_PLATFORM -ErrorAction SilentlyContinue
    Push-Location $Stage
    try { Run $py @('-m','unittest','test_worker','test_audiobook','test_production') } finally { Pop-Location }
    # Inventory installed wheels for downstream license review; no binary release is automatically published.
    $env:SEVENKL_STAGE=$Stage
    Run $py @('-c',"import importlib.metadata as m,json,os;from pathlib import Path;Path(os.environ['SEVENKL_STAGE'],'dependencies.json').write_text(json.dumps([{'name':d.metadata.get('Name'),'version':d.version,'license':d.metadata.get('License'),'license_expression':d.metadata.get('License-Expression')} for d in m.distributions()],indent=2),encoding='utf-8')")
    # Online setup downloads dependencies locally, then installs the checked stage without compiling another EXE.
    if ($InstallTo) {
        $target=[IO.Path]::GetFullPath($InstallTo)
        if ($target.TrimEnd('\') -ne (Split-Path $Root -Parent).TrimEnd('\')) { throw 'InstallTo must be the parent of the bootstrap directory.' }
        foreach ($name in @('runtime','upstream','espeak','ModelPack')) {
            $old=Join-Path $target $name
            if (Test-Path -LiteralPath $old) { Remove-Item -LiteralPath $old -Recurse -Force }
        }
        Get-ChildItem -LiteralPath $Stage | ForEach-Object { Copy-Item -LiteralPath $_.FullName -Destination $target -Recurse -Force }
        if (!(Test-Path (Join-Path $target 'runtime\pythonw.exe'))) { throw 'Installed runtime not found' }
        Write-Host "SUCCESS: $target" -ForegroundColor Green
        return
    }
    # Install Inno Setup locally if missing; compiler creates a single self-extracting EXE.
    $iscc=Join-Path $Cache 'inno\ISCC.exe'
    if (!(Test-Path $iscc)) {
        $existing=@("${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe","$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe") | Where-Object {(Test-Path $_) -and ([version](Get-Item $_).VersionInfo.FileVersion -ge [version]'6.5.2')} | Select-Object -First 1
        if ($existing) {$iscc=$existing} else {
            $innoExe=Join-Path $Cache 'innosetup.exe';Download 'https://jrsoftware.org/download.php/is.exe' $innoExe
            $innoDir=Join-Path $Cache 'inno';$p=Start-Process -FilePath $innoExe -ArgumentList @('/CURRENTUSER','/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART',"/DIR=`"$innoDir`"") -Wait -PassThru
            if ($p.ExitCode -ne 0 -or !(Test-Path $iscc)) {throw 'Inno Setup installation failed'}
        }
    }
    Run $iscc @("/DStage=$Stage","/DDist=$Dist","/DCompute=$Compute",(Join-Path $Root 'installer.iss'))
    $output=Join-Path $Dist "7KL-Audiobook-TTS-$Compute-Setup.exe"
    if (!(Test-Path $output)) {throw 'Installer not produced'}
    (Get-FileHash -Algorithm SHA256 $output).Hash | Set-Content "$output.sha256.txt"
    Write-Host "SUCCESS: $output" -ForegroundColor Green
} catch {Write-Host $_ -ForegroundColor Red;exit 1} finally {Stop-Transcript | Out-Null}
