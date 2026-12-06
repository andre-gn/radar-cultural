#!/usr/bin/env python3
"""
Automação do Bot do Telegram do Radar Cultural SP (@radar_sp_al_bot) para GitHub Actions.
Lê exclusivamente as variáveis de ambiente TELEGRAM_BOT_TOKEN e TELEGRAM_CHAT_ID (GitHub Secrets).
Nenhum token ou chave fica exposto no código.

Comandos suportados:
  /hoje, /fds, /resumo, /gratis, /site, /ajuda
  E um comando dedicado para cada um dos 8 grupos:
  /shows, /festas, /cinema, /cultura, /cursos, /feiras, /danca, /esportes
"""
import argparse
import html
import json
import os
import re
import sys
import urllib.request
from datetime import datetime, timedelta, timezone

SITE_URL = "https://andre-gn.github.io/radar-cultural/"
BRT = timezone(timedelta(hours=-3))

CATEGORY_LABELS = {
    "shows": "🎸 01 · Shows & Festivais",
    "festas": "🪩 02 · Festas LGBTQIA+",
    "cinema": "🎬 03 · Cinema",
    "cultura": "🖼️ 04 · Exposições",
    "cursos": "🏺 05 · Oficinas & Cursos",
    "feiras": "🌿 06 · Feiras & Parques",
    "danca": "💃 07 · Dança (Forró & Vogue)",
    "esportes": "🏐 08 · Esportes & Competições",
}

COMMAND_TO_CATEGORY = {
    "/shows": "shows",
    "/show": "shows",
    "/festas": "festas",
    "/festa": "festas",
    "/cinema": "cinema",
    "/filmes": "cinema",
    "/cultura": "cultura",
    "/exposicoes": "cultura",
    "/cursos": "cursos",
    "/oficinas": "cursos",
    "/feiras": "feiras",
    "/parques": "feiras",
    "/danca": "danca",
    "/forro": "danca",
    "/vogue": "danca",
    "/esportes": "esportes",
    "/volei": "esportes",
}


def parse_events(index_path="index.html"):
    if not os.path.exists(index_path):
        return []
    with open(index_path, "r", encoding="utf-8") as f:
        content = f.read()

    pattern = re.compile(
        r"\{\s*id:\s*'([^']+)'\s*,\s*category:\s*'([^']+)'\s*,\s*title:\s*'([^']+)'\s*,"
        r"\s*subtitle:\s*'([^']+)'\s*,\s*dateText:\s*'([^']+)'\s*,\s*dates:\s*\[([^\]]*)\]\s*,"
        r"\s*location:\s*'([^']+)'\s*,\s*neighborhood:\s*'([^']+)'\s*,\s*priceText:\s*'([^']+)'\s*,"
        r"\s*isFree:\s*(true|false)",
        re.DOTALL,
    )
    events = []
    for m in pattern.finditer(content):
        raw_dates = m.group(6)
        dates = re.findall(r"'(\d{4}-\d{2}-\d{2})'", raw_dates)
        events.append(
            {
                "id": m.group(1),
                "category": m.group(2),
                "title": m.group(3),
                "subtitle": m.group(4),
                "dateText": m.group(5),
                "dates": dates,
                "location": m.group(7),
                "neighborhood": m.group(8),
                "priceText": m.group(9),
                "isFree": m.group(10) == "true",
            }
        )
    return events


def tg_request(token, method, payload=None):
    url = f"https://api.telegram.org/bot{token}/{method}"
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            url, data=data, headers={"Content-Type": "application/json; charset=utf-8"}
        )
    else:
        req = urllib.request.Request(url)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def send_message(token, chat_id, text):
    # Telegram limit is 4096 chars; split safely into chunks of <= 3700 chars
    max_len = 3700
    chunks = []
    current = []
    current_len = 0
    for line in text.split("\n"):
        if current_len + len(line) + 1 > max_len and current:
            chunks.append("\n".join(current))
            current = []
            current_len = 0
        current.append(line)
        current_len += len(line) + 1
    if current:
        chunks.append("\n".join(current))

    for chunk in chunks:
        tg_request(
            token,
            "sendMessage",
            {
                "chat_id": chat_id,
                "text": chunk,
                "parse_mode": "HTML",
                "disable_web_page_preview": True,
            },
        )


def parse_meta(index_path="index.html"):
    version, date_range = "v2.0", "06/12 a 20/12"
    if not os.path.exists(index_path):
        return version, date_range
    with open(index_path, "r", encoding="utf-8") as f:
        content = f.read()
    vm = re.search(r'<option value="index\.html" selected>(v\d+\.\d+)', content)
    if vm:
        version = vm.group(1)
    dm = re.search(r'(\d{2}/\d{2} a \d{2}/\d{2})', content)
    if dm:
        date_range = dm.group(1)
    return version, date_range


def format_single_category(cat_key, events, date_range="06/12 a 20/12"):
    cat_label = CATEGORY_LABELS[cat_key]
    items = [e for e in events if e["category"] == cat_key]
    free_count = sum(1 for e in items if e["isFree"])
    lines = [
        f"<b>{cat_label}</b>",
        f"<i>{len(items)} eventos na programação ({free_count} gratuitos) · {date_range}</i>\n",
    ]
    for idx, ev in enumerate(items, 1):
        free_tag = " 🟢 <b>[GRÁTIS]</b>" if ev["isFree"] else ""
        t = html.escape(ev["title"])
        dt = html.escape(ev["dateText"])
        loc = html.escape(ev["location"])
        nb = html.escape(ev["neighborhood"])
        pr = html.escape(ev["priceText"])
        lines.append(f"{idx}. <b>{t}</b>{free_tag}")
        lines.append(f"   📅 {dt}")
        lines.append(f"   📍 {loc} ({nb})")
        lines.append(f"   🎟️ {pr}")
        lines.append("")
    lines.append(f"🌐 <b>Ver detalhes e links no site:</b> {SITE_URL}")
    return "\n".join(lines)


def format_events_list(events, title, subtitle):
    if not events:
        return (
            f"<b>{title}</b>\n<i>{subtitle}</i>\n\n"
            f"Nenhum evento cadastrado para este recorte exato.\n"
            f"🌐 Veja a programação completa: {SITE_URL}"
        )
    lines = [f"<b>{title}</b>", f"<i>{subtitle} — Total: {len(events)} opções</i>\n"]
    for cat_key, cat_label in CATEGORY_LABELS.items():
        cat_evs = [e for e in events if e["category"] == cat_key]
        if not cat_evs:
            continue
        lines.append(f"<b>{cat_label} ({len(cat_evs)})</b>")
        for ev in cat_evs:
            free_tag = " [GRÁTIS]" if ev["isFree"] else ""
            t = html.escape(ev["title"])
            dt = html.escape(ev["dateText"])
            loc = html.escape(ev["location"])
            lines.append(f"• <b>{t}</b>{free_tag}")
            lines.append(f"  📅 {dt} | 📍 {loc}")
        lines.append("")
    lines.append(f"🌐 <b>Abrir Painel Interativo:</b> {SITE_URL}")
    return "\n".join(lines)


def build_response(cmd, events):
    now = datetime.now(BRT)
    today_str = now.strftime("%Y-%m-%d")
    today_br = now.strftime("%d/%m/%Y")
    version, date_range = parse_meta("index.html")

    if cmd in COMMAND_TO_CATEGORY:
        return format_single_category(COMMAND_TO_CATEGORY[cmd], events, date_range)

    if cmd in ("/site", "/link"):
        return (
            f"🌐 <b>Radar Cultural SP — Painel Interativo ({version})</b>\n\n"
            f"👉 <a href=\"{SITE_URL}\">{SITE_URL}</a>\n\n"
            f"• <b>Janela ativa:</b> {date_range}\n"
            f"• <b>Roda de 8 Agentes:</b> Shows, Festas, Cinema, Exposições, Oficinas, Feiras, Dança e Esportes\n"
            f"• <b>Histórico:</b> Seletor de versões no topo da página"
        )

    if cmd in ("/resumo", "/grupos", "/categorias", "/contar"):
        free_total = sum(1 for e in events if e["isFree"])
        lines = [
            f"📊 <b>Resumo por Grupo — Radar Cultural SP ({version})</b>",
            f"<i>Janela ativa: {date_range} · Toque no comando de cada grupo:</i>\n",
        ]
        for cat_key, cat_label in CATEGORY_LABELS.items():
            cat_evs = [e for e in events if e["category"] == cat_key]
            cat_free = sum(1 for e in cat_evs if e["isFree"])
            lines.append(f"{cat_label}: <b>{len(cat_evs)}</b> <i>({cat_free} grátis)</i> 👉 /{cat_key}")
        lines.append(
            f"\n📌 <b>Total Geral:</b> {len(events)} eventos verificados (<b>{free_total} gratuitos</b>)"
        )
        lines.append(f"🌐 <b>Painel Interativo:</b> {SITE_URL}")
        return "\n".join(lines)

    if cmd == "/hoje":
        filtered = [e for e in events if today_str in e["dates"]]
        return format_events_list(filtered, "📅 Eventos de Hoje em SP", f"Hoje: {today_br}")

    if cmd == "/fds":
        wd = now.weekday()
        if wd == 6:
            sat = (now + timedelta(days=6)).date()
            sun = (now + timedelta(days=7)).date()
        else:
            days_to_sat = (5 - wd) % 7
            sat = (now + timedelta(days=days_to_sat)).date()
            sun = sat + timedelta(days=1)
        targets = {sat.strftime("%Y-%m-%d"), sun.strftime("%Y-%m-%d")}
        label = f"FDS: {sat.strftime('%d/%m')} (Sáb) e {sun.strftime('%d/%m/%Y')} (Dom)"
        filtered = [e for e in events if any(d in targets for d in e["dates"])]
        return format_events_list(filtered, "🎉 Programação do Próximo Fim de Semana", label)

    if cmd == "/gratis":
        filtered = [e for e in events if e["isFree"]]
        return format_events_list(filtered, "💸 Todos os Eventos 100% Gratuitos no Radar", f"Janela {date_range}")

    return (
        f"🎭 <b>Bot do Radar Cultural SP (@radar_sp_al_bot)</b>\n\n"
        f"<b>1️⃣ Consultas Rápidas:</b>\n"
        f"📅 /hoje — Eventos de hoje ({today_br})\n"
        f"🎉 /fds — Eventos do próximo fim de semana\n"
        f"📊 /resumo — Contagem de eventos por grupo\n"
        f"💸 /gratis — Todos os eventos gratuitos\n"
        f"🌐 /site — Link do site do Radar Cultural\n\n"
        f"<b>2️⃣ Ver tudo de um Grupo Específico:</b>\n"
        f"🎸 /shows — Shows & Festivais\n"
        f"🪩 /festas — Festas LGBTQIA+ & Pop\n"
        f"🎬 /cinema — Cinema (Terror, Nacional & Descontos)\n"
        f"🖼️ /cultura — Exposições & Museus\n"
        f"🏺 /cursos — Oficinas & Cursos Manuais\n"
        f"🌿 /feiras — Feiras de Rua & Parques\n"
        f"💃 /danca — Dança (Forró & Vogue)\n"
        f"🏐 /esportes — Esportes & Competições"
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--notify-update", action="store_true")
    parser.add_argument("--process-commands", action="store_true")
    args = parser.parse_args()

    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token:
        print("Erro: TELEGRAM_BOT_TOKEN não definido nas variáveis de ambiente.", file=sys.stderr)
        sys.exit(1)

    events = parse_events("index.html")

    if args.notify_update:
        if not chat_id:
            print("Erro: TELEGRAM_CHAT_ID não definido nas variáveis de ambiente.", file=sys.stderr)
            sys.exit(1)
        summary = build_response("/resumo", events)
        msg = (
            "🚀 <b>Radar Cultural SP Atualizado!</b>\n"
            "Nova atualização publicada automaticamente pelo GitHub.\n\n"
            f"{summary}\n\n"
            "💡 <i>Toque em /shows, /festas, /cinema, /cultura, /cursos, /feiras, /danca ou /esportes para ver tudo de um grupo!</i>"
        )
        send_message(token, chat_id, msg)
        print("Notificação de atualização enviada com sucesso ao Telegram.")

    if args.process_commands:
        resp = tg_request(token, "getUpdates", {"timeout": 5})
        updates = resp.get("result", [])
        max_update_id = None
        for upd in updates:
            max_update_id = upd["update_id"]
            message = upd.get("message") or {}
            text = (message.get("text") or "").strip()
            target_chat = (message.get("chat") or {}).get("id")
            if text.startswith("/") and target_chat:
                clean_cmd = text.split("@")[0].split()[0].lower()
                reply = build_response(clean_cmd, events)
                send_message(token, target_chat, reply)
        if max_update_id is not None:
            tg_request(token, "getUpdates", {"offset": max_update_id + 1, "timeout": 1})
            print(f"Processados {len(updates)} updates até offset {max_update_id + 1}.")


if __name__ == "__main__":
    main()
