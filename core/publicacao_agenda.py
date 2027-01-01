"""Agenda das publicações de vitrine: quem está devendo atualização, e por quê.

Núcleo puro. A decisão de "o que publicar agora" não depende de relógio de
agendador, de rede nem de banco -- só do estado gravado e do instante passado.
É isso que torna o comportamento testável e que faz a recuperação por
inicialização funcionar de graça.

**A cadência é medida contra a última publicação BEM-SUCEDIDA, nunca contra um
horário.** Um agendador que dispara "todo dia às 19:30" perde o dia inteiro se a
máquina estiver desligada às 19:30, e no dia seguinte publica como se nada
tivesse acontecido -- a vitrine envelhece e o registro diz que está em dia. Aqui
o atraso é sempre visível: se a última publicação do alvo tem 3 dias e a
cadência é diária, ele está devendo, seja qual for a hora em que a rotina rodar.
Ligar o computador depois de uma semana fora publica o que venceu, na ordem.

Duas regras que existem por incidente, não por gosto:

**Falha não vira silêncio.** Um alvo cujo último desfecho foi erro está sempre
devendo, independentemente da cadência. Sem isso, uma falha em alvo mensal
espera um mês pela próxima tentativa. Em 31/08/2026 havia duas automações
falhando sem ninguém saber -- a tarefa local de backfill (exit 1 a cada logon,
desde que passou a chamar um Python sem as dependências) e o job de FIIs do
`market-refresh.yml` (10 execuções diárias seguidas em erro, consultando no
Supabase tabelas que a migração local-first deixou só no armazém).

**"Diário" é dia de calendário local, não 24 horas corridas.** A diferença
parece cosmética e não é: com um gatilho fixo às 19:30 e a régua em horas, uma
vitrine publicada às 20:03 tem 23h27 na hora do gatilho seguinte, é pulada, e só
sai no dia seguinte -- a rotina publica dia sim, dia não e o log não acusa nada,
porque pular estava certo pela regra. Pior no regime estável: publicando todo
dia às 19:30, a idade no gatilho seguinte é exatamente 24h, e ficar acima ou
abaixo do limite passa a depender do jitter do agendador, em segundos. Dia de
calendário elimina a borda -- publicou ontem, está devendo hoje.

O dia é o **local**, e não o UTC, porque o gatilho é local. Em UTC-3 a virada
do dia UTC cai às 21:00 locais: uma publicação que termine depois disso -- e a
cadeia de FIIs leva perto de uma hora, então começar às 19:30 e fechar às 21:10
não é hipótese remota -- cairia no mesmo dia UTC do gatilho da noite seguinte.
Uma régua em UTC pularia esse dia, que é o defeito de novo, só que mais raro e
por isso mais difícil de enxergar.

**Safra PIT não tem cadência de calendário.** `market_us.score_vintages` é
história point-in-time: republicar a mesma versão todo dia grava exatamente as
mesmas linhas. O gatilho dela é a versão da metodologia mudar. Manter isso como
cadência de dias seria pagar IO do Supabase todo dia para não mudar nada.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from core.us_benchmark import US_BENCHMARKS as _US_BENCHMARKS

#: Lidos do mapa versionado do seletor "Benchmark de mercado": índice novo no
#: seletor entra na publicação diária sem ninguém lembrar de mexer aqui.
SIMBOLOS_BENCHMARK_EUA: tuple[str, ...] = tuple(
    sorted({s for s in _US_BENCHMARKS.values() if s}))

#: `ultimo_status` do alvo cujo publicador rodou, mas cujo artefato ainda não
#: chegou à `origin/main`. Ver `registrar_resultado`.
STATUS_ARTEFATO_PENDENTE = "artefato_pendente"


@dataclass(frozen=True)
class Alvo:
    """Uma superfície publicada e como ela é atualizada.

    ``passos`` é uma sequência de comandos, cada um sendo o que vai depois do
    interpretador Python. Sequência, e não comando único, porque a atualização
    de FIIs é uma cadeia de dez etapas que só faz sentido inteira: o snapshot
    publicado sai da última, mas a primeira é que traz o dado novo. Um passo que
    falha aborta os seguintes e reprova o alvo -- meia cadeia publicada é pior
    do que cadeia nenhuma, porque a vitrine sai internamente incoerente.

    Guardar os comandos aqui -- e não no script do agendador -- existe porque os
    publicadores divergem no padrão de escrita: ``publish_fii_selection_from_local``
    e ``publish_us_snapshot_from_local`` GRAVAM por omissão (``--dry-run`` é que
    é opcional), enquanto ``publish_us_score_vintages``, ``publish_us_prices_monthly``,
    ``publish_us_delistings`` (e, fora da rotina desde 15/11/2026,
    ``publish_b3_metrics_to_supabase``) SIMULAM por omissão e só gravam com
    ``--apply``. Chamar os do segundo grupo sem a flag
    não dá erro: imprime o resumo, sai com código 0 e não publica nada. A rotina
    marcaria sucesso e a vitrine envelheceria em silêncio.

    ``precisa_armazem`` diz se o alvo depende do Docker local. Vale para todos os
    de hoje, e é o motivo estrutural de nada disto poder ser um GitHub Action:
    as 18 tabelas de trabalho do pipeline de FIIs existem só no armazém.

    ``artefatos`` são os caminhos DO REPOSITÓRIO que a publicação reescreve.
    Ficam declarados aqui, e não descobertos por varredura de `data/public/`,
    para que um alvo nunca leve junto o artefato de outro. O único diretório
    declarado é `data/public/rag`, do corpus RAG, porque o número de partições
    varia com o dado (letra e ano) e partição removida também precisa ir para
    o commit. Quem os commita é `core.publicacao_git`.

    ``timeout_passo_min`` sobrepõe o teto por passo do agendador. Só para quem
    varre o universo inteiro na brapi: o `daily` levava 74-80 min no GitHub com
    1,0 s de intervalo, e o teto padrão é 90.
    """

    chave: str
    titulo: str
    passos: tuple[tuple[str, ...], ...]
    cadencia_dias: int | None
    modulo: str
    versao_de: str | None = None
    precisa_armazem: bool = True
    artefatos: tuple[str, ...] = ()
    timeout_passo_min: int | None = None

    @property
    def por_versao(self) -> bool:
        return self.cadencia_dias is None


# A cadeia de FIIs roda contra o ARMAZÉM (`--warehouse`), não contra o Supabase.
# Não é preferência: das 22 tabelas `market.fii*`, 18 existem só no armazém --
# `fii_source_releases`, `fii_metric_observations`, `fii_parser_calibrations` e
# companhia. Foi tentar rodar isto remotamente que quebrou o `market-refresh.yml`
# em 10 execuções diárias seguidas, sempre no mesmo ponto: `apply_fii_schema`
# batendo em `relation "market.fii_source_releases" does not exist`.
# Ordem (10/11/2026): as etapas SEM brapi (CVM, vacancia, entidades, confianca)
# vem antes de `fiis` e `fiis-series`, que dependem da cota da brapi. Desde
# 29/10 a cota da brapi estourou (plano Gratuito, 15.000 req/30 dias): `fiis`
# estourava os 5400 s em todas as rodadas, abortava a cadeia no passo 2 e
# `fiis-cvm` nao rodava havia 12 dias (998 fundos parados em 2026-09-01).
# `fiis-cotahist` (10/11/2026) tambem dispensa a brapi: promove a
# `market.fiis.price` o fechamento mais novo da fita da B3, que o alvo
# `b3_pregao` carrega antes desta cadeia. Sem ela a cotacao congelou em 29/10,
# porque `fiis` falha todo dia e o `reprocess` so regrava a foto velha.
# `fiis-metrics` (12/11/2026) e a serie MENSAL do informe da CVM em
# `market.fii_metrics_monthly` (VPA, patrimonio, cotistas, composicao). Nao
# estava em cadeia nenhuma: rodava so a mao, e a serie parou em 05/2026 para
# 282 dos 325 fundos -- o P/VP historico e a serie de VPA da tela pararam
# junto. So depende da CVM (3 ZIPs anuais, ~30 s), por isso vem antes da brapi.
_CADEIA_FII = (
    ("-m", "scripts.apply_fii_schema", "--warehouse"),
    ("run_market_ingest.py", "fiis-cvm", "--warehouse", "--json"),
    ("run_market_ingest.py", "fiis-metrics", "--warehouse", "--json"),
    ("run_market_ingest.py", "fiis-vacancia", "--warehouse", "--json"),
    ("run_market_ingest.py", "fiis-entities", "--warehouse", "--json"),
    ("run_market_ingest.py", "fiis-confidence", "--warehouse", "--json"),
    ("run_market_ingest.py", "fiis-cotahist", "--warehouse", "--json"),
    ("run_market_ingest.py", "fiis", "--warehouse", "--json"),
    ("run_market_ingest.py", "fiis-series", "--warehouse", "--json"),
    ("run_market_ingest.py", "fiis-monitor", "--warehouse", "--json"),
)

# A fita diária da B3 (COTAHIST) no armazém: FIIs (BDI 12) em
# `fii_b3_security_history`, ações (BDI 02) em `b3_security_history`. Nada a
# agendava: em 29/09/2026 a de FIIs parava em 14/07 e a de ações em 01/09, e a
# liquidez, a Memória de Mercado e o detalhe da B3 no túnel liam essa idade.
# O primeiro passo baixa o ZIP (e o deixa no cache); o segundo relê o mesmo
# ZIP, sem rede. Dois anos para não perder dezembro na virada -- o ano
# fechado e já carregado não é baixado de novo.
_ATUALIZAR_TTM_B3 = ("run_market_ingest.py", "reprocess", "--somente-ttm",
                      "--cvm", "--warehouse", "--json")
_CADEIA_PREGAO = (
    ("run_market_ingest.py", "fiis-b3-history", "--warehouse", "--json",
     "--years", "2"),
    ("scripts/ingerir_precos_b3.py", "--apply", "--anos", "recentes",
     "--cache-apenas"),
    # Por ultimo: com a fita de acoes ja carregada, o fechamento mais novo vira
    # a cotacao da acao (market.b3_cotacao_atual) sem depender da cota da brapi.
    # Sem a migration 089 a etapa termina 0 e nomeia a tabela ausente no log.
    ("run_market_ingest.py", "acoes-cotahist", "--warehouse", "--json"),
    _ATUALIZAR_TTM_B3,
    # Sem publicador para o Supabase (15/11/2026). A cotação fica no armazém
    # (market.b3_cotacao_atual) e o app4 a lê de lá. O
    # `scripts/publish_b3_cotacao_from_local.py` segue no repositório para
    # uso manual, fora da rotina: o Supabase free não recebe atualização.
)

# Documentos de companhias abertas (CVM/IPE) em `public.docs_corporativos`.
# Nada agendava a coleta: em 29/09/2026 o último documento era de 04/09, e as
# LLMs da B3 e as Informações Recentes liam essa idade. O primeiro passo traz
# os metadados novos do ano (resultado, fato relevante, provento); o segundo
# extrai o texto completo com teto de 100 documentos por dia -- o mesmo job do
# gotejamento, com disjuntor contra bloqueio da CVM. Uma cadeia só: metadado
# sem texto vira chunk de ruído no RAG.
_CADEIA_CVM_IPE = (
    ("scripts/backfill_cvm_ipe.py", "--years", "recentes", "--apply"),
    ("scripts/drenar_cvm_fulltext.py", "--ciclos", "5", "--por-ciclo", "20",
     "--delay", "1.5"),
)

# Empresas B3 pela brapi (caminho A, 05/10/2026). Rodava no GitHub contra o
# Supabase: cada recálculo de indicador lia demonstrações e preços de lá
# (egress, numa conta que estourou a cota) e cada consulta gravava o payload
# bruto em `brapi_raw_payloads` (64 MB de 500). Agora ingere só no armazém.
# Até 15/11/2026 havia um último passo, `scripts/publish_b3_brapi_from_local.py
# --apply`, que levava ao Supabase o que o app lê. Saiu por diretriz do
# usuário: o Supabase free não recebe atualização, e o app4 lê a B3 do
# armazém. O script fica no repositório para uso manual.
# Em 01/01/2027 o usuário autorizou uma única volta: os rendimentos dos FIIs,
# que iam junto naquele passo (alvo `fii_rendimentos`). Ações seguem fora.
_CADEIA_B3_BRAPI = (
    ("run_market_ingest.py", "daily", "--source", "market", "--warehouse",
     "--json"),
    _ATUALIZAR_TTM_B3,
    ("run_market_ingest.py", "setores", "--warehouse", "--json"),
    ("-m", "scripts.snapshot_b3_readiness", "--warehouse"),
)
_CADEIA_B3_BRAPI_ANUAL = (
    ("run_market_ingest.py", "annual", "--source", "market", "--warehouse",
     "--json"),
    _ATUALIZAR_TTM_B3,
)
ALVOS: tuple[Alvo, ...] = (
    Alvo(
        # Os arquivos diários independem da descarga anual usada pelos FIIs.
        chave="b3_acoes_diario",
        titulo="Fechamentos diários das ações da B3",
        passos=(("scripts/ingerir_precos_b3.py", "--diarios", "--apply"),),
        cadencia_dias=1,
        modulo="b3",
    ),
    Alvo(
        # Rodar mesmo se uma fonte anterior falhar mantém os fundamentos
        # independentes da cotação e permite o diagnóstico pelo leitor.
        chave="b3_ttm",
        titulo="Indicadores correntes da B3 com CVM e pregão",
        passos=(("run_market_ingest.py", "acoes-cotahist", "--warehouse", "--json"),
                _ATUALIZAR_TTM_B3),
        cadencia_dias=1,
        modulo="b3",
    ),
    Alvo(
        chave="b3_pregao",
        titulo="Pregão diário da B3 no armazém (FIIs e ações)",
        passos=_CADEIA_PREGAO,
        cadencia_dias=1,
        modulo="b3",
    ),
    Alvo(
        # Documentos de FIIs (FNET) em `market.fii_documents`: saem do arquivo
        # EVENTUAL da CVM, lido pela carga estruturada. Ela não estava na
        # cadeia diária -- em 29/09/2026 o último documento era de 15/07, a
        # data da última carga manual. Download condicional (ETag) e ponto de
        # controle por hash: arquivo que não mudou não é relido. Dois anos
        # para não perder dezembro na virada. Antes de `fii_ingest`, que lê as
        # observações mensais que esta carga também grava.
        chave="fii_documentos",
        titulo="Documentos de FIIs da CVM (FNET) no armazém",
        passos=(("run_market_ingest.py", "fiis-cvm-structured", "--warehouse",
                 "--json", "--years", "2"),),
        cadencia_dias=1,
        modulo="fii",
    ),
    Alvo(
        chave="cvm_ipe",
        titulo="Documentos CVM/IPE das companhias no armazém",
        passos=_CADEIA_CVM_IPE,
        cadencia_dias=1,
        modulo="b3",
    ),
    Alvo(
        # Entregas à SEC (8-K, 10-Q, 10-K, DEF 14A...) das ações dos EUA, o
        # equivalente americano de `cvm_ipe`. Sem isto a tela de relatórios
        # declarava em texto fixo que "não há base de filings da SEC", e a LLM
        # respondia sobre resultado sem saber do 8-K do dia. Uma requisição por
        # CIK a 4/s: ~3 mil empresas em ~13 min. Diário porque o 8-K sai
        # quando o fato acontece, não no fim do trimestre. Antes de
        # `informacoes_recentes`, que é quem leva os documentos à vitrine.
        chave="us_sec_filings",
        titulo="Documentos da SEC das ações dos EUA no armazém",
        passos=(("run_us_ingest.py", "filings", "--warehouse", "--json"),),
        cadencia_dias=1,
        modulo="us",
    ),
    Alvo(
        chave="fii_ingest",
        titulo="Ingestão de FIIs no armazém",
        passos=_CADEIA_FII,
        cadencia_dias=1,
        modulo="fii",
    ),
    Alvo(
        # Sem isto a renda dos FIIs na tela parou em 14/11/2026. Só insere
        # linhas de FII em `market.dividends`; ver o cabeçalho do script.
        chave="fii_rendimentos",
        titulo="Rendimentos dos FIIs no banco do site",
        passos=(("scripts/publish_fii_rendimentos_from_local.py", "--apply"),),
        cadencia_dias=1,
        modulo="fii",
    ),
    Alvo(
        chave="fii_selection",
        titulo="Vitrine de FIIs (seleção)",
        passos=(("scripts/publish_fii_selection_from_local.py",),),
        cadencia_dias=1,
        modulo="fii",
        # O app publicado lê este arquivo do repositório quando o Supabase não
        # responde; ele vence por `as_of_date`, então republicar sem commitar
        # deixa a `main` com um fallback que vai expirar.
        artefatos=("data/public/fii_selection_snapshot_v2.json.gz",),
    ),
    # `b3_metrics` (publish_b3_metrics_to_supabase) e `b3_vintages`
    # (publish_b3_vintages_from_local) saíram em 15/11/2026: os dois só
    # gravavam no Supabase, que não recebe mais atualização. Métricas e safras
    # PIT da B3 ficam no armazém. Os scripts seguem no repositório.
    Alvo(
        chave="us_snapshot",
        titulo="Vitrine dos EUA (company_snapshots)",
        # Cadeia, e não só o publicador: o preço diário dos EUA não era coletado
        # por rotina nenhuma. `prices_daily` parou em 15/09, o giro saiu dali
        # e, a partir de 26/09, o publicador recusou todo dia por giro com mais
        # de 7 dias (`LIQUIDITY_MAX_AGE_DAYS`) -- e sem giro fresco a Criação de
        # Portfólio dos EUA bloqueia. Mesmo precedente de `fii_ingest` e
        # `macro_insumos`: publicar sem coletar antes só renova a data do
        # arquivo sobre o dado velho.
        #
        # Cadência de 2 dias, e não 7: com teto de giro de 7 dias, publicar a
        # cada 7 vence no meio do ciclo por qualquer atraso. Dois dias absorvem
        # fim de semana e feriado. O custo no Supabase é baixo: upsert por
        # símbolo numa tabela de ~39 MB, espaço que o autovacuum reaproveita.
        #
        # Fundamentos (10/11/2026): nenhum alvo reingeria demonstracoes -- o
        # `daily` e so preco e `us_sec_filings` so a lista de documentos --, e
        # `income_statements`/`market_cap_history` pararam em 02/10 (o 10-K FY2026
        # da AAPL, de 03/11, nao entrou). `fundamentals --novos` reingere SO as
        # empresas com 10-K/10-Q em `sec_filings` posterior a ultima extracao
        # (`us_sec_filings` roda antes na fila). Lote de 600 e teto de 45 min
        # (a rotina e morta em 4 h; ver PRAZO_ROTINA_MIN): o que sobra volta no
        # dia seguinte, a mais atrasada primeiro. Antes do `daily` para que o
        # `enrich` abaixo derive o valor de mercado com preco e acoes novos.
        passos=(
            ("run_us_ingest.py", "fundamentals", "--warehouse", "--json",
             "--novos", "--no-prices", "--limit", "600", "--max-minutos", "45"),
            ("run_us_ingest.py", "daily", "--warehouse", "--json"),
            ("run_us_ingest.py", "enrich", "--warehouse", "--json"),
            ("run_us_ingest.py", "snapshot", "--warehouse", "--json"),
            ("scripts/publish_us_snapshot_from_local.py",),
        ),
        cadencia_dias=2,
        modulo="us",
    ),
    Alvo(
        chave="us_vintages",
        titulo="Safras PIT dos EUA",
        passos=(("-m", "scripts.publish_us_score_vintages", "--apply"),
                ("-m", "scripts.publish_us_score_panel", "--apply")),
        cadencia_dias=None,
        modulo="us",
        versao_de="core.us_methodology:US_FUNDAMENTAL_SCORE_VERSION",
    ),
    Alvo(
        chave="us_delistings",
        titulo="Saídas de bolsa dos EUA",
        passos=(("-m", "scripts.publish_us_delistings", "--apply"),
                ("-m", "scripts.publish_us_score_panel", "--apply")),
        cadencia_dias=30,
        modulo="us",
    ),
    Alvo(
        # Sem este alvo a vitrine ficou 18 dias parada (06/09 a 24/09/2026)
        # com a coleta local rodando a cada 30 min: o publicador existia e
        # ninguém o chamava. Em produção é o único noticiário que as LLMs
        # alcançam. Simula por omissão -- sem `--apply` sairia 0 sem gravar.
        chave="noticias_vitrine",
        titulo="Vitrine de notícias",
        passos=(("scripts/publish_noticias_vitrine.py", "--apply"),),
        cadencia_dias=1,
        modulo="noticias",
    ),
    Alvo(
        # Sentido inverso dos demais: lê o Supabase e grava no armazém os dados
        # de controle financeiro e carteira que só o app publicado escreve.
        # Simula por omissão.
        chave="espelho_supabase",
        titulo="Espelho do Supabase no armazém",
        passos=(("scripts/espelhar_supabase_local.py", "--apply"),),
        cadencia_dias=1,
        modulo="espelho",
    ),
    Alvo(
        # O ajuste macro de score e peso (B3, EUA, FIIs, Portfólio Global) só
        # existia no Docker: em produção as quatro telas diziam "indisponível".
        # E a coleta nem estava agendada -- parou em 09/09/2026 sem ninguém ver.
        # Uma cadeia só, e não dois alvos: publicar sem coletar antes renovaria
        # a data do arquivo sobre o cenário velho. O publicador também recusa
        # coleta com mais de 7 dias. A coleta doméstica LÊ o Supabase
        # (`public.macro`) e grava no Docker.
        chave="macro_insumos",
        titulo="Insumos macro das carteiras",
        passos=(
            ("run_macro_updates.py",),
            ("run_macro_domestic_sync.py",),
            ("scripts/publish_macro_insumos.py",),
        ),
        cadencia_dias=1,
        modulo="macro",
        artefatos=("data/public/macro_insumos.json.gz",),
    ),
    Alvo(
        # CDI diário de ``get_rentabilidade_rv_b3`` (o bloco "Rentabilidade vs
        # CDI" saiu da tela em #477; o cálculo segue no core). Em 03/10/2026 a
        # Streamlit Cloud mostrava "Sem série do CDI": a API REST do SGS
        # sumiu do DNS (``core.bcb_sgs`` cai no SOAP). O app lê o arquivo e só
        # pede ao BCB os dias depois dele. Não usa o armazém.
        chave="cdi_diario",
        titulo="CDI diário (BCB/SGS 12)",
        passos=(("scripts/publicar_cdi_diario.py",),),
        cadencia_dias=1,
        modulo="macro",
        precisa_armazem=False,
        artefatos=("data/public/cdi_diario.json.gz",),
    ),
    Alvo(
        chave="ipca_grupos",
        titulo="IPCA por grupo e pesos do IBGE (SIDRA 7060)",
        passos=(("scripts/publicar_ipca_grupos.py",),),
        cadencia_dias=7,
        modulo="macro",
        precisa_armazem=False,
        artefatos=("data/public/ipca_grupos.json.gz",),
    ),
    Alvo(
        # Catálogo do IPCA por subitem (SIDRA 7060, variáveis 63 e 66) que a aba
        # IPCA Pessoal v2 lê. Arquivo canônico, sem data de geração: sem mês
        # novo do IBGE ele não muda. Semanal basta (o IBGE publica ~dia 10).
        chave="ipca_catalogo",
        titulo="Catálogo do IPCA por subitem (SIDRA 7060)",
        passos=(("scripts/publicar_ipca_catalogo.py",),),
        cadencia_dias=7,
        modulo="macro",
        precisa_armazem=False,
        artefatos=("data/public/ipca_catalogo.json.gz",),
    ),
    Alvo(
        # Curva do Tesouro Direto (`public.tesouro_market_rates`), a mesma que o
        # `data_pipeline.yml` baixa no GitHub. O servidor do Tesouro
        # Transparente derruba as conexões dos runners do GitHub
        # (`ConnectionResetError(104)`): runs #200, #202, #205, #213 e #214
        # (22-29/11/2026), e no #215 (29/11, 19:42 UTC) as quatro tentativas
        # com espera do PR #816 caíram todas. A curva parou em 25/11.
        # Daqui, com o IP de casa, roda o mesmo job, que grava direto no
        # Supabase -- não usa o armazém. Sem `--force` de propósito: se o
        # GitHub já baixou no dia, o job sai "pulado" (código 0) sem baixar de
        # novo; se a última curva boa é de antes, baixa. Job que falha sai com
        # código 1 (`run_data_updates.codigo_saida`), e o alvo fica devendo.
        chave="tesouro_curva",
        titulo="Curva do Tesouro Direto (Tesouro Transparente)",
        passos=(("run_data_updates.py", "--source", "update_tesouro_curva",
                 "--json"),),
        cadencia_dias=1,
        modulo="macro",
        precisa_armazem=False,
    ),
    Alvo(
        chave="macro_brasil",
        titulo="Macro do BCB para as LLMs (Selic meta, IPCA 12m, Focus)",
        # Ingestão antes da publicação, como em `macro_insumos`: publicar sem
        # coletar só renovaria a data do arquivo. A ingestão grava no armazém
        # (categoria `unmapped`, fora do score das carteiras); o publicador lê
        # de lá e escreve o arquivo que o bloco CONTEXTO DE MERCADO usa em
        # produção. Auditoria app4 de 04/10/2026, LLM-A2/A7.
        passos=(
            ("scripts/ingerir_macro_brasil.py",),
            ("scripts/publish_macro_brasil.py",),
        ),
        cadencia_dias=1,
        modulo="macro",
        artefatos=("data/public/macro_brasil.json.gz",),
    ),
    Alvo(
        # Histórico de múltiplos (B3 anual, FII mensal, EUA anual) e a
        # volatilidade usada na escolha de pares da Inteligência dos Ativos.
        # Vem de tabelas pesadas que só existem no armazém (fita da B3,
        # prices_monthly), por isso é arquivo em data/public, não tabela no
        # Supabase. O dado é anual/mensal: semanal basta.
        chave="valuation_historico",
        titulo="Histórico de valuation da Inteligência dos Ativos",
        passos=(("scripts/publish_valuation_historico.py",),),
        cadencia_dias=7,
        modulo="b3",
        artefatos=("data/public/valuation_historico.json.gz",),
    ),
    Alvo(
        # Painel mensal dos cenários análogos (Memória de Mercado aplicada ao
        # macro): "da última vez que a Selic começou a cair com a bolsa
        # subindo, o que aconteceu?". Depois de `macro_brasil` (Selic e IPCA
        # do dia) e de `valuation_historico` (P/L mediano), que vêm antes na
        # fila; o publicador recusa Selic ou BOVA11 parados. Lê só o armazém
        # e arquivos; o casamento roda na hora da pergunta.
        chave="cenarios_analogos",
        titulo="Cenários análogos para as LLMs (Memória de Mercado)",
        passos=(("scripts/publish_cenarios_analogos.py",),),
        cadencia_dias=1,
        modulo="macro",
        artefatos=("data/public/cenarios_analogos.json.gz",),
    ),
    Alvo(
        # Série mensal de fundamentos dos FIIs (VPA, patrimônio, cotistas,
        # composição) com o fechamento mensal da fita da B3 para o P/VP. No
        # Supabase a market.fii_metrics_monthly parou em 05/2026 (sem espaço
        # e sem egress); o armazém é renovado pela etapa `fiis-metrics` da
        # cadeia de FIIs e vai até o último informe mensal que a CVM publicou
        # (~1 mês de atraso). O dado é mensal, mas o P/VP do mês corrente muda
        # com o preço: semanal basta e limita o histórico no git.
        chave="fii_metrics_monthly",
        titulo="Série mensal de fundamentos dos FIIs",
        passos=(("scripts/publish_fii_metrics_monthly.py",),),
        cadencia_dias=7,
        modulo="fii",
        artefatos=("data/public/fii_metrics_monthly.json.gz",),
    ),
    Alvo(
        # Fechamento do último pregão de cada mês (COTAHIST, sem retroajuste)
        # para a Evolução Patrimonial de quem não tem foto de custódia: a
        # carteira é remontada pelas negociações e avaliada mês a mês. A fita
        # mora no armazém; market.historical_prices do Supabase mistura séries
        # ajustadas e brutas. Depois de b3_pregao, que traz o pregão novo.
        chave="precos_mensais_b3",
        titulo="Fechamento mensal bruto da B3",
        passos=(("scripts/publish_precos_mensais_b3.py",),),
        cadencia_dias=7,
        modulo="b3",
        artefatos=("data/public/precos_mensais_b3.json.gz",),
    ),
    Alvo(
        # Fechamento de cada um dos últimos 63 pregões, para o bloco de
        # contexto das LLMs e a ferramenta `preco_diario_recente`. Em 29/10/2026
        # o chat só tinha o fechamento mensal de 05/10 e não viu a queda de
        # 26/10 (BOVA11 −14,5%). Lê os ZIPs do COTAHIST que `b3_pregao` deixa no
        # cache, sem tocar no armazém.
        chave="pregoes_recentes_b3",
        titulo="Pregões recentes da B3 para as LLMs (COTAHIST)",
        passos=(("scripts/publish_pregoes_recentes_b3.py",),),
        cadencia_dias=1,
        modulo="b3",
        precisa_armazem=False,
        artefatos=("data/public/pregoes_recentes_b3.json.gz",),
    ),
    Alvo(
        # Proventos de renda por ano para o card e o gráfico de dividendos da
        # Empresas B3, a série da LLM e o adapter de FII. Lê a resposta mais
        # nova da brapi arquivada no armazém, não `market.dividends`, onde o
        # upsert guarda cada revisão ao lado da anterior. A resposta que
        # `b3_brapi` (fim da fila) traz hoje entra amanhã.
        chave="proventos_b3",
        titulo="Proventos de renda da B3 por ano",
        passos=(("scripts/publish_proventos_b3.py",),),
        cadencia_dias=1,
        modulo="b3",
        artefatos=("data/public/proventos_b3.json.gz",),
    ),
    Alvo(
        # Curvas diárias da Carteira 20 contra BOVA11, CDI e pesos iguais, que a
        # aba 📒 Carteira 20 lê. O retorno das ações estende a série da
        # pesquisa com o COTAHIST que `b3_pregao` acabou de baixar e os
        # proventos de `market.dividends`; o CDI é o arquivo de `cdi_diario`.
        # Os dois vêm antes na fila. Os proventos que `b3_brapi` (fim da fila)
        # traz hoje entram amanhã: a extensão é recalculada inteira a cada
        # rodada e marca como suspeito o dia ex ainda sem provento. Antes do
        # primeiro pregão depois da execução, não grava nada e sai com 0.
        chave="carteira20_desempenho",
        titulo="Desempenho diário da Carteira 20",
        passos=(("scripts/carteira20_desempenho.py",),),
        cadencia_dias=1,
        modulo="b3",
        artefatos=("data/public/carteira20_desempenho.json",),
    ),
    Alvo(
        # Medição mensal do protocolo da Carteira 20 (curva por aportes e
        # teórica, IR por preço médio, IPCA), que a aba 📒 Carteira 20 lê. As
        # mesmas fontes do desempenho diário, mais o IPCA do `macro_brasil`
        # (antes na fila). Roda todo dia porque refaz a conta inteira desde a
        # inaugural: provento que chega depois do fechamento corrige o mês. Antes
        # do primeiro fechamento (30/11/2026) grava o arquivo sem meses; uma
        # rodada que mede menos meses do que o publicado não grava e falha.
        chave="carteira20_medicao",
        titulo="Medição mensal da Carteira 20",
        passos=(("scripts/carteira20_medicao.py",),),
        cadencia_dias=1,
        modulo="b3",
        artefatos=("data/public/carteira20_medicao.json",),
    ),
    Alvo(
        # Notícias filtradas por relevância, relatórios (documentos CVM/SEC) e
        # eventos datados por ativo, para a Inteligência dos Ativos. Lê o
        # acervo de notícias e os documentos que só existem no armazém; o
        # Supabase passou dos 500 MB, então sai como arquivo em data/public.
        # Grava por omissão (`--dry-run` só mede). Notícia envelhece em dias.
        chave="informacoes_recentes",
        titulo="Informações recentes dos ativos",
        passos=(("scripts/publish_informacoes_recentes.py",),),
        cadencia_dias=1,
        modulo="noticias",
        artefatos=("data/public/informacoes_recentes.json.gz",),
    ),
    Alvo(
        # Corpus RAG (chunks CVM/IPE) em Parquet, que o app lê por DuckDB. Só
        # o armazém tem os chunks, e desde o PR #393 a coleta e a extração de
        # texto rodam todo dia -- sem este alvo o Parquet parou em 08/09. É
        # semanal, e não diário, porque cada republicação vira histórico no
        # git; o publicador não reescreve nada se a origem não mudou, e a
        # partição por ano limita o que muda ao ano que recebeu documento.
        chave="rag_corpus",
        titulo="Corpus RAG dos documentos CVM (Parquet)",
        passos=(("scripts/publish_rag_corpus_parquet.py",),),
        cadencia_dias=7,
        modulo="b3",
        artefatos=("data/public/rag",),
    ),
    Alvo(
        # Desde 12/12/2026 os jobs do GitHub que consultam a brapi não gravam o
        # payload bruto no Supabase: ele vai para um artefato do Actions
        # (`brapi-raw-<run>-<job>`, 30 dias). Este alvo o traz ao armazém pela
        # mesma `save_raw_payload`, antes da poda, para que a renormalização das
        # demonstrações já o enxergue. Artefato que expira sem importar some de
        # vez -- por isso a cadência diária, com folga de 29 dias.
        chave="brapi_raw_actions",
        titulo="Payload bruto da brapi vindo do GitHub",
        passos=(("scripts/importar_brapi_raw_actions.py", "--apply"),),
        cadencia_dias=1,
        modulo="b3",
    ),
    Alvo(
        # O cache bruto da brapi é o que mais cresce no Supabase: ~2,6 MB/dia de
        # cotações e ~48 MB aos sábados (anuais), sem nada que pode. Os dois
        # scripts existiam e ninguém os chamava -- o último arquivamento foi em
        # 06/09/2026, e o banco passou dos 500 MB do plano free em 26/09.
        # A compactação recusa apagar payload sem cópia local, então arquivar
        # antes é o que a destrava. Preserva o último por (endpoint, ticker), o
        # referenciado e as últimas 48 h. O VACUUM FULL continua manual.
        #
        # Arquivar não basta: o payload chega ao armazém e ninguém o
        # normalizava. O `annual` local só cobre `public.setores` (quase só ON),
        # e em 04/10/2026 103 tickers -- BBDC4, ITUB4, PETR4 -- seguiam no
        # 2026T1 com o payload do 2T26 no disco desde 19/09. O segundo passo
        # regrava as demonstrações a partir dele, sem rede (B3-02).
        #
        # E regrava à força: o modo comum pula o dono cujo payload mais novo já
        # foi normalizado, então linha gravada por normalizador velho nunca
        # sarava. Em 26-27/10/2026 a rotina rodou do checkout sem o PR #558,
        # gravou 26,7 mil demonstrações com o LPA 1000x e o P/L mediano B3
        # calculado do armazém passou a parar em março. Custa ~70 s; o upsert só toca a linha que muda, e
        # só ela ganha updated_at novo -- é o que a publicação B3 leva ao
        # Supabase pela marca d'água.
        chave="brapi_raw_poda",
        titulo="Poda do cache bruto da brapi",
        passos=(
            ("scripts/archive_remote_brapi_raw.py",),
            ("run_market_ingest.py", "renormalize-demonstracoes", "--warehouse",
             "--json", "--forcar"),
            ("scripts/compact_remote_brapi_raw.py", "--apply"),
        ),
        cadencia_dias=1,
        modulo="b3",
    ),
    Alvo(
        # Procedência das demonstrações B3 (rastreada / ponteiro órfão /
        # payload posterior), medida no armazém, que guarda o arquivo completo
        # dos payloads da brapi. A validação B3 lê este arquivo quando o banco
        # conectado não tem `market.brapi_raw_payloads`: é o que deixa a tabela
        # sair do Supabase free sem a tela passar a dizer "sem origem" (INF-A2).
        # Demonstração anual muda por trimestre: semanal basta.
        chave="b3_linhagem",
        titulo="Procedência das demonstrações B3",
        passos=(("scripts/publish_b3_linhagem.py",),),
        cadencia_dias=7,
        modulo="b3",
        artefatos=("data/public/b3_linhagem.json",),
    ),
    Alvo(
        # Índices de referência do backtest dos EUA (SPY, IWB, QQQ). O alvo
        # `us_prices` publica a série mensal a cada 30 dias, mas nenhum passo
        # baixava o preço dos índices nem derivava o mensal deles: o `daily` da
        # vitrine só renova ações do universo, e ETF está fora dele por regra
        # (`core.us_instrumento.TIPOS_FORA`). Resultado: o S&P 500 nunca chegou
        # à Curva de capital do app publicado (06/11/2026).
        #
        # `prices` e não `daily`: baixa o histórico inteiro, que o armazém não
        # tinha (o SPY tinha 9 linhas), e refaz o retroajuste de split sozinho.
        # Três símbolos, segundos por execução. O mensal é derivado só para eles,
        # e a publicação vai só com eles -- ~200 linhas cada no Supabase.
        chave="us_benchmarks",
        titulo="Índices de referência dos EUA (SPY, IWB, QQQ)",
        passos=(
            ("run_us_ingest.py", "prices", "--warehouse", "--json",
             "--tickers", *SIMBOLOS_BENCHMARK_EUA),
            ("run_us_ingest.py", "monthly", "--warehouse", "--json",
             "--tickers", *SIMBOLOS_BENCHMARK_EUA),
            ("-m", "scripts.publish_us_prices_monthly", "--apply",
             *(arg for s in SIMBOLOS_BENCHMARK_EUA for arg in ("--simbolo", s))),
        ),
        cadencia_dias=1,
        modulo="us",
    ),
    Alvo(
        # Dados dos ETFs da carteira e dos índices do seletor (taxa, maiores
        # posições, setores, patrimônio, volume), do yfinance, para os oito
        # indicadores de ETF da Inteligência dos Ativos -- que saíam todos
        # "Dado não disponível." porque nenhuma fonte trazia dado de fundo.
        # Lê do Supabase só a lista de posições; não usa o armazém. Semanal:
        # taxa e composição mudam devagar, e cada republicação vira histórico
        # no git.
        chave="etf_dados",
        titulo="Dados dos ETFs da carteira (yfinance)",
        passos=(("scripts/publish_etf_dados.py",),),
        cadencia_dias=7,
        modulo="us",
        precisa_armazem=False,
        artefatos=("data/public/etf_dados.json.gz",),
    ),
    Alvo(
        # Trimestres, exercícios e proventos das ações dos EUA para o chat da
        # empresa, que só recebia a contagem de demonstrativos. Arquivo e não
        # tabela: decisão do usuário (08/11/2026), Supabase perto dos 500 MB.
        # Semanal porque o 10-Q chega uma vez por trimestre por empresa; na
        # temporada de resultados, uma semana é o atraso máximo. Depois de
        # `us_snapshot`, que renova o universo que o publicador lê.
        chave="detalhe_eua",
        titulo="Trimestres e proventos dos EUA para as LLMs",
        passos=(("scripts/publish_detalhe_eua.py",),),
        cadencia_dias=7,
        modulo="us",
        artefatos=("data/public/detalhe_eua.json.gz",),
    ),
    Alvo(
        # O mensal é derivado do diário antes de publicar. Sem o `monthly`, o
        # alvo republicava o que o último `score-history` tinha derivado: o
        # diário refeito pelo retroajuste do Yahoo (split ou provento,
        # `ingest.passado_retroajustado`, 18/11/2026) não chegava ao painel
        # nem ao backtest, que leem `prices_monthly`.
        chave="us_prices",
        titulo="Preços mensais dos EUA",
        passos=(("run_us_ingest.py", "monthly", "--warehouse", "--json"),
                ("-m", "scripts.publish_us_prices_monthly", "--apply"),
                ("-m", "scripts.publish_us_score_panel", "--apply")),
        cadencia_dias=30,
        modulo="us",
    ),
    Alvo(
        # O painel PIT dos EUA publicado também no ARMAZÉM, para o app rodando
        # na máquina contra ele (`scripts/abrir_app_armazem.bat`). Sem isto a
        # Criação de Portfólio dos EUA montava o painel ao vivo: 34,5 s por cache
        # frio no armazém, mais lento que a Cloud lendo o publicado do Supabase.
        # Alvo próprio, e não passo a mais nos alvos dos EUA, para que uma falha
        # aqui não reprove -- e faça repetir -- a publicação no Supabase. Diário
        # porque o armazém recebe preço e safra por várias rotinas; quando nada
        # mudou, a regravação é local e não gasta egress. Painel velho nunca é
        # servido: a impressão do armazém diverge e o leitor monta ao vivo.
        # Depois de todos os alvos dos EUA e antes dos longos da brapi, que
        # ficam no fim da fila.
        chave="us_painel_armazem",
        titulo="Painel PIT dos EUA no armazém local",
        passos=(("-m", "scripts.publish_us_score_panel", "--apply",
                 "--armazem"),),
        cadencia_dias=1,
        modulo="us",
    ),
    Alvo(
        # Últimos da fila, de propósito. O `daily` leva cerca de 2 h, e logo
        # depois de `b3_pregao` empurrava notícias, macro e espelho para além
        # do limite de 4 h da tarefa agendada (ver PRAZO_ROTINA_MIN). No fim, o
        # que o prazo adia é esta ingestão, retomada no dia seguinte. E rodam
        # depois de `brapi_raw_poda`, que regrava as demonstrações
        # (`renormalize-demonstracoes`) antes da ingestão nova.
        chave="b3_brapi",
        titulo="Empresas B3 pela brapi no armazém",
        passos=_CADEIA_B3_BRAPI,
        cadencia_dias=1,
        modulo="b3",
        timeout_passo_min=180,
    ),
    Alvo(
        chave="b3_brapi_anual",
        titulo="Demonstrações B3 pela brapi no armazém (refresh anual)",
        passos=_CADEIA_B3_BRAPI_ANUAL,
        cadencia_dias=7,
        modulo="b3",
        timeout_passo_min=240,
    ),
)

POR_CHAVE = {a.chave: a for a in ALVOS}


def _instante(valor) -> datetime | None:
    if valor is None or valor == "":
        return None
    if isinstance(valor, datetime):
        dt = valor
    else:
        try:
            dt = datetime.fromisoformat(str(valor))
        except ValueError:
            # Data ilegível é indistinguível de nunca publicado, e a saída
            # segura das duas é a mesma: publicar. Silenciar aqui devolveria
            # "em dia" para um estado corrompido.
            return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def motivo_para_publicar(
    alvo: Alvo,
    registro: dict | None,
    agora: datetime,
    versao_corrente: str | None = None,
) -> str | None:
    """Devolve por que o alvo deve publicar agora, ou ``None`` se está em dia.

    O motivo é texto porque ele vai para o log e para a notificação: uma rotina
    que só diz "publiquei 4 alvos" não deixa auditar se publicou o que devia.
    """
    registro = registro or {}
    if registro.get("ultimo_status") == STATUS_ARTEFATO_PENDENTE:
        return "artefato não chegou à main"
    if registro.get("ultimo_status") not in (None, "ok"):
        return "última tentativa falhou"

    ultima = _instante(registro.get("ultima_publicacao"))
    if ultima is None:
        return "nunca publicado"

    if alvo.por_versao:
        if versao_corrente is None:
            return None
        anterior = registro.get("versao")
        if anterior != versao_corrente:
            return "versão mudou ({} para {})".format(
                anterior or "sem registro", versao_corrente
            )
        return None

    if agora - ultima < timedelta(0):
        # Registro no futuro: relógio mexido ou estado adulterado. Publicar é a
        # saída conservadora -- a alternativa é confiar num carimbo impossível.
        return "registro com data futura"

    dias = (agora.astimezone().date() - ultima.astimezone().date()).days
    if dias >= alvo.cadencia_dias:
        return "{}d de calendário desde a última (cadência {}d)".format(
            dias, alvo.cadencia_dias
        )
    return None


def alvos_devidos(
    estado: dict,
    agora: datetime,
    versoes: dict[str, str] | None = None,
    forcar: bool = False,
    apenas: tuple[str, ...] = (),
) -> list[tuple[Alvo, str]]:
    """Alvos a publicar agora, na ordem de ``ALVOS``, com o motivo de cada um."""
    versoes = versoes or {}
    selecao = [a for a in ALVOS if not apenas or a.chave in apenas]
    if forcar:
        return [(a, "forçado") for a in selecao]
    devidos = []
    for alvo in selecao:
        motivo = motivo_para_publicar(
            alvo, estado.get(alvo.chave), agora, versoes.get(alvo.chave)
        )
        if motivo:
            devidos.append((alvo, motivo))
    return devidos


def registrar_resultado(
    estado: dict,
    chave: str,
    ok: bool,
    agora: datetime,
    versao: str | None = None,
    *,
    artefato_pendente: bool = False,
) -> dict:
    """Estado novo após uma tentativa. Não muta o recebido.

    ``ultima_publicacao`` só avança quando deu certo: se a falha carimbasse a
    data, o alvo sairia da lista de devedores sem ter publicado -- que é
    exatamente como uma vitrine vence sem ninguém notar.

    ``artefato_pendente``: o publicador rodou, mas o artefato do alvo ainda não
    chegou à `origin/main`. Também não avança a data: em 13/11/2026 o
    `rag_corpus` foi marcado "ok" antes do push, o push não respondeu, e a
    execução seguinte o achou em dia. Quem confirma o envio grava "ok" depois.
    """
    novo = {k: dict(v) for k, v in estado.items()}
    registro = novo.setdefault(chave, {})
    if ok and artefato_pendente:
        registro["ultimo_status"] = STATUS_ARTEFATO_PENDENTE
    else:
        registro["ultimo_status"] = "ok" if ok else "erro"
    registro["ultima_tentativa"] = agora.isoformat()
    if ok and not artefato_pendente:
        registro["ultima_publicacao"] = agora.isoformat()
        if versao is not None:
            registro["versao"] = versao
    return novo
