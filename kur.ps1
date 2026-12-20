# Tek komutla kurulum (Windows PowerShell):
#   powershell -ExecutionPolicy Bypass -File .\kur.ps1
# Python sanal ortamı kurar, paketleri yükler, .env yoksa anahtarları ve kanalı sorarak oluşturur.
# Bot her zaman Binance DEMO hesabıyla çalışır (gerçek para yok).
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$python = Get-Command python -ErrorAction SilentlyContinue
if (-not $python) {
    Write-Host "Python bulunamadı. Kur: winget install Python.Python.3.11  (sonra bu betiği tekrar çalıştır)"
    exit 1
}
$surum = & python -c "import sys; print(sys.version_info >= (3, 10))"
if ($surum -ne "True") { Write-Host "Python 3.10 ya da üstü gerekli."; exit 1 }

if (-not (Test-Path .venv)) {
    Write-Host "[1/3] Sanal ortam kuruluyor..."
    python -m venv .venv
}
Write-Host "[2/3] Paketler yükleniyor..."
& .\.venv\Scripts\python.exe -m pip install -q --upgrade pip
& .\.venv\Scripts\python.exe -m pip install -q -r requirements.txt

if (Test-Path .env) {
    Write-Host "[3/3] .env zaten var, dokunulmadı."
} else {
    Write-Host "[3/3] .env oluşturuluyor. Binance DEMO hesabının anahtarlarını gir (demo.binance.com > API Management)."
    Write-Host "      API anahtarında para çekme izni KAPALI olmalı."
    $binanceKey = Read-Host "Binance demo API key"
    $binanceSecret = Read-Host "Binance demo API secret" -AsSecureString
    $geminiKey = Read-Host "Gemini API key (aistudio.google.com)" -AsSecureString
    $kanal = Read-Host "Telegram kanal adları (t.me/s/<kanal>, birden fazlaysa virgülle ayır)"
    $duz = { param($s) [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($s)) }
    # .Replace: düz metin değiştirme (anahtardaki $ gibi karakterler regex olarak yorumlanmasın)
    $icerik = (Get-Content .env.example -Raw -Encoding utf8).
        Replace("your_binance_api_key", $binanceKey.Trim()).
        Replace("your_binance_secret_key", (& $duz $binanceSecret).Trim()).
        Replace("your_gemini_api_key", (& $duz $geminiKey).Trim()).
        Replace("kanal_adi", ($kanal -replace "\s", "" -replace "@", ""))
    Set-Content -Path .env -Value $icerik -Encoding utf8
    Write-Host "      .env yazıldı (repoya girmez)."
}

Write-Host ""
Write-Host "Hazır. Komutlar:"
Write-Host "  .\.venv\Scripts\python.exe -m streamlit run app.py   # panel"
Write-Host "  .\.venv\Scripts\python.exe main.py                   # tek tur, terminalde"
Write-Host "  .\.venv\Scripts\python.exe backtest.py --gun 7       # backtest"
