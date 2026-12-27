# Kullanıcıya özel, isteğe bağlı Gezgin ve Chromium kaydı.
[CmdletBinding()]
param(
    [ValidatePattern('^[a-p]{32}$')][string]$ExtensionId,
    [ValidateSet('Chrome','Edge')][string]$Browser = 'Chrome',
    [switch]$Explorer,
    [switch]$Remove,
    [string]$Python
)
$ErrorActionPreference = 'Stop'
if (-not ($Explorer -or $ExtensionId)) { throw 'Specify -Explorer or -ExtensionId.' }
if (-not $Remove) {
    if (-not $Python) {
        $Python = @('.venv-runtime\Scripts\python.exe', '.venv\Scripts\python.exe') |
            ForEach-Object { Join-Path $PSScriptRoot $_ } |
            Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
    }
    if (-not $Python) { throw 'Specify -Python with the full path to python.exe.' }
    $Python = (Resolve-Path -LiteralPath $Python).Path
    $scriptFile = Join-Path $PSScriptRoot 'anywhere_host.py'
}
$reg = [Microsoft.Win32.Registry]::CurrentUser
function Set-AnywhereKey([string]$Path, [string]$Value) {
    $key = $reg.CreateSubKey($Path)
    try { $key.SetValue('', $Value, [Microsoft.Win32.RegistryValueKind]::String) }
    finally { $key.Dispose() }
}
if ($Explorer) {
    foreach ($kind in @('*', 'Directory')) {
        $path = "Software\Classes\$kind\shell\MFYAI.Anywhere"
        if ($Remove) {
            $reg.DeleteSubKey("$path\command", $false)
            $reg.DeleteSubKey($path, $false)
        } else {
            $pyw = Join-Path (Split-Path -Parent $Python) 'pythonw.exe'
            if (-not (Test-Path -LiteralPath $pyw)) { throw 'pythonw.exe missing.' }
            Set-AnywhereKey $path "MFYAI'a sor"
            Set-AnywhereKey "$path\command" ('"{0}" "{1}" --path "%1"' -f $pyw, $scriptFile)
        }
    }
}
if ($ExtensionId) {
    $vendor = if ($Browser -eq 'Chrome') { 'Google\Chrome' } else { 'Microsoft\Edge' }
    $path = "Software\$vendor\NativeMessagingHosts\com.mfyai.anywhere"
    $folder = Join-Path $env:LOCALAPPDATA "MFYAI\Anywhere\$Browser"
    $cmd = Join-Path $folder 'host.cmd'
    $manifest = Join-Path $folder 'host.json'
    if ($Remove) {
        $reg.DeleteSubKey($path, $false)
        foreach ($file in @($cmd, $manifest)) {
            if (Test-Path -LiteralPath $file) { Remove-Item -LiteralPath $file }
        }
    } else {
        [void][IO.Directory]::CreateDirectory($folder)
        $utf8 = [Text.UTF8Encoding]::new($false)
        $line = ('@"{0}" -u "{1}"' -f $Python.Replace('%','%%'), $scriptFile.Replace('%','%%'))
        [IO.File]::WriteAllText($cmd, "@echo off`r`nchcp 65001 >nul`r`n$line`r`n", $utf8)
        $json = @{
            name = 'com.mfyai.anywhere'
            description = 'MFYAI Anywhere'
            path = $cmd
            type = 'stdio'
            allowed_origins = @("chrome-extension://$ExtensionId/")
        } | ConvertTo-Json
        [IO.File]::WriteAllText($manifest, $json, $utf8)
        Set-AnywhereKey $path $manifest
    }
}
