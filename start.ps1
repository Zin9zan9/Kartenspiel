# Startet das Kartenspiel mit einem Klick:
#   1. richtet beim ersten Mal Python-Umgebung ein
#   2. startet den Spielserver
#   3. startet einen Cloudflare-Tunnel (Internet-Adresse für die Freundin)
#   4. legt einen Raum an, kopiert den Einladungslink und öffnet das Spiel im Browser
# Beenden: Enter drücken oder das Fenster schließen.

param(
    [int]$Port = 8000,
    [switch]$OhneTunnel,   # nur im eigenen WLAN spielen
    [switch]$Selbsttest    # für Tests: kein Browser, kein Warten, danach wieder beenden
)

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$Host.UI.RawUI.WindowTitle = "Kartenspiel"

function Write-Step($text) { Write-Host "`n>> $text" -ForegroundColor Yellow }

# --- 1. Python-Umgebung --------------------------------------------------------
$python = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    Write-Step "Erster Start: richte Python-Umgebung ein (dauert etwa 1 Minute) ..."
    python -m venv .venv
    & $python -m pip install --quiet --disable-pip-version-check -r requirements.txt
}

# --- 2. cloudflared suchen (und beim ersten Mal anbieten zu installieren) ------
function Find-Cloudflared {
    $cmd = Get-Command cloudflared -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    $candidates = @(
        "$env:LOCALAPPDATA\Microsoft\WinGet\Links\cloudflared.exe",
        "${env:ProgramFiles(x86)}\cloudflared\cloudflared.exe",
        "$env:ProgramFiles\cloudflared\cloudflared.exe"
    )
    return $candidates | Where-Object { Test-Path $_ } | Select-Object -First 1
}

$cloudflared = $null
if (-not $OhneTunnel) {
    $cloudflared = Find-Cloudflared
    if (-not $cloudflared) {
        Write-Host "`nFür das Spielen über das Internet wird 'cloudflared' gebraucht (kostenlos, von Cloudflare)."
        $answer = Read-Host "Jetzt installieren? (j/n)"
        if ($answer -match "^[jJyY]") {
            winget install --id Cloudflare.cloudflared --silent --accept-source-agreements --accept-package-agreements
            $cloudflared = Find-Cloudflared
        }
        if (-not $cloudflared) {
            Write-Host "Ohne cloudflared geht es nur im eigenen WLAN weiter." -ForegroundColor DarkYellow
        }
    }
}

# --- 3. Server starten ------------------------------------------------------------
$logs = Join-Path $PSScriptRoot "logs"
New-Item -ItemType Directory -Force $logs | Out-Null

Write-Step "Starte Spielserver ..."
$server = Start-Process $python -ArgumentList "-m", "uvicorn", "server.main:app", "--host", "0.0.0.0", "--port", $Port `
    -NoNewWindow -PassThru -RedirectStandardOutput "$logs\server.log" -RedirectStandardError "$logs\server-fehler.log"
$tunnel = $null

try {
    $up = $false
    for ($i = 0; $i -lt 40 -and -not $up; $i++) {
        Start-Sleep -Milliseconds 250
        try { Invoke-WebRequest "http://127.0.0.1:$Port/" -UseBasicParsing -TimeoutSec 2 | Out-Null; $up = $true } catch {}
        if ($server.HasExited) { break }
    }
    if (-not $up) { throw "Der Server startet nicht. Details: $logs\server-fehler.log (läuft er vielleicht schon?)" }

    # --- 4. Tunnel starten ---------------------------------------------------------
    $baseUrl = $null
    if ($cloudflared) {
        Write-Step "Öffne Internet-Tunnel (dauert ein paar Sekunden) ..."
        $tunnelLog = "$logs\tunnel.log"
        Remove-Item $tunnelLog -ErrorAction SilentlyContinue
        $tunnel = Start-Process $cloudflared -ArgumentList "tunnel", "--no-autoupdate", "--url", "http://127.0.0.1:$Port" `
            -NoNewWindow -PassThru -RedirectStandardOutput "$logs\tunnel-out.log" -RedirectStandardError $tunnelLog
        for ($i = 0; $i -lt 60 -and -not $baseUrl; $i++) {
            Start-Sleep -Milliseconds 500
            if (Test-Path $tunnelLog) {
                $m = Select-String -Path $tunnelLog -Pattern "https://[a-z0-9-]+\.trycloudflare\.com" | Select-Object -First 1
                if ($m) { $baseUrl = $m.Matches[0].Value }
            }
        }
        if ($baseUrl) {
            # Die neue Adresse braucht manchmal einen Moment, bis sie erreichbar ist
            for ($i = 0; $i -lt 20; $i++) {
                try { Invoke-WebRequest "$baseUrl/" -UseBasicParsing -TimeoutSec 3 | Out-Null; break } catch { Start-Sleep 1 }
            }
        } else {
            Write-Host "Tunnel ließ sich nicht öffnen, spiele im WLAN weiter. Details: $tunnelLog" -ForegroundColor DarkYellow
        }
    }

    $lanIp = Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue |
        Where-Object { $_.PrefixOrigin -in "Dhcp", "Manual" -and $_.IPAddress -notlike "169.*" -and $_.IPAddress -ne "127.0.0.1" } |
        Select-Object -First 1 -ExpandProperty IPAddress
    $lanUrl = "http://${lanIp}:$Port"
    if (-not $baseUrl) { $baseUrl = $lanUrl }

    # --- 5. Raum anlegen, Link kopieren, Browser öffnen ------------------------------
    $letters = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789".ToCharArray()
    $room = -join (1..4 | ForEach-Object { $letters | Get-Random })
    $invite = "$baseUrl/?room=$room"

    if (-not $Selbsttest) { Set-Clipboard -Value $invite }
    Write-Host ""
    Write-Host "===============================================================" -ForegroundColor Green
    Write-Host "  Das Spiel läuft!" -ForegroundColor Green
    Write-Host ""
    Write-Host "  Einladungslink (ist schon in der Zwischenablage):"
    Write-Host "  $invite" -ForegroundColor Cyan
    Write-Host ""
    Write-Host "  -> einfach per WhatsApp & Co. einfügen und abschicken."
    if ($baseUrl -eq $lanUrl) { Write-Host "  (Dieser Link funktioniert nur im eigenen WLAN.)" -ForegroundColor DarkYellow }
    Write-Host "===============================================================" -ForegroundColor Green

    if ($Selbsttest) {
        Invoke-WebRequest "http://127.0.0.1:$Port/?room=$room" -UseBasicParsing | Out-Null
        Write-Host "Selbsttest ok."
        return
    }

    Start-Process $invite
    Write-Host "`nZum Beenden Enter drücken (oder dieses Fenster schließen)."
    Read-Host | Out-Null
}
catch {
    Write-Host "`nFehler: $_" -ForegroundColor Red
    if (-not $Selbsttest) { Read-Host "Enter zum Schließen" | Out-Null }
}
finally {
    foreach ($p in @($tunnel, $server)) {
        if ($p -and -not $p.HasExited) { Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue }
    }
}
