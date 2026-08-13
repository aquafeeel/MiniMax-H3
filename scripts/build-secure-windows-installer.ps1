$ErrorActionPreference = "Stop"

$projectRoot = Split-Path -Parent $PSScriptRoot
$buildRoot = Join-Path $projectRoot "build-nuitka"
$distDir = Join-Path $buildRoot "h3_prompt_optimizer.dist"
$stageDir = Join-Path $buildRoot "installer-stage"
$releaseDir = Join-Path $projectRoot "dist"
$payloadZip = Join-Path $stageDir "payload.zip"
$installerPath = Join-Path $releaseDir "AI邪修视频提示词优化器-会员专用版-Setup.exe"
$iconPath = Join-Path $projectRoot "h3_prompt_optimizer\resources\app-icon.ico"

Set-Location $projectRoot
python -m pip install --upgrade nuitka ordered-set zstandard pillow imageio-ffmpeg keyring
python -m nuitka `
    --standalone `
    --assume-yes-for-downloads `
    --python-flag=-m `
    --windows-console-mode=disable `
    "--windows-icon-from-ico=$iconPath" `
    --enable-plugin=tk-inter `
    --include-package=keyring `
    --include-package-data=h3_prompt_optimizer `
    --include-package-data=imageio_ffmpeg `
    --output-dir=$buildRoot `
    --output-filename=AI-Xiexiu-Video-Prompt-Studio.exe `
    h3_prompt_optimizer

Remove-Item -LiteralPath $stageDir -Recurse -Force -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Path $stageDir -Force | Out-Null
New-Item -ItemType Directory -Path $releaseDir -Force | Out-Null
Copy-Item -LiteralPath (Join-Path $projectRoot "installer\install.cmd") -Destination $stageDir
# Windows PowerShell 5 interprets UTF-8 files without BOM as the system ANSI
# code page. Write UTF-16 LE here so Chinese strings cannot corrupt the parser.
$installerScript = Get-Content -Raw -LiteralPath (Join-Path $projectRoot "installer\install.ps1")
$stagedInstallerScript = Join-Path $stageDir "install.ps1"
Set-Content -LiteralPath $stagedInstallerScript -Value $installerScript -Encoding Unicode
$parseCheck = @'
$errors = $null
[System.Management.Automation.Language.Parser]::ParseFile($args[0], [ref]$null, [ref]$errors) | Out-Null
if ($errors.Count) { $errors | ForEach-Object { Write-Error $_ }; exit 1 }
'@
& "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -Command $parseCheck $stagedInstallerScript
Compress-Archive -Path (Join-Path $distDir "*") -DestinationPath $payloadZip -CompressionLevel Optimal -Force

$sedPath = Join-Path $stageDir "installer.sed"
$sed = @"
[Version]
Class=IEXPRESS
SEDVersion=3
[Options]
PackagePurpose=InstallApp
ShowInstallProgramWindow=0
HideExtractAnimation=0
UseLongFileName=1
InsideCompressed=0
CAB_FixedSize=0
CAB_ResvCodeSigning=0
RebootMode=N
InstallPrompt=
DisplayLicense=
FinishMessage=
TargetName=$installerPath
FriendlyName=AI邪修视频提示词优化器（尹晨俱乐部会员专用版）
AppLaunched=install.cmd
PostInstallCmd=<None>
AdminQuietInstCmd=
UserQuietInstCmd=install.cmd
SourceFiles=SourceFiles
[SourceFiles]
SourceFiles0=$stageDir\
[SourceFiles0]
%FILE0%=payload.zip
%FILE1%=install.ps1
%FILE2%=install.cmd
[Strings]
FILE0=payload.zip
FILE1=install.ps1
FILE2=install.cmd
"@
Set-Content -LiteralPath $sedPath -Value $sed -Encoding Unicode
& "$env:SystemRoot\System32\iexpress.exe" /N /Q $sedPath
# IExpress may return a non-zero native exit code after successfully writing the
# package. The output file is the reliable success criterion.
$global:LASTEXITCODE = 0

if (-not (Test-Path -LiteralPath $installerPath)) {
    throw "安装包生成失败：$installerPath"
}
Get-FileHash -Algorithm SHA256 -LiteralPath $installerPath
