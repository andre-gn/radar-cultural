# Bot Interativo do Radar Cultural SP (@radar_sp_al_bot)
# Lê exclusivamente variáveis de ambiente ou .telegram.secret.json (ignorado pelo git).
# Comandos: /hoje, /fds, /resumo, /gratis, /site, /ajuda e um comando para cada um dos 8 grupos:
# /shows, /festas, /cinema, /cultura, /cursos, /feiras, /danca, /esportes

param(
  [switch]$SendWelcome,
  [switch]$SendUpdateNotification,
  [string]$VersionTag = "v2.0"
)

$ErrorActionPreference = 'Continue'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$Token = $env:TELEGRAM_BOT_TOKEN
$GroupChatId = $env:TELEGRAM_CHAT_ID
$LocalSecretsPath = Join-Path $PSScriptRoot ".telegram.secret.json"
if ((-not $Token -or -not $GroupChatId) -and (Test-Path $LocalSecretsPath)) {
  $sec = Get-Content $LocalSecretsPath -Raw | ConvertFrom-Json
  if (-not $Token) { $Token = $sec.TELEGRAM_BOT_TOKEN }
  if (-not $GroupChatId) { $GroupChatId = $sec.TELEGRAM_CHAT_ID }
}
if (-not $Token) { throw "TELEGRAM_BOT_TOKEN não configurado." }

$SiteUrl = "https://andre-gn.github.io/radar-cultural/"
$IndexHtmlPath = Join-Path $PSScriptRoot "index.html"
$ApiBase = "https://api.telegram.org/bot$Token"

$CategoryLabels = [ordered]@{
  "shows"    = "🎸 01 · Shows & Festivais"
  "festas"   = "🪩 02 · Festas LGBTQIA+"
  "cinema"   = "🎬 03 · Cinema"
  "cultura"  = "🖼️ 04 · Exposições"
  "cursos"   = "🏺 05 · Oficinas & Cursos"
  "feiras"   = "🌿 06 · Feiras & Parques"
  "danca"    = "💃 07 · Dança (Forró & Vogue)"
  "esportes" = "🏐 08 · Esportes & Competições"
}

function Parse-EventsFromHtml {
  if (-not (Test-Path $IndexHtmlPath)) { return @() }
  $html = [IO.File]::ReadAllText($IndexHtmlPath, [Text.Encoding]::UTF8)
  $events = @()
  $pattern = '(?s)\{\s*id:\s*''([^'']+)''\s*,\s*category:\s*''([^'']+)''\s*,\s*title:\s*''([^'']+)''\s*,\s*subtitle:\s*''([^'']+)''\s*,\s*dateText:\s*''([^'']+)''\s*,\s*dates:\s*\[([^\]]*)\]\s*,\s*location:\s*''([^'']+)''\s*,\s*neighborhood:\s*''([^'']+)''\s*,\s*priceText:\s*''([^'']+)''\s*,\s*isFree:\s*(true|false)'
  $matchesList = [regex]::Matches($html, $pattern)
  foreach ($m in $matchesList) {
    $rawDates = $m.Groups[6].Value
    $dateArr = @()
    foreach ($dm in [regex]::Matches($rawDates, '''(\d{4}-\d{2}-\d{2})''')) {
      $dateArr += $dm.Groups[1].Value
    }
    $events += [PSCustomObject]@{
      id           = $m.Groups[1].Value
      category     = $m.Groups[2].Value
      title        = $m.Groups[3].Value
      subtitle     = $m.Groups[4].Value
      dateText     = $m.Groups[5].Value
      dates        = $dateArr
      location     = $m.Groups[7].Value
      neighborhood = $m.Groups[8].Value
      priceText    = $m.Groups[9].Value
      isFree       = ($m.Groups[10].Value -eq 'true')
    }
  }
  return $events
}

function Send-TelegramMessage($ChatId, $Text) {
  # Telegram limit is 4096 chars; split safely by chunks of ~3700 chars on line breaks
  $maxLen = 3700
  $lines = $Text -split "`n"
  $chunk = New-Object System.Text.StringBuilder
  foreach ($line in $lines) {
    if (($chunk.Length + $line.Length + 2) -gt $maxLen -and $chunk.Length -gt 0) {
      Send-SingleTelegramChunk -ChatId $ChatId -ChunkText $chunk.ToString()
      [void]$chunk.Clear()
    }
    [void]$chunk.AppendLine($line)
  }
  if ($chunk.Length -gt 0) {
    Send-SingleTelegramChunk -ChatId $ChatId -ChunkText $chunk.ToString()
  }
}

function Send-SingleTelegramChunk($ChatId, $ChunkText) {
  $payload = @{
    chat_id                  = $ChatId
    text                     = $ChunkText
    parse_mode               = "HTML"
    disable_web_page_preview = $true
  }
  $json = $payload | ConvertTo-Json -Depth 5 -Compress
  $bytes = [Text.Encoding]::UTF8.GetBytes($json)
  try {
    Invoke-RestMethod -Uri "$ApiBase/sendMessage" -Method Post -ContentType "application/json; charset=utf-8" -Body $bytes | Out-Null
  } catch {
    Write-Warning "Erro ao enviar mensagem: $_"
  }
}

function Register-BotCommands {
  $commands = @(
    @{ command = "hoje";     description = "Eventos de hoje em SP" }
    @{ command = "fds";      description = "Eventos do próximo fim de semana" }
    @{ command = "resumo";   description = "Contagem de eventos por grupo + comandos" }
    @{ command = "shows";    description = "01 · Todos os eventos de Shows & Festivais" }
    @{ command = "festas";   description = "02 · Todos os eventos de Festas LGBTQIA+" }
    @{ command = "cinema";   description = "03 · Todos os eventos de Cinema" }
    @{ command = "cultura";  description = "04 · Todos os eventos de Exposições" }
    @{ command = "cursos";   description = "05 · Todos os eventos de Oficinas & Cursos" }
    @{ command = "feiras";   description = "06 · Todos os eventos de Feiras & Parques" }
    @{ command = "danca";    description = "07 · Todos os eventos de Dança (Forró & Vogue)" }
    @{ command = "esportes"; description = "08 · Todos os eventos de Esportes & Competições" }
    @{ command = "gratis";   description = "Eventos com entrada 100% gratuita" }
    @{ command = "site";     description = "Link do site interativo do Radar Cultural" }
    @{ command = "ajuda";    description = "Menu completo de comandos" }
  )
  $body = @{ commands = $commands } | ConvertTo-Json -Depth 4 -Compress
  $bytes = [Text.Encoding]::UTF8.GetBytes($body)
  Invoke-RestMethod -Uri "$ApiBase/setMyCommands" -Method Post -ContentType "application/json; charset=utf-8" -Body $bytes | Out-Null
}

function Escape-Html($s) {
  if (-not $s) { return "" }
  return $s.Replace('&','&amp;').Replace('<','&lt;').Replace('>','&gt;')
}

function Format-SingleCategoryList($CatKey, $AllEvents) {
  $catName = $CategoryLabels[$CatKey]
  $items = @($AllEvents | Where-Object { $_.category -eq $CatKey })
  $freeCount = @($items | Where-Object { $_.isFree }).Count

  $sb = New-Object System.Text.StringBuilder
  [void]$sb.AppendLine("<b>$catName</b>")
  [void]$sb.AppendLine("<i>$($items.Count) eventos na programação ($freeCount gratuitos) · 06/12 a 20/12</i>`n")

  $idx = 1
  foreach ($ev in $items) {
    $freeBadge = if ($ev.isFree) { " 🟢 <b>[GRÁTIS]</b>" } else { "" }
    [void]$sb.AppendLine("$idx. <b>$(Escape-Html $ev.title)</b>$freeBadge")
    [void]$sb.AppendLine("   📅 $(Escape-Html $ev.dateText)")
    [void]$sb.AppendLine("   📍 $(Escape-Html $ev.location) ($(Escape-Html $ev.neighborhood))")
    [void]$sb.AppendLine("   🎟️ $(Escape-Html $ev.priceText)")
    [void]$sb.AppendLine("")
    $idx++
  }
  [void]$sb.AppendLine("🌐 <b>Ver detalhes e links no site:</b> $SiteUrl")
  return $sb.ToString()
}

function Format-EventsList($EventsList, $HeaderTitle, $SubtitleRange) {
  if (-not $EventsList -or $EventsList.Count -eq 0) {
    return "<b>$HeaderTitle</b>`n<i>$SubtitleRange</i>`n`nNenhum evento cadastrado para este recorte exato.`n🌐 Veja a programação completa: $SiteUrl"
  }

  $sb = New-Object System.Text.StringBuilder
  [void]$sb.AppendLine("<b>$HeaderTitle</b>")
  [void]$sb.AppendLine("<i>$SubtitleRange — Total: $($EventsList.Count) opções</i>`n")

  foreach ($key in $CategoryLabels.Keys) {
    $catItems = @($EventsList | Where-Object { $_.category -eq $key })
    if ($catItems.Count -eq 0) { continue }
    $catName = $CategoryLabels[$key]
    [void]$sb.AppendLine("<b>$catName ($($catItems.Count))</b>")
    foreach ($ev in $catItems) {
      $freeBadge = if ($ev.isFree) { " [GRÁTIS]" } else { "" }
      [void]$sb.AppendLine("• <b>$(Escape-Html $ev.title)</b>$freeBadge")
      [void]$sb.AppendLine("  📅 $(Escape-Html $ev.dateText) | 📍 $(Escape-Html $ev.location)")
    }
    [void]$sb.AppendLine("")
  }
  [void]$sb.AppendLine("🌐 <b>Abrir Painel Interativo:</b> $SiteUrl")
  return $sb.ToString()
}

function Build-CommandResponse($Cmd, $ArgText = "") {
  $allEvents = Parse-EventsFromHtml
  $now = Get-Date
  $todayStr = $now.ToString("yyyy-MM-dd")
  $todayBr  = $now.ToString("dd/MM/yyyy")

  switch -Regex ($Cmd) {
    '^/(shows|show)'         { return Format-SingleCategoryList "shows" $allEvents }
    '^/(festas|festa)'       { return Format-SingleCategoryList "festas" $allEvents }
    '^/(cinema|filmes)'      { return Format-SingleCategoryList "cinema" $allEvents }
    '^/(cultura|exposicoes)' { return Format-SingleCategoryList "cultura" $allEvents }
    '^/(cursos|oficinas)'    { return Format-SingleCategoryList "cursos" $allEvents }
    '^/(feiras|parques)'     { return Format-SingleCategoryList "feiras" $allEvents }
    '^/(danca|forro|vogue)'  { return Format-SingleCategoryList "danca" $allEvents }
    '^/(esportes|volei)'     { return Format-SingleCategoryList "esportes" $allEvents }

    '^/(site|link)' {
      return "🌐 <b>Radar Cultural SP — Painel Interativo ($VersionTag)</b>`n`n👉 <a href=""$SiteUrl"">$SiteUrl</a>`n`n• <b>Janela ativa:</b> 06/12 a 20/12/2026`n• <b>Roda de 8 Agentes:</b> Shows, Festas, Cinema, Exposições, Oficinas, Feiras, Dança e Esportes`n• <b>Histórico:</b> Seletor v2.0 / v1.1 / v1.0 no topo da página"
    }
    '^/(resumo|grupos|categorias|contar)' {
      $freeCount = ($allEvents | Where-Object { $_.isFree }).Count
      $sb = New-Object System.Text.StringBuilder
      [void]$sb.AppendLine("📊 <b>Resumo por Grupo — Radar Cultural SP ($VersionTag)</b>")
      [void]$sb.AppendLine("<i>Janela ativa: 06/12 a 20/12 · Toque no comando de cada grupo:</i>`n")
      foreach ($key in $CategoryLabels.Keys) {
        $catEvents = @($allEvents | Where-Object { $_.category -eq $key })
        $catFree   = @($catEvents | Where-Object { $_.isFree }).Count
        $label     = $CategoryLabels[$key]
        [void]$sb.AppendLine("${label}: <b>$($catEvents.Count)</b> <i>($catFree grátis)</i> 👉 /$key")
      }
      [void]$sb.AppendLine("`n📌 <b>Total Geral:</b> $($allEvents.Count) eventos verificados (<b>$freeCount gratuitos</b>)")
      [void]$sb.AppendLine("🌐 <b>Painel Interativo:</b> $SiteUrl")
      return $sb.ToString()
    }
    '^/hoje' {
      $filtered = @($allEvents | Where-Object { $_.dates -contains $todayStr })
      return Format-EventsList $filtered "📅 Eventos de Hoje em SP" "Hoje: $todayBr"
    }
    '^/fds' {
      $daysUntilSat = (6 - [int]$now.DayOfWeek + 7) % 7
      if ($daysUntilSat -eq 0 -and $now.Hour -ge 20) { $daysUntilSat = 7 }
      $sat = $now.Date.AddDays($daysUntilSat)
      $sun = $sat.AddDays(1)
      $targetDates = @($sat.ToString("yyyy-MM-dd"), $sun.ToString("yyyy-MM-dd"))
      if ($now.DayOfWeek -eq [DayOfWeek]::Sunday) {
        $satNext = $now.Date.AddDays(6)
        $sunNext = $now.Date.AddDays(7)
        $targetDates = @($satNext.ToString("yyyy-MM-dd"), $sunNext.ToString("yyyy-MM-dd"))
        $labelRange = "Próximo FDS: $($satNext.ToString('dd/MM')) (Sáb) e $($sunNext.ToString('dd/MM/yyyy')) (Dom)"
      } else {
        $labelRange = "FDS: $($sat.ToString('dd/MM')) (Sáb) e $($sun.ToString('dd/MM/yyyy')) (Dom)"
      }
      $filtered = @($allEvents | Where-Object {
        $hit = $false
        foreach ($d in $_.dates) { if ($targetDates -contains $d) { $hit = $true; break } }
        $hit
      })
      return Format-EventsList $filtered "🎉 Programação do Próximo Fim de Semana" $labelRange
    }
    '^/gratis' {
      $filtered = @($allEvents | Where-Object { $_.isFree })
      return Format-EventsList $filtered "💸 Todos os Eventos 100% Gratuitos no Radar" "Janela 06/12 a 20/12/2026"
    }
    default {
      return "🎭 <b>Bot do Radar Cultural SP (@radar_sp_al_bot)</b>`n`n<b>1️⃣ Consultas Rápidas:</b>`n📅 /hoje — Eventos de hoje ($todayBr)`n🎉 /fds — Eventos do próximo fim de semana`n📊 /resumo — Contagem de eventos por grupo`n💸 /gratis — Todos os eventos gratuitos`n🌐 /site — Link do site do Radar Cultural`n`n<b>2️⃣ Ver tudo de um Grupo Específico:</b>`n🎸 /shows — Shows & Festivais`n🪩 /festas — Festas LGBTQIA+ & Pop`n🎬 /cinema — Cinema (Terror, Nacional & Descontos)`n🖼️ /cultura — Exposições & Museus`n🏺 /cursos — Oficinas & Cursos Manuais`n🌿 /feiras — Feiras de Rua & Parques`n💃 /danca — Dança (Forró & Vogue)`n🏐 /esportes — Esportes & Competições"
    }
  }
}

Register-BotCommands

if ($SendWelcome) {
  $msg = Build-CommandResponse "/ajuda"
  Send-TelegramMessage -ChatId $GroupChatId -Text $msg
  exit 0
}

if ($SendUpdateNotification) {
  $summary = Build-CommandResponse "/resumo"
  $header = "🚀 <b>Radar Cultural SP Atualizado ($VersionTag)!</b>`nNova rodada de curadoria publicada para os próximos 2 finais de semana.`n`n$summary`n`n💡 <i>Toque em /shows, /festas, /cinema, /cultura, /cursos, /feiras, /danca ou /esportes para ver a lista completa de um grupo!</i>"
  Send-TelegramMessage -ChatId $GroupChatId -Text $header
  exit 0
}

$offsetFile = Join-Path $PSScriptRoot ".telegram_offset"
$offset = 0
if (Test-Path $offsetFile) {
  $offset = [int](Get-Content $offsetFile -ErrorAction SilentlyContinue)
}

Write-Output "Bot @radar_sp_al_bot ouvindo comandos por grupo..."
while ($true) {
  try {
    $resp = Invoke-RestMethod -Uri "$ApiBase/getUpdates?offset=$offset&timeout=25" -TimeoutSec 35
    if ($resp.ok -and $resp.result) {
      foreach ($upd in $resp.result) {
        $offset = $upd.update_id + 1
        Set-Content -Path $offsetFile -Value $offset
        $msg = $upd.message
        if ($msg -and $msg.text) {
          $text = $msg.text.Trim()
          if ($text.StartsWith("/")) {
            $parts = $text -split '\s+'
            $cleanCmd = ($parts[0] -split '@')[0].ToLower()
            $argText = if ($parts.Count -gt 1) { $parts[1].ToLower() } else { "" }
            $reply = Build-CommandResponse $cleanCmd $argText
            Send-TelegramMessage -ChatId $msg.chat.id -Text $reply
          }
        }
      }
    }
  } catch {
    Start-Sleep -Seconds 3
  }
}
