$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
if (-not (Test-Path -LiteralPath '.venv-runtime/Scripts/python.exe')) {
    py -3.12 -m venv .venv-runtime
    if ($LASTEXITCODE -ne 0) { throw 'Python 3.12 ortamı oluşturulamadı.' }
}
& ./.venv-runtime/Scripts/python.exe -m pip install -r requirements-runtime.lock
if ($LASTEXITCODE -ne 0) { throw 'Bağımlılıklar kurulamadı.' }
& ./.venv-runtime/Scripts/python.exe -m pip check
if ($LASTEXITCODE -ne 0) { throw 'Bağımlılık çakışması bulundu.' }
& ./.venv-runtime/Scripts/python.exe -c "import PySide6, langchain_core, openai, win32api; print('Temel moduller hazir')"
if ($LASTEXITCODE -ne 0) { throw 'Temel modüller yüklenemedi.' }
Write-Host 'Çalıştırma: ./.venv-runtime/Scripts/python.exe arayuz.py'
Write-Host 'Ses için requirements-voice.txt ayrıca kurulmalıdır. Yerel modeller README adımlarıyla hazırlanmalıdır.'
