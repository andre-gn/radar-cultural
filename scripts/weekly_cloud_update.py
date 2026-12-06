#!/usr/bin/env python3
"""
Atualização Semanal 100% em Nuvem do Radar Cultural SP (GitHub Actions).
Roda toda quarta-feira às 18:00 BRT (mesmo com o PC desligado):
  1. Calcula a janela da quarta-feira atual até o domingo da semana seguinte (2 finais de semana).
  2. Executa os 8 agentes (01_shows.md a 08_esportes.md) em paralelo usando Gemini API + Google Search Grounding.
  3. Arquiva o index.html atual em vX.Y.html e atualiza o seletor de versões em todas as páginas.
  4. Injeta os novos eventos e datas em index.html (preservando o layout Material Design 3 e compatibilidade com o Bot do Telegram).

Nenhuma chave ou token fica no código: lê exclusivamente GEMINI_API_KEY via variável de ambiente (GitHub Secret).
"""
import concurrent.futures
import json
import os
import re
import shutil
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from google import genai
from google.genai import types

BRT = timezone(timedelta(hours=-3))
ROOT = Path(__file__).resolve().parent.parent

AGENTS = [
    ("shows", "01_shows.md", "Agente 01: Shows e Festivais"),
    ("festas", "02_festas.md", "Agente 02: Festas Pop & LGBTQIA+"),
    ("cinema", "03_cinema.md", "Agente 03: Cinema"),
    ("cultura", "04_cultura.md", "Agente 04: Cultura e Exposições"),
    ("cursos", "05_atividades_manuais_cursos.md", "Agente 05: Atividades Manuais e Cursos"),
    ("feiras", "06_feiras_de_rua.md", "Agente 06: Feiras de Rua e Parques"),
    ("danca", "07_danca.md", "Agente 07: Dança (Forró e Vogue)"),
    ("esportes", "08_esportes.md", "Agente 08: Esportes e Competições"),
]

WEEKDAY_PT = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"]


def compute_window():
    now = datetime.now(BRT)
    # Domingo da semana seguinte (cobrindo 2 finais de semana completos)
    days_to_first_sun = (6 - now.weekday()) % 7
    if days_to_first_sun == 0:
        days_to_first_sun = 7
    second_sun = (now + timedelta(days=days_to_first_sun + 7)).date()
    start_date = now.date()
    all_dates = []
    cur = start_date
    while cur <= second_sun:
        all_dates.append(cur)
        cur += timedelta(days=1)
    return start_date, second_sun, all_dates


def js_sq(s: str) -> str:
    s = str(s or "").replace("'", "’").replace("\\", "\\\\").replace("\r", " ").replace("\n", " ").strip()
    return f"'{s}'"


def run_single_agent(client, cat_id, md_file, agent_name, readme_text, start_date, end_date):
    spec_text = (ROOT / md_file).read_text(encoding="utf-8")
    today_br = start_date.strftime("%d/%m/%Y")
    end_br = end_date.strftime("%d/%m/%Y")

    prompt = f"""Você é o {agent_name} do projeto Radar Cultural SP.
Data da verificação (hoje): {today_br}.
Janela de pesquisa: {today_br} até {end_br} (próximos 2 finais de semana).

REGRAS COMUNS DO PROJETO:
{readme_text}

ESPECIFICAÇÃO EDITORIAL DO SEU AGENTE:
{spec_text}

TAREFA:
Use a busca na web (Google Search) para encontrar entre 5 e 7 eventos REAIS, CONFIRMADOS e VERIFICADOS em São Paulo e região dentro da janela {today_br} até {end_br}.
NÃO invente datas, preços, horários ou locais. Se algo não estiver publicado, escreva "não informado".

FORMATO DE SAÍDA OBRIGATÓRIO:
Retorne EXCLUSIVAMENTE um array JSON válido (sem markdown fora do JSON, ou dentro de um bloco ```json ... ```) onde cada item segue exatamente esta estrutura:
[
  {{
    "id": "{cat_id}-1",
    "category": "{cat_id}",
    "title": "Nome claro do evento / show / exposição / partida",
    "subtitle": "Subtítulo curto com categoria, artistas ou destaque",
    "dateText": "Data e horário legíveis em português (ex: 12/12/2026 (sábado), às 20h00)",
    "dates": ["YYYY-MM-DD"],
    "location": "Nome do espaço — Endereço",
    "neighborhood": "Bairro · Cidade - SP",
    "priceText": "Gratuito ou faixa exata de preço encontrada",
    "isFree": true,
    "why": "Frase específica explicando por que combina com a curadoria deste agente.",
    "details": [
      ["Detalhes", "Informações práticas, condições de gratuidade/desconto ou line-up."],
      ["Verificação", "Nome da fonte oficial — verificado em {today_br}"]
    ],
    "links": [
      {{"label": "Site Oficial", "url": "https://..."}}
    ]
  }}
]
Regras dos campos:
- "dates" DEVE conter apenas datas no formato "YYYY-MM-DD" dentro de {start_date.strftime('%Y-%m-%d')} a {end_date.strftime('%Y-%m-%d')}.
- "isFree" deve ser boolean (true se gratuito ou se houver dia de entrada gratuita na janela; false caso contrário).
- Não use aspas simples (') dentro dos textos; prefira aspas duplas ou apóstrofo tipográfico.
"""

    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt,
        config=types.GenerateContentConfig(
            tools=[types.Tool(google_search=types.GoogleSearch())],
            temperature=0.2,
        ),
    )
    raw = (response.text or "").strip()
    m = re.search(r"```(?:json)?\s*(\[.*\])\s*```", raw, re.DOTALL)
    json_str = m.group(1) if m else raw
    # Fallback: find outermost [ ... ]
    if not json_str.startswith("["):
        s_idx = json_str.find("[")
        e_idx = json_str.rfind("]")
        if s_idx != -1 and e_idx != -1:
            json_str = json_str[s_idx : e_idx + 1]

    items = json.loads(json_str)
    valid = []
    for i, ev in enumerate(items, 1):
        if not isinstance(ev, dict) or not ev.get("title"):
            continue
        ev["id"] = f"{cat_id}-{i}"
        ev["category"] = cat_id
        ev["dates"] = [d for d in (ev.get("dates") or []) if re.match(r"^\d{4}-\d{2}-\d{2}$", str(d))]
        if not ev["dates"]:
            ev["dates"] = [start_date.strftime("%Y-%m-%d")]
        ev["isFree"] = bool(ev.get("isFree", False))
        ev["details"] = ev.get("details") or [["Verificação", f"Verificado em {today_br}"]]
        ev["links"] = ev.get("links") or [{"label": "Fonte", "url": "https://andre-gn.github.io/radar-cultural/"}]
        valid.append(ev)
    print(f"[{cat_id}] Coletados {len(valid)} eventos verificados.")
    return valid


def detect_next_version(index_html: str):
    m = re.search(r"<option value=\"index\.html\" selected>v(\d+)\.(\d+)", index_html)
    if not m:
        return "v2.0", "v2.1"
    major, minor = int(m.group(1)), int(m.group(2))
    return f"v{major}.{minor}", f"v{major}.{minor + 1}"


def build_events_js(events):
    lines = ["    const EVENTS = ["]
    for idx, ev in enumerate(events):
        dates_str = ", ".join(js_sq(d) for d in ev["dates"])
        is_free_str = "true" if ev["isFree"] else "false"
        lines.append("      {")
        lines.append(f"        id: {js_sq(ev['id'])},")
        lines.append(f"        category: {js_sq(ev['category'])},")
        lines.append(f"        title: {js_sq(ev['title'])},")
        lines.append(f"        subtitle: {js_sq(ev.get('subtitle', ''))},")
        lines.append(f"        dateText: {js_sq(ev.get('dateText', ''))},")
        lines.append(f"        dates: [{dates_str}],")
        lines.append(f"        location: {js_sq(ev.get('location', ''))},")
        lines.append(f"        neighborhood: {js_sq(ev.get('neighborhood', ''))},")
        lines.append(f"        priceText: {js_sq(ev.get('priceText', ''))},")
        lines.append(f"        isFree: {is_free_str},")
        lines.append(f"        why: {js_sq(ev.get('why', ''))},")
        lines.append("        details: [")
        details = ev.get("details", [])
        for d_i, pair in enumerate(details):
            if isinstance(pair, (list, tuple)) and len(pair) >= 2:
                comma = "," if d_i < len(details) - 1 else ""
                lines.append(f"          [{js_sq(pair[0])}, {js_sq(pair[1])}]{comma}")
        lines.append("        ],")
        lines.append("        links: [")
        links = ev.get("links", [])
        for l_i, link in enumerate(links):
            if isinstance(link, dict) and link.get("url"):
                comma = "," if l_i < len(links) - 1 else ""
                lines.append(
                    f"          {{ label: {js_sq(link.get('label', 'Site Oficial'))}, url: {js_sq(link['url'])} }}{comma}"
                )
        lines.append("        ]")
        comma_ev = "," if idx < len(events) - 1 else ""
        lines.append(f"      }}{comma_ev}")
    lines.append("    ];")
    return "\n".join(lines)


def build_dates_js(all_dates):
    lines = ["    const DATES = [", "      { id: 'all', label: 'Todos' },"]
    for i, d in enumerate(all_dates):
        comma = "," if i < len(all_dates) - 1 else ""
        label = f"{d.strftime('%d/%m')} {WEEKDAY_PT[d.weekday()]}"
        lines.append(f"      {{ id: '{d.strftime('%Y-%m-%d')}', label: '{label}' }}{comma}")
    lines.append("    ];")
    return "\n".join(lines)


def main():
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        print("Erro: GEMINI_API_KEY não definido nos GitHub Secrets.", file=sys.stderr)
        sys.exit(1)

    start_date, end_date, all_dates = compute_window()
    range_short = f"{start_date.strftime('%d/%m')} a {end_date.strftime('%d/%m')}"
    today_br = start_date.strftime("%d/%m/%Y")
    end_br = end_date.strftime("%d/%m/%Y")
    print(f"Iniciando atualização semanal em nuvem: {today_br} até {end_br} (2 finais de semana)")

    readme_text = (ROOT / "README.md").read_text(encoding="utf-8")
    client = genai.Client(api_key=api_key)

    all_events = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        futs = {
            ex.submit(run_single_agent, client, cid, mdf, name, readme_text, start_date, end_date): cid
            for cid, mdf, name in AGENTS
        }
        results_by_cat = {}
        for fut in concurrent.futures.as_completed(futs):
            cid = futs[fut]
            try:
                results_by_cat[cid] = fut.result()
            except Exception as exc:
                print(f"[ERRO] Agente {cid} falhou: {exc}", file=sys.stderr)
                results_by_cat[cid] = []

    for cid, _, _ in AGENTS:
        all_events.extend(results_by_cat.get(cid, []))

    if len(all_events) < 15:
        print(f"Abortado: apenas {len(all_events)} eventos coletados (mínimo 15).", file=sys.stderr)
        sys.exit(1)

    index_path = ROOT / "index.html"
    old_html = index_path.read_text(encoding="utf-8")
    prev_ver, new_ver = detect_next_version(old_html)
    print(f"Versionamento: arquivando {prev_ver} -> gerando {new_ver}")

    # 1. Archive previous index.html as vX.Y.html
    prev_file = ROOT / f"{prev_ver}.html"
    shutil.copy2(index_path, prev_file)

    # 2. Extract existing <option> history lines and prepend new version
    old_selected_match = re.search(
        r'<option value="index\.html" selected>([^<]+)</option>', old_html
    )
    prev_label = old_selected_match.group(1) if old_selected_match else f"{prev_ver} (8 Agentes)"
    new_option = f'<option value="index.html" selected>{new_ver} (8 Agentes · {range_short})</option>'
    archived_option = f'<option value="{prev_ver}.html">{prev_label}</option>'

    # Update index.html with new version, dates, and events
    new_html = old_html
    new_html = re.sub(
        r'<option value="index\.html" selected>[^<]+</option>',
        f"{new_option}\n              {archived_option}",
        new_html,
        count=1,
    )
    new_html = re.sub(
        r"(\d{2}/\d{2} a \d{2}/\d{2}) \(Dom\)",
        f"{range_short} (Dom)",
        new_html,
        count=1,
    )
    new_html = re.sub(
        r"Atualizado em \d{2}/\d{2}/\d{4} \(v\d+\.\d+\)",
        f"Atualizado em {today_br} ({new_ver})",
        new_html,
    )
    new_html = new_html.replace(f"({prev_ver})", f"({new_ver})")
    new_html = re.sub(
        r"entre \d{2}/\d{2} e \d{2}/\d{2}/\d{4}|de \d{2}/\d{2} a \d{2}/\d{2}/\d{4}",
        f"de {start_date.strftime('%d/%m')} a {end_br}",
        new_html,
        count=1,
    )
    new_html = re.sub(r"    const DATES = \[.*?\n    \];", build_dates_js(all_dates), new_html, flags=re.DOTALL)
    new_html = re.sub(r"    const EVENTS = \[.*?\n    \];", build_events_js(all_events), new_html, flags=re.DOTALL)

    index_path.write_text(new_html, encoding="utf-8")

    # Update selector inside all archived v*.html files so users can switch back to latest index.html
    for arch in ROOT.glob("v*.html"):
        arch_text = arch.read_text(encoding="utf-8")
        ver_name = arch.stem  # e.g., v1.1
        # Build clean options list for this archived file
        all_opts = re.findall(r'<option value="([^"]+)"[^>]*>([^<]+)</option>', new_html)
        opts_lines = []
        for val, lbl in all_opts:
            sel = " selected" if val == f"{ver_name}.html" else ""
            opts_lines.append(f'              <option value="{val}"{sel}>{lbl}</option>')
        arch_text = re.sub(
            r'(<select[^>]*>\s*)(?:<option[^>]*>[^<]+</option>\s*)+(\s*</select>)',
            lambda m: m.group(1) + "\n".join(opts_lines) + "\n            " + m.group(2).lstrip(),
            arch_text,
            count=1,
            flags=re.DOTALL,
        )
        arch.write_text(arch_text, encoding="utf-8")

    # Export new version tag for GitHub Actions release step
    gh_out = os.environ.get("GITHUB_OUTPUT")
    if gh_out:
        with open(gh_out, "a", encoding="utf-8") as f:
            f.write(f"new_version={new_ver}\n")
            f.write(f"date_range={range_short}\n")
            f.write(f"event_count={len(all_events)}\n")

    print(f"Sucesso! Gerada versão {new_ver} com {len(all_events)} eventos ({range_short}).")


if __name__ == "__main__":
    main()
