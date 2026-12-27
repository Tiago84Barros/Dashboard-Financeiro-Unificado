"""Criação de Portfólio — Empresas Americanas: regra da tela, sem Streamlit.

Regra única para ``views/empresas_americanas.py::_tab_criacao_portfolio``
(Streamlit) e para a API web (``api/empresas_americanas_criacao.py``):

* a especificação dos controles (rótulo, faixa, opções, padrão);
* a conversão dos valores dos controles em ``USPortfolioCreationParams``;
* o estado do perfil de configuração (selo, alertas, evidências);
* a execução em duas passadas (baseline sem macro e resultado com macro), com
  o mesmo frame enriquecido pela renda sustentável nas duas;
* os textos e tabelas que a tela mostra a partir do resultado.

Nenhuma conta de carteira mora aqui: seleção, auditoria e pesos vêm de
``core.us_portfolio_creation.build_portfolio_creation``. Nada aqui grava:
``payload_carteira_padrao`` só monta o que o botão de salvar entrega ao
``core.us_portfolio_model``.
"""
from __future__ import annotations

import math
from collections.abc import Callable, Mapping
from typing import Any

import pandas as pd

from core.glossario import RANK_IC_CURTO, RANK_IC_ESCALA
from core.us_portfolio_creation import (
    USPortfolioCreationParams,
    build_portfolio_creation,
    params_to_dict,
)
from core.us_portfolio_presets import (
    PERSONALIZADO,
    PRESETS,
    RECOMENDADO,
    avaliar_configuracao,
    identificar_perfil,
)

# ---------------------------------------------------------------- opções ---

MARKET_CAPS = {
    "≥ US$ 300 mi": 300_000_000.0, "≥ US$ 1 bi": 1_000_000_000.0,
    "≥ US$ 2 bi": 2_000_000_000.0, "≥ US$ 5 bi": 5_000_000_000.0,
    "≥ US$ 10 bi": 10_000_000_000.0,
}
TURNOVER_FLOORS = {"Sem piso": 0.0, "≥ US$ 1 milhão": 1_000_000.0,
                   "≥ US$ 5 milhões": 5_000_000.0,
                   "≥ US$ 20 milhões": 20_000_000.0}
BENCHMARKS = ("S&P 500 (SPY)", "Russell 1000 (IWB)", "Nasdaq-100 (QQQ)",
              "Pesos iguais do universo")
# O primeiro item é o que o controle mostra sem perfil aplicado. Partes iguais
# vêm primeiro desde 27/12/2026 (motivo em core/us_portfolio_presets.py).
WEIGHTING_LABELS = {"equal": "Pesos iguais", "score": "Pontuação fundamentalista"}
MACRO_LABELS = {
    "fundamental": "Somente fundamentos",
    "moderate": "Contextual moderado (recomendado)",
    "scenario": "Cenário ampliado",
}
MACRO_PADRAO = "moderate"
MACRO_AJUDA = ("O cálculo é determinístico e usa o PostgreSQL do Docker local ou, sem ele, "
               "os insumos que o Docker publicou no repositório. "
               "Ausência de cobertura mantém o peso fundamental.")

# Retornos do solver são detalhe técnico; os demais avisos do motor são
# decisão sobre a carteira (teto ajustado, líder reprovado) e ficam na tela.
PREFIXOS_AVISO_SOLVER = ("Restrições incompatíveis", "Otimização indisponível",
                         "Projeção por score não convergiu")

# ------------------------------------------------------------- controles ---


def _opcoes(valores, rotulos: Mapping[str, str] | None = None) -> list[dict]:
    return [{"valor": v, "rotulo": (rotulos or {}).get(v, v)} for v in valores]


# Mesma ordem, faixas e padrões dos widgets do Streamlit. ``padrao`` é o
# default do widget; a primeira carga semeia por cima o perfil recomendado
# (``valores_iniciais``), como ``_semear_perfil_us_padrao``.
PARAMETROS: tuple[dict, ...] = (
    {"chave": "us_create_benchmark", "rotulo": "Benchmark de mercado", "tipo": "opcao",
     "opcoes": _opcoes(BENCHMARKS), "padrao": BENCHMARKS[0],
     "ajuda": "Referência para a avaliação posterior. O Treasury é tratado "
              "separadamente como custo de oportunidade."},
    {"chave": "us_create_treasury", "rotulo": "Treasury 3 meses a.a. (%) — premissa",
     "tipo": "numero", "min": 0.0, "max": 20.0, "passo": 0.25, "padrao": 4.25,
     "inteiro": False,
     "ajuda": "Equivalente econômico americano da taxa livre de risco. "
              "É uma premissa ajustável, não uma cotação em tempo real."},
    {"chave": "us_create_market_cap", "rotulo": "Tamanho mínimo (valor de mercado)",
     "tipo": "opcao", "opcoes": _opcoes(MARKET_CAPS), "padrao": "≥ US$ 1 bi",
     "ajuda": "Tamanho não é negociabilidade: ADR, spin-off recente e "
              "ação preferencial aparecem grandes e negociam pouco. O "
              "piso de volume é o campo ao lado."},
    {"chave": "us_create_capital", "rotulo": "Capital para simulação (USD)",
     "tipo": "numero", "min": 100.0, "max": None, "passo": 500.0, "padrao": 10_000.0,
     "inteiro": False, "ajuda": None},
    {"chave": "us_create_coverage", "rotulo": "Cobertura fundamentalista mínima (%)",
     "tipo": "numero", "min": 30, "max": 100, "passo": 5, "padrao": 50,
     "inteiro": True, "ajuda": None},
    {"chave": "us_create_years", "rotulo": "Histórico SEC/GAAP mínimo",
     "tipo": "numero", "min": 3, "max": 20, "passo": 1, "padrao": 5,
     "inteiro": True, "ajuda": None},
    {"chave": "us_create_group", "rotulo": "Mín. empresas por indústria",
     "tipo": "numero", "min": 2, "max": 30, "passo": 1, "padrao": 4,
     "inteiro": True, "ajuda": None},
    {"chave": "us_create_topn", "rotulo": "Número de ativos",
     "tipo": "numero", "min": 10, "max": 80, "passo": 5, "padrao": 30,
     "inteiro": True, "ajuda": None},
    {"chave": "us_create_max_weight", "rotulo": "Peso máximo por ativo (%)",
     "tipo": "numero", "min": 2, "max": 20, "passo": 1, "padrao": 8,
     "inteiro": True, "ajuda": None},
    {"chave": "us_create_max_industry", "rotulo": "Peso máximo por indústria (%)",
     "tipo": "numero", "min": 5, "max": 40, "passo": 1, "padrao": 15,
     "inteiro": True, "ajuda": None},
    {"chave": "us_create_max_sector", "rotulo": "Peso máximo por setor (%)",
     "tipo": "numero", "min": 10, "max": 50, "passo": 1, "padrao": 25,
     "inteiro": True, "ajuda": None},
    {"chave": "us_create_weighting", "rotulo": "Ponderação", "tipo": "opcao",
     "opcoes": _opcoes(WEIGHTING_LABELS, WEIGHTING_LABELS), "padrao": "equal",
     "ajuda": None},
    {"chave": "us_create_entry_score", "rotulo": "Score de entrada mínimo",
     "tipo": "numero", "min": 30, "max": 80, "passo": 1, "padrao": 55,
     "inteiro": True, "ajuda": None},
    {"chave": "us_create_edge", "rotulo": "Vantagem mín. vs universo (pontos)",
     "tipo": "numero", "min": 0.0, "max": 25.0, "passo": 0.5, "padrao": 2.0,
     "inteiro": False, "ajuda": None},
    {"chave": "us_create_leaders", "rotulo": "Líderes por indústria",
     "tipo": "numero", "min": 1, "max": 5, "passo": 1, "padrao": 2,
     "inteiro": True, "ajuda": None},
    {"chave": "us_create_monthly", "rotulo": "Aporte mensal (USD)",
     "tipo": "numero", "min": 0.0, "max": None, "passo": 100.0, "padrao": 500.0,
     "inteiro": False, "ajuda": None},
    {"chave": "us_create_turnover", "rotulo": "Negociabilidade mínima (volume/dia)",
     "tipo": "opcao", "opcoes": _opcoes(TURNOVER_FLOORS), "padrao": "≥ US$ 1 milhão",
     "ajuda": "Mediana de preço × volume dos últimos 180 pregões. Com "
              "piso ligado, quem não tem série medida NÃO entra: comprar "
              "papel cuja negociabilidade nunca foi medida é assumir "
              "risco não verificado. 'Sem piso' é modo exploratório e "
              "admite ativo com liquidez não validada."},
    {"chave": "us_create_quality_floor",
     "rotulo": "Piso absoluto de qualidade (reprova as marcadas como 'Excluída')",
     "tipo": "booleano", "padrao": True,
     "ajuda": "Usa o veredito de qualidade contábil calculado em código — Altman em "
              "aflição somado a outro alerta, margem líquida e FCF "
              "negativos, dívida/EBITDA elevada. Quem é reprovado cede a "
              "vaga ao próximo da MESMA indústria, para que exigir "
              "qualidade não custe diversificação."},
    {"chave": "us_create_resilience",
     "rotulo": "Exigir resiliência (ROIC/ROE/FCF yield acima do Treasury)",
     "tipo": "booleano", "padrao": False,
     "ajuda": "Usa ROIC nas empresas operacionais e ROE em financeiras. "
              "REITs não entram no universo (só ações)."},
    {"chave": "us_create_resilience_spread",
     "rotulo": "Spread mínimo sobre o Treasury (p.p.)", "tipo": "numero",
     "min": -10.0, "max": 30.0, "passo": 0.5, "padrao": 0.0, "inteiro": False,
     "ajuda": None, "depende_de": "us_create_resilience"},
    {"chave": "us_create_require_history",
     "rotulo": "Exigir validação histórica ponto-no-tempo por indústria",
     "tipo": "booleano", "padrao": False, "exige_historico": True,
     "ajuda": "Disponível somente no ambiente com score_vintages e preços "
              "históricos. A vitrine publicada não inventa esse histórico."},
    {"chave": "us_create_macro_mode", "rotulo": "Uso da camada macro nos pesos",
     "tipo": "opcao", "opcoes": _opcoes(MACRO_LABELS, MACRO_LABELS),
     "padrao": MACRO_PADRAO, "ajuda": MACRO_AJUDA},
)
_POR_CHAVE = {p["chave"]: p for p in PARAMETROS}

LEGENDA_PARAMETROS = ("Já preenchidos pelo perfil acima. Alterar aqui é opcional — o app "
                      "avisa quando a mudança tem custo medido.")
LEGENDA_TETOS = ("Quando os tetos não comportarem 100%, a composição mostrará "
                 "o capital não alocado e os ativos selecionados dentro dos limites.")


def valores_iniciais() -> dict[str, Any]:
    """Defaults dos controles com o perfil recomendado semeado por cima."""
    valores = {p["chave"]: p["padrao"] for p in PARAMETROS}
    valores.update(PRESETS[RECOMENDADO].valores)
    return valores


def _como_bool(bruto: object) -> bool:
    if isinstance(bruto, bool):
        return bruto
    texto = str(bruto).strip().lower()
    if texto in ("1", "true", "sim", "on"):
        return True
    if texto in ("0", "false", "nao", "não", "off", ""):
        return False
    raise ValueError(f"valor lógico inválido: {bruto!r}")


def normalizar_valores(brutos: Mapping[str, object] | None) -> dict[str, Any]:
    """Valores dos controles validados contra a especificação.

    Parte de ``valores_iniciais`` e sobrepõe o que veio. Chave desconhecida,
    opção fora da lista ou número fora da faixa do widget levantam
    ``ValueError`` — a API não aceita o que a tela não permitiria escolher.
    """
    valores = valores_iniciais()
    for chave, bruto in (brutos or {}).items():
        spec = _POR_CHAVE.get(chave)
        if spec is None:
            raise ValueError(f"controle desconhecido: {chave}")
        if bruto is None:
            continue
        if spec["tipo"] == "opcao":
            permitidas = [o["valor"] for o in spec["opcoes"]]
            if bruto not in permitidas:
                raise ValueError(f"{chave}: opção inválida")
            valores[chave] = bruto
        elif spec["tipo"] == "booleano":
            valores[chave] = _como_bool(bruto)
        else:
            try:
                numero = float(bruto)  # type: ignore[arg-type]
            except (TypeError, ValueError):
                raise ValueError(f"{chave}: número inválido") from None
            if not math.isfinite(numero):
                raise ValueError(f"{chave}: número inválido")
            if spec["min"] is not None and numero < spec["min"]:
                raise ValueError(f"{chave}: abaixo de {spec['min']}")
            if spec["max"] is not None and numero > spec["max"]:
                raise ValueError(f"{chave}: acima de {spec['max']}")
            if spec["inteiro"]:
                if numero != int(numero):
                    raise ValueError(f"{chave}: precisa ser inteiro")
                valores[chave] = int(numero)
            else:
                valores[chave] = numero
    return valores


def params_de_valores(valores: Mapping[str, Any]) -> USPortfolioCreationParams:
    """Os parâmetros da criação a partir dos valores dos controles.

    ``adaptive_caps`` é sempre falso: quando os tetos não comportam 100%, a
    composição mostra o capital não alocado. Validação histórica pedida sem
    painel não é mascarada aqui: o motor devolve
    ``history_required_unavailable`` e a tela diz isso."""
    return USPortfolioCreationParams(
        min_daily_turnover_usd=TURNOVER_FLOORS[valores["us_create_turnover"]],
        apply_quality_floor=bool(valores["us_create_quality_floor"]),
        benchmark=valores["us_create_benchmark"],
        risk_free_rate=float(valores["us_create_treasury"]) / 100,
        capital_usd=float(valores["us_create_capital"]),
        monthly_contribution_usd=float(valores["us_create_monthly"]),
        top_n=int(valores["us_create_topn"]),
        leaders_per_industry=int(valores["us_create_leaders"]),
        min_market_cap=MARKET_CAPS[valores["us_create_market_cap"]],
        min_coverage=float(valores["us_create_coverage"]),
        min_years=int(valores["us_create_years"]),
        min_companies_per_industry=int(valores["us_create_group"]),
        min_entry_score=float(valores["us_create_entry_score"]),
        min_score_edge=float(valores["us_create_edge"]),
        require_resilience=bool(valores["us_create_resilience"]),
        min_resilience_spread_pp=float(valores["us_create_resilience_spread"]),
        max_weight=float(valores["us_create_max_weight"]) / 100,
        max_industry_weight=float(valores["us_create_max_industry"]) / 100,
        max_sector_weight=float(valores["us_create_max_sector"]) / 100,
        weighting=valores["us_create_weighting"],
        adaptive_caps=False,
        require_historical_signal=bool(valores["us_create_require_history"]),
    )


def assinatura(params: USPortfolioCreationParams, macro_mode: str) -> dict:
    """O que identifica uma execução: parâmetros e modo macro."""
    return {**params_to_dict(params), "macro_mode": macro_mode}


# ---------------------------------------------------------------- perfil ---

TITULO_PERFIL = "Perfil de configuração"
AJUDA_PERFIL = ("Combinações cujo efeito foi MEDIDO no universo americano real. "
                "Aplicar sobrescreve os parâmetros; depois disso ajuste o que "
                "quiser — o app avisa se a alteração tiver custo conhecido.")
TITULO_EVIDENCIAS = "Por que estes valores (evidência medida)"
TEXTO_PERSONALIZADO = ("Os controles não correspondem a nenhum perfil medido. Para voltar "
                       f"ao padrão, escolha “{RECOMENDADO}” e clique em Aplicar perfil.")


def chaves_de_perfil() -> list[str]:
    chaves: list[str] = []
    for preset in PRESETS.values():
        for chave in preset.valores:
            if chave not in chaves:
                chaves.append(chave)
    return chaves


def estado_perfil(valores: Mapping[str, Any]) -> dict[str, Any]:
    """Selo, tom e alertas do estado ATUAL dos controles."""
    atual = {chave: valores.get(chave) for chave in chaves_de_perfil()}
    ativo = identificar_perfil(atual)
    alertas = avaliar_configuracao(atual)
    tom = ("positivo" if ativo != PERSONALIZADO and not alertas
           else "alerta" if alertas else "info")
    return {"ativo": ativo, "selo": ativo if ativo != PERSONALIZADO else "Personalizada",
            "tom": tom, "alertas": alertas,
            "personalizado": TEXTO_PERSONALIZADO if ativo == PERSONALIZADO else None}


def perfis() -> list[dict[str, Any]]:
    """Os perfis medidos, com valores, evidências e ressalva."""
    return [{"nome": nome, "resumo": p.resumo, "valores": dict(p.valores),
             "evidencias": list(p.evidencias), "ressalva": p.ressalva or None}
            for nome, p in PRESETS.items()]


# -------------------------------------------------------------- execução ---


def rodar_criacao(
    portfolio_scored: pd.DataFrame,
    params: USPortfolioCreationParams,
    score_panel: pd.DataFrame | None,
    *,
    macro_mode: str,
    avaliador: Callable | None,
    fonte_macro: Callable[[], Any],
    carregar_snapshot: Callable[..., Any],
    descrever_fonte: Callable[[Any], str | None],
    erros_snapshot: tuple[type[BaseException], ...] = (ValueError,),
) -> dict[str, Any]:
    """As duas passadas da criação, sobre o MESMO frame enriquecido.

    A primeira (sem macro) dá as empresas cujo impacto macro se consulta; a
    segunda aplica esse impacto no modo pedido. Sem fonte macro ou sem
    carteira base, ou se a leitura falhar com um dos ``erros_snapshot``, a
    segunda passada roda com impactos vazios e ``macro_snapshot`` é ``None``.
    """
    baseline = build_portfolio_creation(
        portfolio_scored, params, score_panel, avaliador=avaliador)
    snapshot = None
    holdings_base = baseline.get("holdings", pd.DataFrame())
    fonte = fonte_macro()
    if fonte is not None and not holdings_base.empty:
        try:
            snapshot = carregar_snapshot(
                fonte, asset_class="us",
                assets=dict(zip(holdings_base["symbol"].astype(str),
                                holdings_base["sector_group"].astype(str))))
        except erros_snapshot:
            snapshot = None
    result = build_portfolio_creation(
        portfolio_scored, params, score_panel,
        macro_impacts=(snapshot.impacts if snapshot else {}),
        macro_mode=macro_mode, avaliador=avaliador)
    result["macro_snapshot"] = snapshot
    result["macro_fonte"] = descrever_fonte(fonte)
    return result


# ---------------------------------------------------------------- textos ---

INTRO = ("Aplica a metodologia de seleção ao universo americano inteiro, "
         "audita as indústrias, seleciona seus líderes e monta uma carteira "
         "multissetorial. A carteira segue para Avaliação de Portfólio.")
DUAS_ETAPAS = ("A aplicação americana é feita em duas etapas para comportar milhares de "
               "empresas: filtro institucional vetorizado e revisão apenas dos líderes por "
               "indústria.")
UNIVERSO_ACOES = ("O universo é de **ações**: REITs, fundos, SPACs, preferenciais "
                  "e units ficam de fora, e financeiras usam pesos setoriais próprios.")
SEM_DADOS = "Sem dados locais para montar a carteira."
SEM_EXECUCAO = "Configure os parâmetros acima e clique **🚀 Rodar Criação de Portfólio**."
PARAMETROS_ALTERADOS = (
    "Os parâmetros foram alterados depois da última execução. Os resultados "
    "abaixo ainda correspondem à configuração anterior; rode novamente para atualizar.")
VALIDACAO_SEM_PIT = ("A validação histórica foi exigida, mas o painel PIT não está "
                     "disponível.")
RANK_IC_AJUDA = RANK_IC_CURTO
RANK_IC_LEGENDA = "Rank‑IC: " + RANK_IC_ESCALA
ROTULOS_DISPERSAO = {"coverage": "Cobertura fundamentalista (%)",
                     "entry_score": "Score de entrada", "sector_group": "Setor",
                     "weight": "Peso"}
TITULOS = {
    "composicao": "Composição de Entrada — Mercado Americano",
    "filtros": "🩺 Qualidade, saneamento e filtros do universo",
    "auditoria": "Auditoria por Indústria",
    "selecionadas": "Empresas Selecionadas",
    "piso": "⛔ Empresas barradas pelo piso de qualidade",
    "travessia": "Travessia de Recessão",
    "resumo": "Resumo do Portfólio",
    "dispersao": "Relação entre Score e Cobertura",
    "validacao": "🧪 Validação histórica e benchmarks",
    "metodologia": "📚 Metodologia e equivalências B3 × Estados Unidos",
}
SEM_SCORE = "Sem empresas com pontuação elegível."
VALIDACAO_INDISPONIVEL = "A validação histórica exigida não está disponível no momento."
MACRO_INDISPONIVEL = ("Camada macro indisponível nesta execução (sem Docker local e sem arquivo "
                      "publicado recente); a composição mantém os pesos fundamentalistas.")
MACRO_CONTEXTO = "Impactos macro são contexto histórico, não previsão de retorno."
TRATAMENTO_SETORIAL = (
    "**Tratamento setorial:** empresas operacionais usam ROIC e financeiras "
    "usam ROE. O universo é de ações — REIT, fundo, SPAC, preferencial, "
    "warrant e unit são excluídos, porque não se comparam a uma companhia "
    "operacional no mesmo ranking. Múltiplos e fundamentos seguem SEC/US GAAP.")
AUDITORIA_DETALHE = (
    "A aprovação atual combina tamanho de amostra, score dos líderes, "
    "vantagem relativa e resiliência opcional. Rank‑IC aparece somente "
    "quando existe histórico ponto-no-tempo — cujo universo inclui as "
    "empresas que saíram da bolsa, nas safras em que estavam vivas.")
SEM_CARTEIRA = ("Nenhuma carteira viável foi formada com os critérios atuais. "
                "Revise o score mínimo, a amostra por indústria ou os limites de peso.")
LEGENDA_SELECIONADAS = ("Somente líderes de indústrias aprovadas. Os pesos são projetados em "
                        "conjunto para respeitar concentração por ativo, indústria e setor.")
PISO_LEGENDA = (
    "Eram as melhores da indústria pelo score, mas o veredito de "
    "qualidade contábil as marcou como 'Excluída'. Quando existe candidato "
    "aprovado na MESMA indústria, ele herda a vaga; quando não "
    "existe, a vaga fica vazia — declarar é melhor que rebaixar em "
    "silêncio para o segundo pior.")
PISO_AFROUXADO = (
    "Guarda de viabilidade acionada: nenhum candidato destas "
    "indústrias passou no piso, e a exclusão vinha só da SOMA "
    "de sinais que o motor declara insuficientes sozinhos. O "
    "líder foi readmitido para a indústria não sumir da "
    "carteira — a reprovação segue registrada acima.")
PISO_PRESERVADA = (
    "O piso de qualidade reprovaria TODAS as indústrias "
    "aprovadas. A carteira foi remontada sem ele para não sair "
    "vazia: nenhum nome abaixo passou no piso, e a leitura "
    "desta carteira exige ler os motivos acima antes.")
PAINEL_DISPONIVEL = (
    "O painel PIT está disponível. A auditoria acima exibe o Rank‑IC "
    "por indústria, sem usar demonstrações publicadas após a data-base.")
SEM_SIMULACAO = "Nenhum retorno histórico foi simulado, por integridade metodológica. "
ANALISE_INDISPONIVEL = "Esta análise não está disponível no momento."
LIQUIDEZ_AJUDA_COM_PISO = "Sem série de volume — barradas pelo piso de negociabilidade."
LIQUIDEZ_AJUDA_SEM_PISO = ("Sem série de volume — no modo exploratório (sem piso) elas "
                           "permanecem no universo com a liquidez NÃO validada.")
METODOLOGIA = """
**Elementos preservados da B3**

- aplicação da metodologia em escala, sobre todas as indústrias de uma vez;
- filtros de universo, auditoria dos grupos, seleção de líderes e carteira multissetorial;
- score de entrada, controles de concentração, aporte mensal, gráficos e envio para avaliação;
- separação entre evidência atual e validação histórica ponto-no-tempo.

**Adaptações para os Estados Unidos**

- Tesouro Selic → Treasury de 3 meses como custo de oportunidade;
- Ibovespa/mercado brasileiro → S&P 500, Russell 1000, Nasdaq‑100 ou pesos iguais;
- segmentos B3 → indústrias SEC/SIC consolidadas em setores americanos;
- liquidez em reais → valor de mercado em dólares;
- DRE societária brasileira → demonstrações anuais SEC/US GAAP;
- ROIC único → ROIC para operacionais e ROE para financeiras (REIT não entra no universo);
- seleção pequena → pré-filtro vetorizado e revisão apenas dos líderes por indústria;
- limite por setor → limites simultâneos por ativo, indústria e setor, com cap adaptativo auditável.

O score não incorpora opinião política nem previsão macro como fato. Fed, inflação,
PIB e emprego entram como cenário explícito na avaliação posterior da carteira.
        """


def motivo_sem_painel(painel) -> str:
    """Por que o painel PIT veio vazio, como a camada de leitura registrou."""
    try:
        motivo = (painel.attrs or {}).get("motivo")
    except AttributeError:
        motivo = None
    return str(motivo) + "." if motivo else "causa não registrada pela camada de leitura."


def separar_avisos(warnings) -> tuple[list[str], list[str]]:
    """(avisos da carteira, detalhes de solver)."""
    avisos: list[str] = []
    detalhes: list[str] = []
    for warning in warnings or []:
        texto = str(warning)
        (detalhes if texto.startswith(PREFIXOS_AVISO_SOLVER) else avisos).append(texto)
    return avisos, detalhes


def texto_macro_fonte(result: Mapping[str, Any]) -> str | None:
    snapshot = result.get("macro_snapshot")
    if snapshot is None:
        return None
    macro_info = result.get("macro") or {}
    return (f"{result.get('macro_fonte') or 'Macro'} · corte {snapshot.as_of:%d/%m/%Y %H:%M UTC} · "
            f"cobertura {macro_info.get('coverage', 0):.0%} · "
            f"turnover atribuído ao macro {macro_info.get('turnover', 0):.1%}.")


def contagem_status(audit: pd.DataFrame | None) -> dict[str, int]:
    if audit is None or audit.empty:
        return {"Aprovada": 0, "Observação": 0, "Excluída": 0}
    return {s: int(audit["status"].eq(s).sum()) for s in ("Aprovada", "Observação", "Excluída")}


def _milhar(n: object) -> str:
    return f"{int(n or 0):,}".replace(",", ".")


def kpis_composicao(result: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Os cinco cartões de "Composição de Entrada — Mercado Americano"."""
    status = contagem_status(result.get("industry_audit"))
    nao_verificadas = len(result.get("liquidity_unverified") or [])
    piso = float(result.get("liquidity_floor_usd") or 0.0)
    return [
        {"id": "elegiveis", "rotulo": "Empresas elegíveis",
         "valor": _milhar(result.get("eligible_count", 0)), "ajuda": None},
        {"id": "aprovadas", "rotulo": "Indústrias aprovadas",
         "valor": str(status["Aprovada"]), "ajuda": None},
        {"id": "observacao", "rotulo": "Em observação",
         "valor": str(status["Observação"]), "ajuda": None},
        {"id": "excluidas", "rotulo": "Indústrias excluídas",
         "valor": str(status["Excluída"]), "ajuda": None},
        {"id": "liquidez", "rotulo": "Liquidez não verificada",
         "valor": str(nao_verificadas), "alerta": bool(nao_verificadas),
         "ajuda": LIQUIDEZ_AJUDA_COM_PISO if piso > 0 else LIQUIDEZ_AJUDA_SEM_PISO},
    ]


def resumo_filtros(result: Mapping[str, Any]) -> dict[str, Any] | None:
    """Legenda e linhas de "Qualidade, saneamento e filtros do universo"."""
    exclusions = result.get("exclusions")
    if exclusions is None or exclusions.empty:
        return None
    filtered = int(exclusions["count"].sum())
    return {
        "legenda": (f"Universo inicial: {result.get('universe_count', 0):,} · "
                    f"removidas sequencialmente: {filtered:,} · "
                    f"elegíveis: {result.get('eligible_count', 0):,}"),
        "linhas": [{"criterio": str(r["label"]), "removidas": int(r["count"])}
                   for r in exclusions.to_dict("records")],
    }


def _arred(valor: object, casas: int) -> float | None:
    try:
        n = float(valor)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return round(n, casas) if math.isfinite(n) else None


def tabela_auditoria(audit: pd.DataFrame | None,
                     traduzir: Callable[[object], str]) -> list[dict[str, Any]]:
    """As linhas de "Auditoria por Indústria", com o arredondamento da tela."""
    if audit is None or audit.empty:
        return []
    linhas = []
    for r in audit.to_dict("records"):
        linhas.append({
            "industria": traduzir(r.get("industry_group")),
            "setor": r.get("sector_group"),
            "status": r.get("status"),
            "empresas": r.get("company_count"),
            "lideres": r.get("leaders"),
            "score_lideres": _arred(r.get("avg_entry_score"), 1),
            "vantagem": _arred(r.get("score_edge"), 1),
            "cobertura": _arred(r.get("avg_coverage"), 0),
            "spread": _arred(r.get("resilience_spread_pp"), 1),
            "rank_ic": _arred(r.get("rank_ic"), 3),
            "motivo": r.get("reason"),
        })
    return linhas


def giro_texto(giro: object) -> str:
    """Giro diário do card da empresa: "—", "US$ x,x mi" ou "US$ x mil"."""
    try:
        g = float(giro)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return "—"
    if not math.isfinite(g):
        return "—"
    return f"US$ {g / 1e6:,.1f} mi" if g >= 1e6 else f"US$ {g / 1e3:,.0f} mil"


def card_empresa(row: Mapping[str, Any], traduzir: Callable[[object], str]) -> dict[str, Any]:
    """Os campos do card de uma empresa selecionada, já formatados."""
    impacto = row.get("macro_impact")
    try:
        impacto_f = float(impacto)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        impacto_f = float("nan")
    setor = row.get("sector_group")
    if setor is None or (isinstance(setor, float) and math.isnan(setor)):
        setor = "Não classificado"
    return {
        "symbol": str(row.get("symbol")),
        "nome": str(row.get("name", row.get("symbol"))),
        "setor": str(setor),
        "industria": traduzir(row.get("industry_group")),
        "peso": f"{float(row.get('weight') or 0):.1%}",
        "score": f"{float(row.get('entry_score') or 0):.1f}",
        "capital": f"US$ {float(row.get('allocation_usd') or 0):,.0f}",
        "impacto_macro": (f"{impacto_f:+.1f}/100" if math.isfinite(impacto_f)
                          else "sem cobertura"),
        "giro": giro_texto(row.get("giro_diario_usd")),
    }


def log_do_piso(floor_log: Mapping[str, Any] | None) -> dict[str, Any] | None:
    """O bloco "Empresas barradas pelo piso de qualidade", ou None se vazio."""
    log = floor_log or {}
    if not any(log.get(k) for k in
               ("reprovados", "afrouxado_por_viabilidade", "carteira_preservada")):
        return None
    sem = log.get("sem_substituto") or []
    vazias = ", ".join(f"{d['symbol']} ({d['grupo']})" for d in sem[:12])
    return {
        "legenda": PISO_LEGENDA,
        "reprovados": [{"ticker": d.get("symbol"), "industria": d.get("grupo"),
                        "motivo": d.get("motivo")} for d in log.get("reprovados") or []],
        "substituicoes": [{"entrou": d.get("entra"), "saiu": d.get("sai"),
                           "industria": d.get("grupo")}
                          for d in log.get("substituicoes") or []],
        "sem_substituto": (f"Sem substituto aprovado na indústria: {vazias}."
                           if sem else None),
        "afrouxado": ({"texto": PISO_AFROUXADO,
                       "linhas": [{"ticker": d.get("symbol"), "industria": d.get("grupo"),
                                   "motivo": d.get("motivo"), "cessao": d.get("cessao")}
                                  for d in log["afrouxado_por_viabilidade"]]}
                      if log.get("afrouxado_por_viabilidade") else None),
        "preservada": PISO_PRESERVADA if log.get("carteira_preservada") else None,
    }


def kpis_resumo(metrics: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Os oito cartões de "Resumo do Portfólio"."""
    m = metrics or {}
    return [
        {"id": "ativos", "rotulo": "Ativos", "valor": str(m.get("assets", 0)),
         "detalhe": f"{m.get('effective_assets', 0):.1f} efetivos"},
        {"id": "score", "rotulo": "Score de entrada",
         "valor": f"{m.get('entry_score', 0):.1f}/100", "detalhe": None},
        {"id": "maior", "rotulo": "Maior posição",
         "valor": f"{m.get('max_weight', 0):.1%}", "detalhe": None},
        {"id": "capital", "rotulo": "Capital simulado",
         "valor": f"US$ {m.get('capital_usd', 0):,.2f}", "detalhe": None},
        {"id": "setores", "rotulo": "Setores", "valor": str(m.get("sectors", 0)),
         "detalhe": None},
        {"id": "industrias", "rotulo": "Indústrias", "valor": str(m.get("industries", 0)),
         "detalhe": None},
        {"id": "cobertura", "rotulo": "Cobertura média",
         "valor": f"{m.get('coverage', 0):.1f}%", "detalhe": None},
        {"id": "benchmark", "rotulo": "Benchmark", "valor": str(m.get("benchmark", "—")),
         "detalhe": None},
    ]


# ------------------------------------------------- salvar carteira padrão ---

SALVAR_BOTAO = "💾 Salvar como carteira padrão"
SALVAR_AJUDA = ("Grava no banco. É a carteira que o Dashboard Geral, o "
                "Portfólio Global e a Avaliação de Portfólio usam.")
SALVAR_SUCESSO = ("Carteira padrão americana salva — aparece no Dashboard "
                  "Geral, no Portfólio Global e na Avaliação de "
                  "Portfólio. ID: {id}")
SALVAR_FALHA = "Não foi possível salvar a carteira padrão."


def payload_carteira_padrao(result: Mapping[str, Any], *,
                            hoje: pd.Timestamp | None = None) -> dict[str, Any]:
    """O que ``save_us_portfolio_model`` grava a partir do resultado da criação.

    Regra única do botão **💾 Salvar como carteira padrão**, no Streamlit e na
    API web: os itens são as posições montadas; ``params`` leva os controles,
    o contexto macro e o log do portão da Inteligência dos Ativos; ``metrics``
    leva o giro macro. Função pura: quem grava é quem chama."""
    from core.inteligencia_ativos import veredito

    holdings = result.get("holdings")
    macro_info = result.get("macro") or {}
    snapshot = result.get("macro_snapshot")
    metrics = result.get("metrics") or {}
    ano = (hoje if hoje is not None else pd.Timestamp.today()).year
    return {
        "items": [] if holdings is None else holdings.to_dict("records"),
        "params": {
            **(result.get("params") or {}),
            "macro_mode": macro_info.get("mode"),
            "macro_snapshot": snapshot.to_payload() if snapshot else None,
            "macro_as_of": snapshot.as_of.isoformat() if snapshot else None,
            "macro_coverage": macro_info.get("coverage"),
            **veredito.log_para_payload(result.get("inteligencia_log")),
        },
        "metrics": {**metrics, "macro_turnover": macro_info.get("turnover")},
        "name": f"Portfolio EUA Modelo {ano}",
    }


def texto_info(n_ativos: int, metrics: Mapping[str, Any]) -> str:
    m = metrics or {}
    return (f"{n_ativos} ativos · aporte mensal simulado de "
            f"US$ {m.get('monthly_contribution_usd', 0):,.2f} · "
            f"Treasury de referência {m.get('risk_free_rate', 0):.2%}.")


def dados_alocacao(holdings: pd.DataFrame | None) -> dict[str, list[dict]] | None:
    """Fatias por ativo e por setor, com o "Não alocado" quando sobra capital.

    Mesma regra dos gráficos de ``_render_graficos_alocacao_us``: setor vazio
    vira "Não classificado"; sobra acima de 0,1% entra como "Não alocado"."""
    if holdings is None or holdings.empty or not {"symbol", "weight"} <= set(holdings.columns):
        return None
    base = holdings.copy()
    if "sector_group" not in base.columns:
        base["sector_group"] = "Não classificado"
    base["sector_group"] = base["sector_group"].fillna("Não classificado")
    sobra = 1.0 - float(base["weight"].sum())
    if sobra > 1e-3:
        base = pd.concat([base, pd.DataFrame([{
            "symbol": "Não alocado", "sector_group": "Não alocado", "weight": sobra}])],
            ignore_index=True)
    ativos = [{"nome": str(r["symbol"]), "valor": float(r["weight"])}
              for r in base[["symbol", "weight"]].to_dict("records")]
    setores = (base.groupby("sector_group", as_index=False)["weight"].sum()
               .sort_values("weight"))
    return {"ativos": ativos,
            "setores": [{"nome": str(r["sector_group"]), "valor": float(r["weight"])}
                        for r in setores.to_dict("records")]}


def pontos_dispersao(holdings: pd.DataFrame | None) -> list[dict[str, Any]]:
    """Os pontos de "Relação entre Score e Cobertura": cobertura × score de
    entrada por empresa, com setor e peso (cor e tamanho no gráfico)."""
    if holdings is None or holdings.empty:
        return []
    pontos = []
    for r in holdings.to_dict("records"):
        x = _arred(r.get("coverage"), 4)
        y = _arred(r.get("entry_score"), 4)
        if x is None or y is None:
            continue
        setor = r.get("sector_group")
        if setor is None or (isinstance(setor, float) and math.isnan(setor)):
            setor = "Não classificado"
        pontos.append({"x": x, "y": y, "nome": str(r.get("symbol")),
                       "setor": str(setor), "peso": _arred(r.get("weight"), 6) or 0.0})
    return pontos


# ------------------------------------------------------ travessia de recessão ---

TITULO_CICLO = "Travessia de recessão — medida, não inferida do setor"
# (chave da linha, cabeçalho na tela, mostrada como "x,x%").
COLUNAS_CICLO = (
    ("ticker", "Ticker", False),
    ("veredito", "Veredito", False),
    ("razao", "Razão de margem", False),
    ("margem_normal", "Margem normal", True),
    ("margem_crise", "Margem na crise", True),
    ("crises", "Crises medidas", False),
)
CICLO_INDISPONIVEL = "Esta análise não está disponível no momento."
CICLO_SEM_SERIE = ("Sem série anual suficiente neste recorte para medir margem de "
                   "crise. No app publicado, exige vitrine republicada.")
CICLO_ORDEM = ("Ordenado da pior para a melhor travessia. Razão abaixo de 0,40 "
               "é frágil; a partir de 0,80, resiliente.")
TITULO_ESTILOS = "🚀 Momento e pesquisa e desenvolvimento das escolhidas"
ESTILOS_LEGENDA = (
    "Momento: retorno total de 12 meses, até 1 mês antes do último pregão. P&D: "
    "despesa com pesquisa e desenvolvimento do último exercício, dividida pelo "
    "valor de mercado. As notas são o percentil no universo elegível (posição "
    "da empresa entre as demais, de 0 a 100). Campo vazio vale 50, neutro, na "
    "nota de entrada. Isso acontece quando a empresa não declara P&D ou não "
    "tem 12 meses de preço. Nos EUA, de 1927 a 2025, o terço com mais momento "
    "rendeu 4,1% ao ano acima do mercado. O terço com mais P&D rendeu 3,7% ao "
    "ano acima do mercado (base acadêmica sem viés de sobrevivência, antes de custos).")
# Colunas de estilo: chave no frame → rótulo na tela, e se a tela mostra em %.
COLUNAS_ESTILOS = (("symbol", "Ticker", False), ("name", "Nome", False),
                   ("momento_12_1", "Momento 12m (%)", True),
                   ("score_momentum", "Nota momento", False),
                   ("pd_valor_mercado", "P&D / valor de mercado (%)", True),
                   ("score_pd", "Nota P&D", False))


def _num(valor: object) -> float | None:
    v = pd.to_numeric(valor, errors="coerce")
    return None if pd.isna(v) else float(v)


def resiliencia_do_frame(frame: pd.DataFrame | None) -> dict:
    """Vereditos de travessia de recessão a partir das colunas do cross-section."""
    from core.us_cycle_evidence import montar

    exigidas = ("crise_razao", "crise_anos_2008", "crise_anos_covid")
    if frame is None or frame.empty or not all(c in frame.columns for c in exigidas):
        return {}
    bruto = {}
    for _, linha in frame.iterrows():
        razao = pd.to_numeric(linha.get("crise_razao"), errors="coerce")
        if pd.isna(razao):
            continue
        bruto[str(linha.get("symbol", "")).upper()] = {
            "razao": float(razao),
            "margem_normal": pd.to_numeric(linha.get("crise_margem_normal"),
                                           errors="coerce"),
            "margem_crise": pd.to_numeric(linha.get("crise_margem_crise"),
                                          errors="coerce"),
            "anos_2008": pd.to_numeric(linha.get("crise_anos_2008"), errors="coerce"),
            "anos_covid": pd.to_numeric(linha.get("crise_anos_covid"), errors="coerce"),
        }
    return montar(bruto)


def rotulos_classe() -> dict[str, str]:
    from core.us_cycle_evidence import FRAGIL, INTERMEDIARIO, RESILIENTE
    return {RESILIENTE: "Resilientes", INTERMEDIARIO: "Intermediárias",
            FRAGIL: "Frágeis"}


def legenda_ciclo(cob: Mapping[str, int]) -> str:
    return (
        f"Só a crise de 2008-09 sustenta veredito: foi recessão de demanda. "
        f"{cob['so_covid']} empresa(s) deste recorte só alcançam 2020 — choque de "
        "oferta, curto e com estímulo fiscal — e ficam **sem veredito** em vez de "
        "receberem um número frágil. A razão é margem operacional na crise "
        "dividida pela margem em anos normais."
    )


def dados_ciclo(holdings: pd.DataFrame | None) -> dict[str, Any] | None:
    """"Travessia de recessão": cartões, legenda e tabela (até 50 linhas, da
    pior para a melhor razão). ``None`` sem carteira; ``medido=False`` quando o
    recorte não traz série anual (a tela declara em vez de sumir)."""
    from core.us_cycle_evidence import FRAGIL, INTERMEDIARIO, RESILIENTE, cobertura

    if holdings is None or holdings.empty:
        return None
    medidas = resiliencia_do_frame(holdings)
    if not medidas:
        return {"medido": False, "cards": [], "legenda": CICLO_INDISPONIVEL,
                "linhas": [], "ordem": None}
    cob = cobertura(medidas)
    rotulos = rotulos_classe()
    contagem = {k: 0 for k in rotulos}
    for v in medidas.values():
        if v.confiavel:
            contagem[v.classe] = contagem.get(v.classe, 0) + 1
    cards = [{"id": "com_veredito", "rotulo": "Com veredito",
              "valor": str(cob["com_veredito"]),
              "detalhe": f"de {cob['total']} medidas"}]
    cards += [{"id": k, "rotulo": rotulos[k], "valor": str(contagem[k]), "detalhe": None}
              for k in (RESILIENTE, INTERMEDIARIO, FRAGIL)]
    linhas = [{
        "ticker": v.symbol,
        "veredito": rotulos.get(v.classe, "—"),
        "razao": round(v.razao, 2),
        # Frações no motor, pontos percentuais na tela.
        "margem_normal": v.margem_normal * 100,
        "margem_crise": v.margem_crise * 100,
        "crises": v.crises_medidas,
    } for v in medidas.values() if v.confiavel]
    if linhas:
        # Mesma ordenação de sempre: sort_values do pandas sobre a razão arredondada.
        linhas = pd.DataFrame(linhas).sort_values("razao").head(50).to_dict("records")
    return {"medido": True, "cards": cards, "legenda": legenda_ciclo(cob),
            "linhas": linhas, "ordem": CICLO_ORDEM if linhas else None}


def tabela_estilos(holdings: pd.DataFrame | None) -> pd.DataFrame | None:
    """Momento e P&D das escolhidas, já em pontos percentuais onde a tela usa %.
    ``None`` quando o frame não traz as colunas de estilo (a seção não aparece)."""
    if holdings is None or holdings.empty:
        return None
    cols = [c for c, _, _ in COLUNAS_ESTILOS if c in holdings]
    if "symbol" not in cols or not {"score_momentum", "score_pd"} & set(cols):
        return None
    show = holdings[cols].copy()
    for coluna, _, em_pct in COLUNAS_ESTILOS:
        if em_pct and coluna in show:
            show[coluna] = pd.to_numeric(show[coluna], errors="coerce") * 100
    # Antes passava por localize_us_company_frame, que só traduz setor e
    # indústria: aqui não há nenhum dos dois, e ela acrescentava quatro colunas
    # técnicas vazias (sector_raw, industry_raw, sector, industry) à tabela.
    return show.rename(columns={c: r for c, r, _ in COLUNAS_ESTILOS})


def dados_estilos(holdings: pd.DataFrame | None) -> dict[str, Any] | None:
    tabela = tabela_estilos(holdings)
    if tabela is None:
        return None
    numericas = [r for c, r, _ in COLUNAS_ESTILOS if c not in ("symbol", "name")]
    linhas = []
    for registro in tabela.to_dict("records"):
        linha: dict[str, Any] = {}
        for rotulo, valor in registro.items():
            if rotulo in numericas:
                linha[rotulo] = _num(valor)
            else:
                linha[rotulo] = None if valor is None or (
                    isinstance(valor, float) and math.isnan(valor)) else str(valor)
        linhas.append(linha)
    return {"titulo": TITULO_ESTILOS, "colunas": list(tabela.columns),
            "numericas": [c for c in tabela.columns if c in numericas],
            "linhas": linhas, "legenda": ESTILOS_LEGENDA}


def dados_travessia(holdings: pd.DataFrame | None) -> dict[str, Any] | None:
    """A seção "Travessia de Recessão" inteira: ciclo e estilos."""
    ciclo = dados_ciclo(holdings)
    if ciclo is None:
        return None
    return {"titulo_ciclo": TITULO_CICLO, "ciclo": ciclo,
            "colunas_ciclo": [{"chave": c, "rotulo": r, "pct": p}
                              for c, r, p in COLUNAS_CICLO],
            "estilos": dados_estilos(holdings)}
