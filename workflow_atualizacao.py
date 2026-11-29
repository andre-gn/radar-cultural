# Workflow de Orquestração dos 8 Agentes do Radar Cultural
# Pode ser executado via ferramenta run_workflow(ScriptPath="c:/Users/lucas/Desktop/radar-cultural/workflow_atualizacao.py")
from datetime import datetime, timedelta

hoje = datetime.now()
# Calcula o domingo da semana seguinte (cobrindo 2 finais de semana completos)
# Em Python weekday(): Seg=0, Ter=1, Qua=2, Qui=3, Sex=4, Sab=5, Dom=6
dias_ate_primeiro_domingo = (6 - hoje.weekday()) % 7
if dias_ate_primeiro_domingo == 0:
    dias_ate_primeiro_domingo = 7
segundo_domingo = hoje + timedelta(days=dias_ate_primeiro_domingo + 7)

data_inicio = args.get("data_inicio", hoje.strftime("%d/%m/%Y"))
data_fim = args.get("data_fim", segundo_domingo.strftime("%d/%m/%Y"))

log(f"Iniciando Radar Cultural para a janela: {data_inicio} até {data_fim} (2 finais de semana)")

AGENTES = [
    ("01_shows.md", "Agente 01 - Shows e Festivais"),
    ("02_festas.md", "Agente 02 - Festas LGBTQIA+ e Pop"),
    ("03_cinema.md", "Agente 03 - Cinema"),
    ("04_cultura.md", "Agente 04 - Cultura e Exposicoes"),
    ("05_atividades_manuais_cursos.md", "Agente 05 - Atividades Manuais e Cursos"),
    ("06_feiras_de_rua.md", "Agente 06 - Feiras de Rua e Parques"),
    ("07_danca.md", "Agente 07 - Danca (Forro e Vogue)"),
    ("08_esportes.md", "Agente 08 - Esportes e Competicoes"),
]

phase(f"Curadoria Paralela (8 Agentes: {data_inicio} a {data_fim})")

resultados = await parallel(
    AGENTES,
    lambda item: agent(
        f"Você é o {item[1]} do projeto Radar Cultural.\n"
        f"Data da verificação: {data_inicio}.\n"
        f"Janela de pesquisa (2 finais de semana): {data_inicio} até {data_fim}.\n"
        f"Leia c:\\Users\\lucas\\Desktop\\radar-cultural\\{item[0]} e README.md.\n"
        f"Pesquise na web eventos reais e confirmados em São Paulo e região para essa janela e retorne entre 5 e 8 recomendações completas seguindo estritamente o formato do arquivo {item[0]}.",
        schema={"type": "string"},
        role=item[1],
        type_name="research",
    )
)

phase("Consolidação, Versionamento e Deploy no GitHub Pages")

consolidacao = await agent(
    f"Recebemos os relatórios atualizados dos 8 agentes para a janela {data_inicio} a {data_fim}:\n\n"
    + "\n\n---\n\n".join(resultados)
    + "\n\nAgora execute:\n"
    "1. Archive o index.html atual em um arquivo de versão anterior (ex: v1.X.html) e adicione-o no <select> de histórico de versões no topo.\n"
    "2. Atualize c:\\Users\\lucas\\Desktop\\radar-cultural\\index.html com os novos eventos e as datas da janela na interface Material Design 3 com a roda de 8 agentes.\n"
    "3. Sincronize com c:\\Users\\lucas\\Desktop\\radar-cultural-agentes-atualizado.\n"
    "4. Publique os arquivos atualizados e crie uma nova release incremental no repositório andre-gn/radar-cultural usando 'C:\\Program Files\\GitHub CLI\\gh.exe'.",
    schema={"type": "string"},
    role="Consolidador e Publicador GitHub Pages",
    type_name="self",
)

log("Atualização concluída com sucesso!")
print(consolidacao)
