$ErrorActionPreference = "Stop"

$appName = "AI邪修视频提示词优化器（尹晨俱乐部会员专用版）"
$installDir = Join-Path $env:LOCALAPPDATA "Programs\AI-Xiexiu-Video-Prompt-Studio"
$sourceZip = Join-Path $PSScriptRoot "payload.zip"
$tempDir = Join-Path $env:TEMP ("AI-Xiexiu-Install-" + [guid]::NewGuid().ToString("N"))

New-Item -ItemType Directory -Path $tempDir -Force | Out-Null
try {
    Expand-Archive -LiteralPath $sourceZip -DestinationPath $tempDir -Force
    New-Item -ItemType Directory -Path $installDir -Force | Out-Null
    Copy-Item -Path (Join-Path $tempDir "*") -Destination $installDir -Recurse -Force

    $exePath = Join-Path $installDir "AI-Xiexiu-Video-Prompt-Studio.exe"
    $shell = New-Object -ComObject WScript.Shell
    $desktopShortcut = $shell.CreateShortcut((Join-Path ([Environment]::GetFolderPath("Desktop")) "$appName.lnk"))
    $desktopShortcut.TargetPath = $exePath
    $desktopShortcut.WorkingDirectory = $installDir
    $desktopShortcut.IconLocation = "$exePath,0"
    $desktopShortcut.Save()

    $startDir = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs\AI邪修视频提示词优化器"
    New-Item -ItemType Directory -Path $startDir -Force | Out-Null
    $startShortcut = $shell.CreateShortcut((Join-Path $startDir "$appName.lnk"))
    $startShortcut.TargetPath = $exePath
    $startShortcut.WorkingDirectory = $installDir
    $startShortcut.IconLocation = "$exePath,0"
    $startShortcut.Save()

    Start-Process -FilePath $exePath
    Add-Type -AssemblyName PresentationFramework
    [System.Windows.MessageBox]::Show("安装完成，桌面和开始菜单快捷方式已创建。", $appName) | Out-Null
}
finally {
    Remove-Item -LiteralPath $tempDir -Recurse -Force -ErrorAction SilentlyContinue
}
