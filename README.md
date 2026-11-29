# Radar Cultural --- agentes especializados (v1.1)

Este diretório contém oito instruções independentes para agentes de
curadoria:

1.  Shows e festivais (`01_shows.md`)
2.  Festas (`02_festas.md`)
3.  Cinema (`03_cinema.md`)
4.  Cultura e exposições (`04_cultura.md`)
5.  Atividades manuais e cursos (`05_atividades_manuais_cursos.md`)
6.  Feiras de rua (`06_feiras_de_rua.md`)
7.  Dança (`07_danca.md` — atualizado na v1.1 com ordem de prioridade para Forró: 1º festa com aula, 2º aula sem festa, 3º festa sem aula)
8.  Esportes e competições (`08_esportes.md` — novo na v1.1: vôlei, ginástica, natação, remo e esportes aquáticos para assistir presencialmente)

## Como usar

Cada arquivo `.md` pode ser carregado como instrução de sistema ou
contexto de um agente separado. Todos os agentes devem receber também a
configuração geral do projeto (região, janela de pesquisa, frequência e
orçamento) e as regras comuns de verificação.

## Regras comuns recomendadas

-   Pesquisar eventos futuros e confirmar data, local e status.
-   Priorizar páginas oficiais de organizadores, instituições, espaços e
    venda de ingressos.
-   Incluir link e data da verificação.
-   Não inventar preços, horários, atrações ou disponibilidade.
-   Distinguir fatos confirmados de informações não publicadas.
-   Eliminar eventos duplicados.
-   Não recomendar evento encerrado.
-   Considerar São Paulo como região principal e ampliar para cidades
    próximas conforme o perfil de cada agente.
-   Registrar identificador ou URL do evento para evitar repetições em
    execuções futuras.

## Histórico de Versões

- **v1.1 (29/11/2026):** Inclusão do Agente 08 (`08_esportes.md`) e atualização dos critérios de prioridade de Forró no Agente 07 (`07_danca.md`). Interface web Material Design 3 atualizada com roda radial de 8 agentes e seletor de versões (`v1.1` / `v1.0`).
- **v1.0 (28/11/2026):** Versão inicial com 7 agentes especializados e interface web Material Design 3.
