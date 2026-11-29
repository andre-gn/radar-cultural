#!/usr/bin/env python3
"""
Automação do Bot do Telegram do Radar Cultural SP (@radar_sp_al_bot) para GitHub Actions.
Lê exclusivamente as variáveis de ambiente TELEGRAM_BOT_TOKEN e TELEGRAM_CHAT_ID (GitHub Secrets).
Nenhum token ou chave fica exposto no código.

Modos de execução:
  python scripts/telegram_github_bot.py --notify-update
  python scripts/telegram_github_bot.py --process-commands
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
    return tg_request(
        token,
        "sendMessage",
        {
            "chat_id": chat_id,
            "text": text,
            "parse_mode": "HTML",
            "disable_web_page_preview": False,
        },
    )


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
        for ev in cat_evs[:4]:
            free_tag = " [GRÁTIS]" if ev["isFree"] else ""
            t = html.escape(ev["title"])
            loc = html.escape(ev["location"])
            pr = html.escape(ev["priceText"])
            lines.append(f"• <b>{t}</b>{free_tag}")
            lines.append(f"  📍 {loc} | 🎟️ {pr}")
        if len(cat_evs) > 4:
            lines.append(f"  <i>...e mais {len(cat_evs) - 4} nesta categoria no site!</i>")
        lines.append("")
    lines.append(f"🌐 <b>Abrir Painel Interativo:</b> {SITE_URL}")
    return "\n".join(lines)


def build_response(cmd, events):
    now = datetime.now(BRT)
    today_str = now.strftime("%Y-%m-%d")
    today_br = now.strftime("%d/%m/%Y")

    if cmd in ("/site", "/link"):
        return (
            f"🌐 <b>Radar Cultural SP — Painel Interativo</b>\n\n"
            f"👉 <a href=\"{SITE_URL}\">{SITE_URL}</a>\n\n"
            f"• <b>Roda de 8 Agentes:</b> Shows, Festas, Cinema, Exposições, Oficinas, Feiras, Dança e Esportes\n"
            f"• <b>Histórico:</b> Seletor de versões no topo da página"
        )

    if cmd in ("/resumo", "/grupos", "/categorias", "/contar"):
        free_total = sum(1 for e in events if e["isFree"])
        lines = [
            "📊 <b>Resumo por Grupo — Radar Cultural SP</b>",
            "<i>Contagem de eventos na edição ativa:</i>\n",
        ]
        for cat_key, cat_label in CATEGORY_LABELS.items():
            cat_evs = [e for e in events if e["category"] == cat_key]
            cat_free = sum(1 for e in cat_evs if e["isFree"])
            lines.append(f"{cat_label}: <b>{len(cat_evs)}</b> <i>({cat_free} grátis)</i>")
        lines.append(
            f"\n📌 <b>Total Geral:</b> {len(events)} eventos verificados (<b>{free_total} gratuitos</b>)"
        )
        lines.append(f"🌐 <b>Navegar na roda circular:</b> {SITE_URL}")
        return "\n".join(lines)

    if cmd == "/hoje":
        filtered = [e for e in events if today_str in e["dates"]]
        return format_events_list(filtered, "📅 Eventos de Hoje em SP", f"Hoje: {today_br}")

    if cmd == "/fds":
        # Python weekday: Mon=0..Sat=5, Sun=6
        wd = now.weekday()
        if wd == 6:  # Sunday -> next weekend Sat/Sun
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

    if cmd == "/7dias":
        targets = {(now + timedelta(days=i)).strftime("%Y-%m-%d") for i in range(7)}
        end_br = (now + timedelta(days=6)).strftime("%d/%m/%Y")
        filtered = [e for e in events if any(d in targets for d in e["dates"])]
        return format_events_list(filtered, "🗓️ Eventos nos Próximos 7 Dias", f"De {today_br} a {end_br}")

    if cmd == "/10dias":
        targets = {(now + timedelta(days=i)).strftime("%Y-%m-%d") for i in range(10)}
        end_br = (now + timedelta(days=9)).strftime("%d/%m/%Y")
        filtered = [e for e in events if any(d in targets for d in e["dates"])]
        return format_events_list(filtered, "🗓️ Eventos nos Próximos 10 Dias", f"De {today_br} a {end_br}")

    if cmd == "/gratis":
        filtered = [e for e in events if e["isFree"]]
        return format_events_list(filtered, "💸 Eventos 100% Gratuitos no Radar", "Edição ativa")

    return (
        f"🎭 <b>Bot do Radar Cultural SP (@radar_sp_al_bot)</b>\n\n"
        f"Escolha um comando abaixo para consultar a curadoria:\n\n"
        f"📅 /hoje — Eventos acontecendo hoje ({today_br})\n"
        f"🎉 /fds — Programação do próximo fim de semana\n"
        f"🗓️ /7dias — Eventos nos próximos 7 dias\n"
        f"🔟 /10dias — Eventos nos próximos 10 dias\n"
        f"📊 /resumo — Contagem de eventos por grupo (8 agentes)\n"
        f"💸 /gratis — Lista de eventos gratuitos\n"
        f"🌐 /site — Link direto do site do Radar Cultural\n\n"
        f"🔗 <b>Painel Web:</b> {SITE_URL}"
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
            "💡 <i>Comandos no grupo: /hoje, /fds, /7dias, /10dias, /resumo, /gratis ou /site</i>"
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
            # Confirm offset to Telegram so processed updates are cleared from queue
            tg_request(token, "getUpdates", {"offset": max_update_id + 1, "timeout": 1})
            print(f"Processados {len(updates)} updates até offset {max_update_id + 1}.")


if __name__ == "__main__":
    main()
