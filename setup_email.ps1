# Interactive setup for real Gmail password-reset email (RISE).
# Run from PowerShell:  .\setup_email.ps1
$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$template = Join-Path $root ".env.example"
$envPath = Join-Path $root ".env"
$python = Join-Path $root ".venv\Scripts\python.exe"

Write-Host ""
Write-Host "RISE - Gmail setup for Forgot password" -ForegroundColor Green
Write-Host "---------------------------------------"
Write-Host "Use a Gmail App Password, not your normal Gmail password."
Write-Host "Create one at: https://myaccount.google.com/apppasswords"
Write-Host ""

$user = (Read-Host "Gmail address").Trim()
if ($user -notlike "*@*") { throw "Invalid email address." }

$securePassword = Read-Host "App Password (hidden, spaces are OK)" -AsSecureString
$plainPassword = [Runtime.InteropServices.Marshal]::PtrToStringAuto(
    [Runtime.InteropServices.Marshal]::SecureStringToBSTR($securePassword)
).Replace(" ", "")
if ($plainPassword -notmatch '^[A-Za-z0-9]{16}$') {
    throw "App Password must be exactly 16 letters/numbers. The value entered has $($plainPassword.Length). Generate a new one at https://myaccount.google.com/apppasswords"
}

$lines = Get-Content $template | ForEach-Object {
    if ($_ -match '^RISE_EMAIL_HOST_USER=') { "RISE_EMAIL_HOST_USER=$user" }
    elseif ($_ -match '^RISE_EMAIL_HOST_PASSWORD=') { "RISE_EMAIL_HOST_PASSWORD=$plainPassword" }
    elseif ($_ -match '^RISE_FROM_EMAIL=') { "RISE_FROM_EMAIL=RISE <$user>" }
    else { $_ }
}
Set-Content -Path $envPath -Value $lines -Encoding UTF8
$plainPassword = $null

Write-Host ""
Write-Host "Saved credentials to .env (git-ignored)." -ForegroundColor Yellow

Push-Location $root
try {
    Write-Host "Sending test email to $user ..." -ForegroundColor Cyan
    & $python manage.py test_email $user
    if ($LASTEXITCODE -ne 0) { throw "Test email failed. See the error above." }
} finally {
    Pop-Location
}

Write-Host ""
Write-Host "DONE. I-RESTART ang runserver (Ctrl+C then python manage.py runserver)" -ForegroundColor Green
Write-Host "para ma-load ang bagong email settings, then subukan ang Forgot password."
Write-Host "Kung wala pa rin: check ang Spam folder."
