# Strudy tek adımda: eksik araçları, ortamları, modelleri ve uygulamayı kurar, sonra her şeyi başlatır.
# scripts/strudy.cmd bu dosyayı çalıştırır.
#   scripts/strudy.cmd            kur (eksikse) + sunucu + tarayıcı + yeni PDF izleyici
#   scripts/strudy.cmd -Denetle   hiçbir şey kurmadan neyin eksik olduğunu göster
#   scripts/strudy.cmd -Kur       yalnızca kur, başlatma
# Model seçimi proje kökündeki .env dosyasındadır (bkz. .env.example).
param([switch]$Denetle, [switch]$Kur)
$ErrorActionPreference = "Stop"
$Root = Split-Path $PSScriptRoot -Parent
$Reader = Join-Path $Root "reader"
$missing = New-Object System.Collections.Generic.List[string]

function Say([string]$text, [string]$color = "Gray") { Write-Host $text -ForegroundColor $color }

# --- .env: ortam değişkeni önce gelir, boş değerler atlanır ---
$envFile = Join-Path $Root ".env"
if (Test-Path $envFile) {
  foreach ($line in Get-Content $envFile -Encoding UTF8) {
    if ($line -match '^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$') {
      $key = $Matches[1]; $value = $Matches[2].Trim()
      if ($value -match '^(["''])(.*)\1$') { $value = $Matches[2] } elseif ($value -match '^(.*?)\s+#') { $value = $Matches[1] }
      if ($value -and -not [Environment]::GetEnvironmentVariable($key)) { Set-Item "env:$key" $value }
    }
  }
}
# 8766: yeni PDF izleyicisi de bu portu kullanır.
$Port = if ($env:STRUDY_LAUNCH_PORT) { [int]$env:STRUDY_LAUNCH_PORT } else { 8766 }
$H = if ($env:STRUDY_HOME) { $env:STRUDY_HOME } else { Join-Path $env:USERPROFILE ".strudy" }
$voice = if ($env:STRUDY_VOICE_ENGINE) { $env:STRUDY_VOICE_ENGINE.ToLower() } else { "voxcpm" }
if ($voice -notin @("voxcpm", "ming", "kokoro")) { throw "STRUDY_VOICE_ENGINE voxcpm, ming veya kokoro olmalı: $voice" }
$env:PYTHONUTF8 = "1"

function Update-Path {
  # winget kurulumundan sonra yeni PATH bu pencerede de geçerli olsun (yalnızca okunur, değiştirilmez).
  $env:Path = @([Environment]::GetEnvironmentVariable("Path", "Machine"), [Environment]::GetEnvironmentVariable("Path", "User"), $env:Path) -join ";"
}

function Assert-Space([string]$path, [double]$gb, [string]$what) {
  $drive = (Resolve-Path -LiteralPath (& { $p = $path; while (-not (Test-Path $p)) { $p = Split-Path $p -Parent }; $p })).Drive
  $free = [math]::Round($drive.Free / 1GB, 1)
  if ($free -lt $gb + 3) {
    throw "Diskte yer yok: $what için yaklaşık $gb GB gerekiyor, $($drive.Name): sürücüsünde $free GB boş (en az 3 GB boş kalmalı). Yer açıp tekrar çalıştır."
  }
}

function Install-Tool([string]$command, [string]$id, [string]$why) {
  if (Get-Command $command -ErrorAction SilentlyContinue) { Say "hazır      $command"; return }
  if ($Denetle) { $missing.Add($command); Say "eksik      $command ($why)" Yellow; return }
  if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
    throw "$command bulunamadı ve winget yok. $command programını elle kur ($why)."
  }
  Say "kuruluyor  $command ($why)" Cyan
  winget install --id $id -e --source winget
  if ($LASTEXITCODE) { throw "$command kurulamadı (winget çıkış kodu $LASTEXITCODE)." }
  Update-Path
  if (-not (Get-Command $command -ErrorAction SilentlyContinue)) { throw "$command kuruldu ama bulunamadı. Pencereyi kapatıp scripts/strudy.cmd'yi tekrar çalıştır." }
}

function Find-Node {
  $node = Get-Command node -ErrorAction SilentlyContinue
  if ($node) { return $node.Source }
  foreach ($dir in @($env:NVM_HOME, (Join-Path $env:LOCALAPPDATA "nvm"))) {
    if ($dir -and (Test-Path $dir)) {
      $found = Get-ChildItem $dir -Directory -Filter "v2*" | Sort-Object { [version]($_.Name.TrimStart("v")) } -Descending |
        ForEach-Object { Join-Path $_.FullName "node.exe" } | Where-Object { Test-Path $_ } | Select-Object -First 1
      if ($found) { return $found }
    }
  }
  return $null
}

function Test-Ollama {
  try { Invoke-RestMethod "http://127.0.0.1:11434/api/tags" -TimeoutSec 2 | Out-Null; return $true } catch { return $false }
}

function Test-Server {
  try { Invoke-RestMethod "http://127.0.0.1:$Port/api/v1/health" -TimeoutSec 2 | Out-Null; return $true } catch { return $false }
}

Say "Strudy hazırlanıyor ($(if ($Denetle) { 'yalnızca denetim' } else { 'eksikler kurulacak' }))" White

# 1) Araçlar
Say "`nAraçlar" White
Install-Tool uv astral-sh.uv "Python ortamları"
Install-Tool git Git.Git "Ming ses modeli ve Kit kaynakları"
Install-Tool ffmpeg Gyan.FFmpeg "ses ve video kodlama"
Install-Tool ollama Ollama.Ollama "yerel metin ve görsel modelleri"

# 2) Python ortamları: ana boru hattı ve seçili ses motoru
Say "`nOrtamlar ($H)" White
$envs = @("main", $voice)
$todo = @($envs | Where-Object { -not (Test-Path (Join-Path $H "$_\Scripts\python.exe")) -or (Test-Path (Join-Path $H "$_.strudy-installing")) })
foreach ($e in $envs) { if ($e -notin $todo) { Say "hazır      ortam $e" } }
if ($todo) {
  if ($Denetle) { foreach ($e in $todo) { $missing.Add("ortam $e"); Say "eksik      ortam $e (~7 GB)" Yellow } }
  else {
    Assert-Space $H (7 * $todo.Count) ("ortamlar: " + ($todo -join ", "))
    Push-Location
    try { & (Join-Path $PSScriptRoot "setup.ps1") -Only $todo } finally { Pop-Location }
  }
}
$Py = Join-Path $H "main\Scripts\python.exe"

# 3) Ollama
Say "`nModeller" White
if (Get-Command ollama -ErrorAction SilentlyContinue) {
  if (-not (Test-Ollama)) {
    Say "Ollama başlatılıyor…"
    Start-Process ollama -ArgumentList "serve" -WindowStyle Hidden
    for ($i = 0; $i -lt 30 -and -not (Test-Ollama); $i++) { Start-Sleep -Milliseconds 500 }
  }
}

# 4) Modeller (Hugging Face önbelleği ve Ollama)
if (Test-Path $Py) {
  $args4 = @((Join-Path $Reader "models.py")) + $(if ($Denetle) { @("--check") } else { @() })
  & $Py @args4
  if ($LASTEXITCODE) { if ($Denetle) { $missing.Add("modeller") } else { throw "Modeller hazırlanamadı. Yukarıdaki kaydı kontrol et." } }
} else { Say "Ana ortam olmadan modeller denetlenemez." Yellow }

# 5) Uygulama (web derlemesi)
Say "`nUygulama" White
$App = Join-Path $Reader "app"
if (Test-Path (Join-Path $App "dist\index.html")) { Say "hazır      web uygulaması" }
elseif ($Denetle) { $missing.Add("web uygulaması"); Say "eksik      web uygulaması (derlenecek, ~1.5 GB)" Yellow }
else {
  $node = Find-Node
  if (-not $node) { Install-Tool node OpenJS.NodeJS.LTS "web uygulamasını derlemek"; $node = Find-Node }
  Assert-Space $App 1.5 "web uygulaması"
  $env:Path = (Split-Path $node -Parent) + ";" + $env:Path
  Push-Location $App
  try {
    Say "derleniyor web uygulaması" Cyan
    & $node sync-kit.mjs; if ($LASTEXITCODE) { throw "Kit indirilemedi." }
    & npx --yes pnpm@10.30.1 install --frozen-lockfile; if ($LASTEXITCODE) { throw "Uygulama bağımlılıkları kurulamadı." }
    & npx --yes pnpm@10.30.1 run build:web; if ($LASTEXITCODE) { throw "Web uygulaması derlenemedi." }
  } finally { Pop-Location }
}

if ($Denetle) {
  if ($missing.Count) { Say "`nEksik: $($missing -join ', '). Kurmak için scripts/strudy.cmd'yi çalıştır." Yellow; exit 1 }
  Say "`nHer şey hazır." Green; exit 0
}
if ($Kur) { Say "`nKurulum tamam." Green; exit 0 }

# 6) Başlat: sunucu, tarayıcı, yeni PDF izleyici
Say "`nBaşlatılıyor" White
$server = $null
function Stop-Tree([int]$id) { & taskkill /PID $id /T /F 2>&1 | Out-Null }
if (Test-Server) { Say "Sunucu zaten açık." }
else {
  $listen = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
  if ($listen) {
    $owner = Get-CimInstance Win32_Process -Filter "ProcessId=$($listen.OwningProcess)"
    if ($owner.CommandLine -notmatch 'serve\.py') { throw "Port $Port başka bir program tarafından kullanılıyor: $($owner.CommandLine)" }
    Say "Port $Port'da eski bir Strudy sunucusu açık (süreç $($owner.ProcessId)). Yeni sürüm için kapatılması gerekiyor." Yellow
    if ((Read-Host "Kapatılsın mı? [E/h]") -notmatch '^\s*(e|evet|y|yes)?\s*$') { throw "Port $Port dolu. Eski sunucuyu kapatıp scripts/strudy.cmd'yi tekrar çalıştır." }
    $parent = Get-CimInstance Win32_Process -Filter "ProcessId=$($owner.ParentProcessId)" -ErrorAction SilentlyContinue
    if ($parent -and $parent.CommandLine -match 'serve\.py') { Stop-Tree $parent.ProcessId }
    Stop-Tree $owner.ProcessId
    for ($i = 0; $i -lt 20 -and (Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue); $i++) { Start-Sleep -Milliseconds 250 }
  }
  $server = Start-Process $Py -ArgumentList @((Join-Path $Reader "serve.py"), "--port", $Port) -WindowStyle Hidden -PassThru
  for ($i = 0; $i -lt 40 -and -not $server.HasExited -and -not (Test-Server); $i++) { Start-Sleep -Milliseconds 250 }
  if (-not (Test-Server)) { throw "Sunucu başlamadı. Hatayı görmek için elle çalıştır: $Py reader\serve.py --port $Port" }
}
$url = "http://127.0.0.1:$Port/"
Say "Strudy açık: $url" Green
if ($env:STRUDY_OPEN -ne "0") { Start-Process $url }
try {
  if ($env:STRUDY_WATCH -eq "0") {
    Say "Yeni PDF izleme kapalı (STRUDY_WATCH=0). Kapatmak için bu pencereyi kapat veya Ctrl+C."
    if ($server) { $server.WaitForExit() } else { while ($true) { Start-Sleep 3600 } }
  } else {
    Say "sources klasörüne kopyalanan yeni PDF'ler otomatik işlenir. Kapatmak için Ctrl+C."
    & (Join-Path $PSScriptRoot "produce-all.cmd") --watch
  }
} finally {
  if ($server -and -not $server.HasExited) { Stop-Tree $server.Id; Say "Sunucu kapatıldı." }
}
