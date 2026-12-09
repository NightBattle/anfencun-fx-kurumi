# 打包 Windows 版：一个「文件夹版」（启动最快、最稳）和一个「单文件版」。
# 用法：在仓库根目录执行  powershell -ExecutionPolicy Bypass -File tools\build_exe.ps1
# 产物：
#   _build\dist\FX久留美交易终端.exe              单文件版
#   _build\dist-onedir\FX久留美交易终端\          文件夹版
#   _build\FX久留美交易终端-win64.zip             文件夹版压缩包（发给别人用这个）

$ErrorActionPreference = "Stop"

$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $root

$src = Join-Path $root "FX久留美"
$assets = Join-Path $src "assets"
$icon = Join-Path $assets "kurumi.ico"
$versionFile = Join-Path $root "tools\version_info.txt"
$dest = Join-Path $root "_build"
$name = "FX久留美交易终端"

if (-not (Test-Path $icon)) {
    Write-Host "缺少图标，正在生成 kurumi.ico ..."
    python (Join-Path $src "tools\make_icon.py")
}

$common = @(
    "--noconfirm", "--clean",
    "--name", $name,
    "--icon", $icon,
    "--add-data", "$assets;assets",
    "--version-file", $versionFile
)

Write-Host "=== 1/2 打包文件夹版 ==="
python -m PyInstaller @common --onedir `
    --distpath (Join-Path $dest "dist-onedir") `
    --workpath (Join-Path $dest "work-onedir") `
    --specpath (Join-Path $dest "spec-onedir") `
    (Join-Path $src "fx_terminal.py")

Write-Host "=== 2/2 打包单文件版 ==="
python -m PyInstaller @common --onefile `
    --distpath (Join-Path $dest "dist") `
    --workpath (Join-Path $dest "work") `
    --specpath (Join-Path $dest "spec") `
    (Join-Path $src "fx_terminal.py")

$folder = Join-Path $dest "dist-onedir\$name"
$zip = Join-Path $dest "FX久留美交易终端-win64.zip"
if (Test-Path $zip) { Remove-Item $zip -Force }
if (Test-Path $folder) {
    Compress-Archive -Path $folder -DestinationPath $zip
    $zipSize = [math]::Round((Get-Item $zip).Length / 1MB, 1)
    Write-Host "文件夹版压缩包：$zip（$zipSize MB）"
}

$exe = Join-Path $dest "dist\$name.exe"
if (Test-Path $exe) {
    $size = [math]::Round((Get-Item $exe).Length / 1MB, 1)
    Write-Host "单文件版：$exe（$size MB）"
}

Write-Host "打包完成"
