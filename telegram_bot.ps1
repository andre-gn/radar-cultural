# Bot Interativo do Radar Cultural SP (@radar_sp_al_bot)
# Lê os eventos diretamente do index.html e responde aos comandos no Telegram:
# /hoje, /fds, /7dias, /10dias, /resumo, /site, /ajuda

param(
  [switch]$SendWelcome,
  [switch]$SendUpdateNotification,
  [string]$VersionTag = "v1.1"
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
if (-not $Token) { throw "TELEGRAM_BOT_TOKEN não configurado nas variáveis de ambiente." }
$SiteUrl = "https://andre-gn.github.io/radar-cultural/"
$IndexHtmlPath = Join-Path $PSScriptRoot "index.html"
$ApiBase = "https://api.telegram.org/bot$Token"

$CategoryLabels = @{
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

  # Extract each event object from EVENTS array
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
  $payload = @{
    chat_id                  = $ChatId
    text                     = $Text
    parse_mode               = "HTML"
    disable_web_page_preview = $false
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
    @{ command = "hoje";   description = "Eventos de hoje em SP" }
    @{ command = "fds";    description = "Eventos do próximo fim de semana (Sáb e Dom)" }
    @{ command = "7dias";  description = "Eventos nos próximos 7 dias" }
    @{ command = "10dias"; description = "Eventos nos próximos 10 dias" }
    @{ command = "resumo"; description = "Contagem de eventos por grupo/agente" }
    @{ command = "gratis"; description = "Eventos com entrada 100% gratuita" }
    @{ command = "site";   description = "Link do site interativo do Radar Cultural" }
    @{ command = "ajuda";  description = "Ver todos os comandos disponíveis" }
  )
  $body = @{ commands = $commands } | ConvertTo-Json -Depth 4 -Compress
  $bytes = [Text.Encoding]::UTF8.GetBytes($body)
  Invoke-RestMethod -Uri "$ApiBase/setMyCommands" -Method Post -ContentType "application/json; charset=utf-8" -Body $bytes | Out-Null
}

function Format-EventsList($EventsList, $HeaderTitle, $SubtitleRange) {
  if (-not $EventsList -or $EventsList.Count -eq 0) {
    return "<b>$HeaderTitle</b>`n<i>$SubtitleRange</i>`n`nNenhum evento cadastrado para este recorte exato.`n🌐 Veja a programação completa: $SiteUrl"
  }

  $sb = New-Object System.Text.StringBuilder
  [void]$sb.AppendLine("<b>$HeaderTitle</b>")
  [void]$sb.AppendLine("<i>$SubtitleRange — Total: $($EventsList.Count) opções</i>`n")

  $grouped = $EventsList | Group-Object category
  foreach ($g in $grouped) {
    $catName = if ($CategoryLabels.ContainsKey($g.Name)) { $CategoryLabels[$g.Name] } else { $g.Name }
    [void]$sb.AppendLine("<b>$catName ($($g.Count))</b>")
    $itemsToShow = $g.Group | Select-Object -First 4
    foreach ($ev in $itemsToShow) {
      $freeBadge = if ($ev.isFree) { " [GRÁTIS]" } else { "" }
      $safeTitle = $ev.title.Replace('&','&amp;').Replace('<','&lt;').Replace('>','&gt;')
      $safeLoc   = $ev.location.Replace('&','&amp;').Replace('<','&lt;').Replace('>','&gt;')
      $safePrice = $ev.priceText.Replace('&','&amp;').Replace('<','&lt;').Replace('>','&gt;')
      [void]$sb.AppendLine("• <b>$safeTitle</b>$freeBadge")
      [void]$sb.AppendLine("  📍 $safeLoc | 🎟️ $safePrice")
    }
    if ($g.Count -gt 4) {
      [void]$sb.AppendLine("  <i>...e mais $($g.Count - 4) nesta categoria no site!</i>")
    }
    [void]$sb.AppendLine("")
  }
  [void]$sb.AppendLine("🌐 <b>Abrir Painel Interativo:</b> $SiteUrl")
  return $sb.ToString()
}

function Build-CommandResponse($Cmd) {
  $allEvents = Parse-EventsFromHtml
  $now = Get-Date
  $todayStr = $now.ToString("yyyy-MM-dd")
  $todayBr  = $now.ToString("dd/MM/yyyy")

  switch -Regex ($Cmd) {
    '^/(site|link)' {
      return "🌐 <b>Radar Cultural SP — Painel Interativo (v1.1)</b>`n`n👉 <a href=""$SiteUrl"">$SiteUrl</a>`n`n• <b>Roda de 8 Agentes:</b> Shows, Festas, Cinema, Exposições, Oficinas, Feiras, Dança e Esportes`n• <b>Histórico:</b> Seletor v1.1 / v1.0 no topo da página"
    }
    '^/(resumo|grupos|categorias|contar)' {
      $freeCount = ($allEvents | Where-Object { $_.isFree }).Count
      $sb = New-Object System.Text.StringBuilder
      [void]$sb.AppendLine("📊 <b>Resumo por Grupo — Radar Cultural SP (v1.1)</b>")
      [void]$sb.AppendLine("<i>Janela ativa: 28/11 a 13/12/2026</i>`n")
      foreach ($key in @("shows","festas","cinema","cultura","cursos","feiras","danca","esportes")) {
        $catEvents = @($allEvents | Where-Object { $_.category -eq $key })
        $catFree   = @($catEvents | Where-Object { $_.isFree }).Count
        $label     = $CategoryLabels[$key]
        [void]$sb.AppendLine("${label}: <b>$($catEvents.Count)</b> <i>($catFree grátis)</i>")
      }
      [void]$sb.AppendLine("`n📌 <b>Total Geral:</b> $($allEvents.Count) eventos verificados (<b>$freeCount gratuitos</b>)")
      [void]$sb.AppendLine("🌐 <b>Navegar na roda circular:</b> $SiteUrl")
      return $sb.ToString()
    }
    '^/hoje' {
      $filtered = @($allEvents | Where-Object { $_.dates -contains $todayStr })
      return Format-EventsList $filtered "📅 Eventos de Hoje em SP" "Hoje: $todayBr"
    }
    '^/fds' {
      # Next Saturday and Sunday (if today is Sunday, show today + next Sat/Sun or upcoming weekend)
      $daysUntilSat = (6 - [int]$now.DayOfWeek + 7) % 7
      if ($daysUntilSat -eq 0 -and $now.Hour -ge 20) { $daysUntilSat = 7 }
      $sat = $now.Date.AddDays($daysUntilSat)
      $sun = $sat.AddDays(1)
      $targetDates = @($sat.ToString("yyyy-MM-dd"), $sun.ToString("yyyy-MM-dd"))
      # If today is Sunday, also include today if user asks on Sunday morning/afternoon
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
    '^/7dias' {
      $targetDates = @()
      for ($i = 0; $i -lt 7; $i++) { $targetDates += $now.Date.AddDays($i).ToString("yyyy-MM-dd") }
      $endBr = $now.Date.AddDays(6).ToString("dd/MM/yyyy")
      $filtered = @($allEvents | Where-Object {
        $hit = $false
        foreach ($d in $_.dates) { if ($targetDates -contains $d) { $hit = $true; break } }
        $hit
      })
      return Format-EventsList $filtered "🗓️ Eventos nos Próximos 7 Dias" "De $todayBr a $endBr"
    }
    '^/10dias' {
      $targetDates = @()
      for ($i = 0; $i -lt 10; $i++) { $targetDates += $now.Date.AddDays($i).ToString("yyyy-MM-dd") }
      $endBr = $now.Date.AddDays(9).ToString("dd/MM/yyyy")
      $filtered = @($allEvents | Where-Object {
        $hit = $false
        foreach ($d in $_.dates) { if ($targetDates -contains $d) { $hit = $true; break } }
        $hit
      })
      return Format-EventsList $filtered "🗓️ Eventos nos Próximos 10 Dias" "De $todayBr a $endBr"
    }
    '^/gratis' {
      $filtered = @($allEvents | Where-Object { $_.isFree })
      return Format-EventsList $filtered "💸 Eventos 100% Gratuitos no Radar" "Janela até 13/12/2026"
    }
    default {
      return "🎭 <b>Bot do Radar Cultural SP (@radar_sp_al_bot)</b>`n`nEscolha um comando abaixo para consultar a curadoria:`n`n📅 /hoje — Eventos acontecendo hoje ($todayBr)`n🎉 /fds — Programação do próximo fim de semana`n🗓️ /7dias — Eventos nos próximos 7 dias`n🔟 /10dias — Eventos nos próximos 10 dias`n📊 /resumo — Contagem de eventos por grupo (8 agentes)`n💸 /gratis — Lista de eventos gratuitos`n🌐 /site — Link direto do site do Radar Cultural`n`n🔗 <b>Painel Web:</b> $SiteUrl"
    }
  }
}

Register-BotCommands

if ($SendWelcome) {
  $msg = Build-CommandResponse "/ajuda"
  $summary = Build-CommandResponse "/resumo"
  Send-TelegramMessage -ChatId $GroupChatId -Text "$msg`n`n-------------------`n`n$summary"
  exit 0
}

if ($SendUpdateNotification) {
  $summary = Build-CommandResponse "/resumo"
  $header = "🚀 <b>Radar Cultural SP Atualizado ($VersionTag)!</b>`nNova rodada de curadoria publicada para os próximos 2 finais de semana.`n`n$summary`n`n💡 <i>Use /hoje, /fds, /7dias, /10dias ou /site aqui no grupo a qualquer momento!</i>"
  Send-TelegramMessage -ChatId $GroupChatId -Text $header
  exit 0
}

# Continuous Polling Loop for Commands
$offsetFile = Join-Path $PSScriptRoot ".telegram_offset"
$offset = 0
if (Test-Path $offsetFile) {
  $offset = [int](Get-Content $offsetFile -ErrorAction SilentlyContinue)
}

Write-Output "Bot @radar_sp_al_bot ouvindo comandos no grupo 'Próximas saídas de casal' ($GroupChatId)..."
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
            $cleanCmd = ($text -split '@')[0].Split(' ')[0].ToLower()
            $reply = Build-CommandResponse $cleanCmd
            Send-TelegramMessage -ChatId $msg.chat.id -Text $reply
          }
        }
      }
    }
  } catch {
    Start-Sleep -Seconds 3
  }
}
