"""core/portfolio_global_recomendacoes.py — Recomendações do motor de movimentação.

A quarta parte do 🌐 Portfólio Global, sem Streamlit: a mesma regra serve à
tela do Streamlit (``views/portfolio_global.py``) e à rota GET da web
(``api/portfolio_global_payload.py``). Antes, a montagem dos sinais, a
política, os custos por classe, a leitura do macro e o texto dos cards
moravam na view; com duas telas, duas cópias divergiriam em silêncio (regra
dos gêmeos do CLAUDE.md).

Nenhuma conta nova entra aqui. Os sinais vêm de ``core.global_portfolio``
(``signals``, ``risk``, ``correlation``, ``roles``, ``factors``) e a decisão
de ``advisor.recomendar``; este módulo só liga as peças, escolhe rótulo, cor
e formato. Os valores dos cards saem como o Streamlit sempre os mostrou.

Os textos dos estados de aviso (``TEXTO_*`` e ``texto_*``) repetem os que a
view passa a ``aviso_lacuna``. A view não pode trocar essas linhas por
constante sem apagar a chamada do log de lacunas
(``tests/test_lacunas_guarda.py``), então a igualdade entre os dois é
garantida por teste de equivalência
(``tests/test_portfolio_global_recomendacoes.py``), não por import.
"""
from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date

import pandas as pd

from core import transaction_costs
from core.global_portfolio import advisor, correlation, factors, risk, roles, signals
from core.portfolio_global_tela import MSG_INDISPONIVEL
from core.portfolio_global_tela import fmt as _fmt
from core.rebalancing import ThresholdRebalance

logger = logging.getLogger(__name__)

TITULO = "Recomendações do motor de movimentação"
CAPTION_MACRO = ("O ajuste global considera a mudança desde a criação, com limites e "
                 "custos; requer revisão humana.")

ROTULO_ALVO = "Alvo do motor"
ALVO_TILT = "Tilt por sinais (padrão)"
ALVO_BL = "Black-Litterman"
AJUDA_ALVO = ("Tilt: o peso da meta inclinado pela média dos sinais. "
              "Black-Litterman: os pesos do painel acima (teóricos), "
              "ainda sujeitos a custo, banda e tetos.")

TEXTO_FALHA_MOTOR = "Não foi possível gerar as recomendações do motor de movimentação."
TEXTO_SEM_SERIE = ("Sem série mensal suficiente para o motor combinar sinais e "
                   "recomendar movimentos.")

ROTULO_NAO_CALIBRADO = "Recomendações com custo não calibrado"
AJUDA_NAO_CALIBRADO = ("Classe sem parâmetros de custo calibrados: "
                       "o motor recusa mexer até o custo real ser conhecido.")
AVISO_CARD_NAO_CALIBRADO = "⚠️ custo não calibrado — mantida em vez de executada"

# Política do motor de movimentação. Era `CalendarRebalance()` sem data do
# último rebalanceamento -- que a tela nunca teve --, então toda consulta caía
# em "Primeira execução" e liberava movimento para a carteira inteira. A
# carteira real já existe (lê as posições desde o PR #319): o que decide é o
# desvio contra o alvo, que se mede sem histórico.
POLITICA_REBALANCEAMENTO = ThresholdRebalance(banda_abs=0.05, rebal_inicial=False)

# Rótulo e cor de exibição de cada ação de core.global_portfolio.advisor.Acao —
# só texto/estilo, não reinterpreta nem deriva nada da decisão do motor.
ROTULO_ACAO: dict[str, str] = {
    "aumentar": "Aumentar",
    "reduzir": "Reduzir",
    "vender": "Vender",
    "manter": "Manter",
    "indeterminado": "Indeterminado",
}

ACCENT_ACAO: dict[str, str] = {
    "aumentar": "#00C896",
    "reduzir": "#F97316",
    "vender": "#FC5C7D",
    "manter": "#9CA3AF",
    "indeterminado": "#9CA3AF",
}
ACCENT_NEUTRO = "#9CA3AF"
ACCENT_NAO_CALIBRADO = "#FC5C7D"
ACCENT_TODOS_CALIBRADOS = "#00C896"

# Ordem de exibição dos cartões de resumo — não a ordem de ACOES_VALIDAS
# (um frozenset, sem ordem estável), e sim a leitura natural do fluxo de
# decisão (compra -> venda -> nada -> sem dado).
ORDEM_RESUMO_ACOES: tuple[str, ...] = ("aumentar", "reduzir", "vender", "manter", "indeterminado")


def texto_de_custo(acao: advisor.Acao) -> str:
    """Texto de exibição do custo de uma recomendação.

    Nunca um número cru quando a classe não está calibrada: Task 3 fez
    `calibrado=False` produzir `math.nan` de propósito, precisamente para
    não ser confundido com um custo apurado — este texto intercepta o NaN
    ANTES de qualquer formatação numérica (nunca chega a `_fmt`) e devolve
    "não calibrado" por extenso. Também nunca um "R$ 0,00" para o ativo
    indeterminado: ali `custo_estimado` é 0.0 só porque o motor nunca
    tentou calcular (Task 4), não porque o custo de fato seja zero.

    A ressalva de IR fica NA MESMA string do número, nunca numa nota à
    parte: o motor (Task 4) sempre chama `custo_venda` com `lucro=0.0`
    porque esta camada pura não rastreia preço médio/lote — o IR relatado
    é sempre 0 por construção, então o número mostrado é só a fricção de
    negociação. Isso vale para toda recomendação cujo peso sugerido caia
    abaixo do atual (venda ou redução parcial), mesmo quando a ação final
    virou "manter" pelo guard de custo — o número exibido ali também veio
    de `custo_venda`.
    """
    if acao.acao == "indeterminado":
        return "custo: não aplicável (sem sinal para este ativo)"
    if not acao.custo_calibrado:
        return "custo: não calibrado (classe sem parâmetros — ver Custo por classe)"
    texto = f"custo: R$ {_fmt(acao.custo_estimado, casas=2)}"
    if acao.peso_sugerido < acao.peso_atual:
        texto += " — fricção de negociação; não inclui IR (sem rastreio de custo de aquisição)"
    return texto


def resumo_de_acoes(acoes: list[advisor.Acao]) -> dict[str, int]:
    """Contagem de recomendações por ação.

    Toda chave de `advisor.ACOES_VALIDAS` aparece, mesmo com contagem zero
    — mesma razão de `resumo_de_papeis`: uma ação que nenhuma recomendação
    recebeu hoje (ex.: nenhuma venda) é informação, não ausência dela.
    """
    contagem = {a: 0 for a in advisor.ACOES_VALIDAS}
    for acao in acoes:
        contagem[acao.acao] = contagem.get(acao.acao, 0) + 1
    return contagem


def texto_de_limiares_motor() -> str:
    """Ressalva do motor de movimentação — mesmo tom e lugar de
    `texto_de_limiares` (papel estratégico, Fase 3a): os limiares abaixo
    são escolhas de desenho do motor, não fatos sobre os ativos, e ficam
    listados para quem lê julgar o corte em vez de tomá-lo como dado.
    """
    partes = [
        f"limite por ativo = {signals.LIMITE_ATIVO_DEFAULT:.0%}",
        f"limite por setor = {signals.LIMITE_SETOR_DEFAULT:.0%}",
        f"limite por país = {signals.LIMITE_PAIS_DEFAULT:.0%}",
        f"correlação de redundância ≥ {correlation.LIMIAR_REDUNDANCIA:g}",
        f"tilt de fator extremo = {signals.LIMIAR_TILT_FATOR_EXTREMO:g}",
        f"sensibilidade do score = {advisor.SENSIBILIDADE_SCORE_DEFAULT:g}",
        f"peso mínimo antes de virar venda = {advisor.LIMIAR_VENDA_DEFAULT:.2%}",
        "movimenta só se algum ativo desviar mais de "
        f"{POLITICA_REBALANCEAMENTO.banda_abs * 100:.0f} p.p. do peso sugerido",
    ]
    return (
        "Limiares heurísticos do motor de movimentação, ajustáveis e não fatos "
        "sobre os ativos — " + "; ".join(partes) + "."
    )


def custos_por_classe() -> dict[str, transaction_costs.CostConfig]:
    """Mapa classe -> CostConfig que o motor usa para descontar custo.

    Só a B3 tem parâmetro calibrado hoje (`brasil_pf_default`). EUA e FII
    ficam explicitamente `nao_calibrado`: a ressalva registrada no plano da
    Fase 3b é explícita — não inventamos alíquota, spread nem isenção para
    essas classes só para a tela mostrar um número que parece apurado e não
    é (ver docstring de `core/transaction_costs.py`).
    """
    return {
        transaction_costs.CLASSE_B3: transaction_costs.CostConfig.brasil_pf_default(),
        transaction_costs.CLASSE_US: transaction_costs.CostConfig.nao_calibrado(
            transaction_costs.CLASSE_US),
        transaction_costs.CLASSE_FII: transaction_costs.CostConfig.nao_calibrado(
            transaction_costs.CLASSE_FII),
    }


def gerar_recomendacoes(df: pd.DataFrame, ret: pd.DataFrame, pesos: dict,
                        alvos: dict, total_brl: float | None, *,
                        loader=None, macro_impacts=None,
                        pesos_alvo: dict | None = None) -> list[advisor.Acao]:
    """Monta os sinais (Fase 3b Task 2) a partir dos analisadores de verdade
    e chama o motor (Task 4). Função pura, sem Streamlit — a fronteira de
    isolamento contra falha do motor fica em quem chama: o
    `_painel_recomendacoes` da view e `montar_recomendacoes` abaixo, que a
    chamam dentro de um try/except.

    Sem série mensal suficiente (menos de dois ativos com retorno, ou
    `df`/`ret` vazios) não há como calcular risco, correlação ou fatores —
    devolve lista vazia em vez de propagar exceção ou inventar sinal.

    `loader` só existe para o teste poder injetar uma série de fatores
    sintética sem tocar o banco — produção sempre usa o default de
    `factors.series_de_fatores` (mesmo padrão de `_painel_fatores`).

    `pesos_alvo` (GLB-01) troca o tilt pelos pesos Black-Litterman; None
    mantém o tilt, o padrão de sempre.
    """
    if df is None or df.empty or ret is None or ret.empty or ret.shape[1] < 2:
        return []

    pares = correlation.pares_redundantes(ret)
    contribuicoes = risk.contribuicao_marginal(ret, pesos)
    correlacoes_media = correlation.correlacao_media_por_ativo(ret)
    papeis = roles.classificar(df, retornos=ret, correlacoes=correlacoes_media)

    serie_fatores = factors.series_de_fatores(loader=loader)
    exposicao_portfolio = None
    exposicoes_ativos: dict = {}
    if not serie_fatores.empty:
        exposicao_portfolio = factors.exposicao_do_portfolio(ret, pesos, serie_fatores)
        if exposicao_portfolio.exposicoes:
            exposicoes_ativos = {
                s: factors.betas_do_ativo(ret[s], serie_fatores) for s in ret.columns
            }

    # A-150: `sinais_qualidade` ponderava pela confiança do dado desde que foi
    # escrito, e ninguém nunca passou o argumento -- todo ativo entrava com
    # convicção plena, o de dado ruim junto com o de dado impecável.
    from core.global_portfolio.confianca_ativos import confianca_por_ativo

    sinais = signals.gerar_sinais(
        df, contribuicoes=contribuicoes, pares_redundantes=pares, papeis=papeis,
        alvos=alvos, exposicao_portfolio=exposicao_portfolio,
        exposicoes_ativos=exposicoes_ativos,
        confianca=confianca_por_ativo(df),
    )

    return advisor.recomendar(
        df, sinais, alvos=alvos, politica=POLITICA_REBALANCEAMENTO,
        custos=custos_por_classe(), patrimonio_total=float(total_brl or 0.0),
        data_atual=date.today(),
        macro_impacts=macro_impacts,
        pesos_alvo=pesos_alvo,
    )


@dataclass(frozen=True)
class MacroCarteiras:
    """A camada macro que ajusta as recomendações, lida uma vez por consulta.

    A tela (o painel de recomendações) e o chat leem esta mesma leitura: o
    chat recebia só o macro genérico do bloco de mercado e via
    "analisadores: macro_data" sem saber quanto nem por quê.
    """

    impactos: dict = field(default_factory=dict)
    textos: tuple[str, ...] = ()
    limitacoes: tuple[str, ...] = ()
    falha: str | None = None

    def para_llm(self) -> str:
        if self.falha is not None:
            return (f"Camada macro das carteiras indisponível nesta consulta "
                    f"({self.falha}). As recomendações abaixo saíram sem ajuste "
                    "macro; não trate isso como macro neutro.")
        partes = list(self.textos) + [f"  limitação: {x}" for x in self.limitacoes]
        return "\n".join(partes) or "Camada macro das carteiras sem snapshot nesta consulta."


def carregar_macro_carteiras(df: pd.DataFrame) -> MacroCarteiras:
    """Snapshot macro por classe e deltas de impacto (Docker → arquivo publicado)."""
    try:
        from core.macro_data.database import descrever_fonte_macro, get_macro_source
        from core.macro_data.global_context import load_global_macro_context
        from core.macro_data.portfolio_context import format_portfolio_macro_context

        fonte_macro = get_macro_source()
        snapshots, impactos, limitacoes = load_global_macro_context(fonte_macro, df)
        origem = descrever_fonte_macro(fonte_macro)
        return MacroCarteiras(
            impactos=dict(impactos),
            textos=tuple(format_portfolio_macro_context(s, origem)
                         for s in snapshots.values()),
            limitacoes=tuple(limitacoes))
    except Exception as exc:  # noqa: BLE001 - macro é insumo, não pode derrubar a tela
        logger.exception("Falha ao carregar o contexto macro das carteiras")
        return MacroCarteiras(falha=f"{type(exc).__name__}: {str(exc)[:120]}")


def texto_macro_indisponivel(falha: str) -> str:
    return f"Contexto macro indisponível nesta consulta ({falha})."


def texto_nao_calibrados(nao_calibrados: list[advisor.Acao]) -> str:
    return (f"{len(nao_calibrados)} recomendação(ões) com custo não calibrado, "
            "mantidas em vez de executadas: "
            + ", ".join(a.symbol for a in nao_calibrados))


def texto_analisadores(acao: advisor.Acao) -> str:
    return "analisadores: " + (", ".join(sorted(acao.analisadores))
                               if acao.analisadores else
                               "nenhum produziu sinal para este ativo")


def ordenar_acoes(acoes: list[advisor.Acao]) -> list[advisor.Acao]:
    """Ordem dos cards: o fluxo de decisão, depois o peso atual decrescente.

    A ordem segue `ORDEM_RESUMO_ACOES`, não o alfabeto: quem precisa de ação
    vem antes de quem não precisa, e "manter" ocupando o topo empurrava para
    baixo justamente o que exige leitura. Dentro de cada ação, o peso atual
    decrescente: reduzir uma posição de 12% e reduzir uma de 0,4% aparecem
    lado a lado, e o alfabeto decidia qual vinha primeiro. Desempate pelo
    symbol para a ordem não variar entre consultas com pesos iguais.
    """
    ordem = {chave: i for i, chave in enumerate(ORDEM_RESUMO_ACOES)}
    return sorted(
        acoes, key=lambda a: (ordem.get(a.acao, 99), -(a.peso_atual or 0.0), a.symbol))


def card_recomendacao(acao: advisor.Acao) -> dict:
    """Conteúdo do card de uma `advisor.Acao`, sem HTML.

    O HTML do Streamlit (`design.portfolio_global_cards.card_recomendacao_html`)
    e a tela da web leem este mesmo dicionário. O custo é `texto_de_custo`,
    que intercepta o `math.nan` da classe não calibrada antes de qualquer
    formatação. ``macro_tom`` é ``positivo`` (delta ≥ 0) ou ``negativo``.
    """
    macro = None
    if acao.macro_delta is not None:
        macro = {"texto": f"macro desde a criação: {acao.macro_delta:+.2f}/100",
                 "tom": "positivo" if acao.macro_delta >= 0 else "negativo"}
    return {
        "symbol": acao.symbol,
        "acao": acao.acao,
        "rotulo": ROTULO_ACAO.get(acao.acao, acao.acao),
        "accent": ACCENT_ACAO.get(acao.acao, ACCENT_NEUTRO),
        "pesos": f"{acao.peso_atual * 100:.2f}% → {acao.peso_sugerido * 100:.2f}%",
        "custo": texto_de_custo(acao),
        "score": f"score {acao.score:+.3f}" if acao.score is not None else None,
        "componentes": [{"nome": str(nome), "valor": f"{valor:+.3f}"}
                        for nome, valor in sorted(acao.componentes.items())],
        "macro": macro,
        "aviso_nao_calibrado": None if acao.custo_calibrado else AVISO_CARD_NAO_CALIBRADO,
    }


def cartoes_resumo(acoes: list[advisor.Acao]) -> list[dict]:
    resumo = resumo_de_acoes(acoes)
    return [{"id": chave, "titulo": ROTULO_ACAO[chave], "valor": str(resumo[chave]),
             "accent": ACCENT_ACAO[chave]} for chave in ORDEM_RESUMO_ACOES]


def cartao_nao_calibrado(nao_calibrados: list[advisor.Acao]) -> dict:
    return {"titulo": ROTULO_NAO_CALIBRADO, "valor": str(len(nao_calibrados)),
            "positivo": not nao_calibrados,
            "accent": ACCENT_NAO_CALIBRADO if nao_calibrados else ACCENT_TODOS_CALIBRADOS,
            "ajuda": AJUDA_NAO_CALIBRADO}


def montar_recomendacoes(
    df: pd.DataFrame, ret: pd.DataFrame, pesos: dict, alvos: dict,
    total_brl: float | None, *, macro: MacroCarteiras,
    pesos_bl: dict[str, float] | None = None, alvo: str = "tilt",
    gerar: Callable[..., list[advisor.Acao]] = gerar_recomendacoes,
) -> dict:
    """O painel de recomendações inteiro, pronto para a web.

    Mesma ordem e mesmos textos do Streamlit. O que a view manda a
    ``aviso_lacuna`` vai na lista ``avisos``; o que manda a
    ``detalhe_tecnico`` e a ``registrar_limitacoes``, na lista ``detalhes``:
    a web não grava lacuna.

    ``pesos_bl`` são os pesos do Black-Litterman já na escala do motor
    (``alvo_do_motor_bl``); None quando o BL não está disponível, e então a
    escolha do alvo some, como o rádio some no Streamlit. ``alvo`` é
    ``"tilt"`` (padrão) ou ``"bl"``. Uma falha do motor vira ``info`` +
    aviso e não derruba o resto da tela.
    """
    out: dict = {
        "titulo": TITULO, "caption": None, "alvo": None, "info": None,
        "limiares": None, "resumo": [], "nao_calibrado": None, "cards": [],
        "avisos": [], "detalhes": [],
    }
    if macro.falha is None:
        out["detalhes"].extend(macro.textos)
        out["detalhes"].extend(macro.limitacoes)
        out["caption"] = CAPTION_MACRO
    else:
        out["avisos"].append(texto_macro_indisponivel(macro.falha))

    pesos_alvo = None
    if pesos_bl is not None:
        escolhido = "bl" if alvo == "bl" else "tilt"
        out["alvo"] = {"rotulo": ROTULO_ALVO, "ajuda": AJUDA_ALVO, "escolhido": escolhido,
                       "opcoes": [{"id": "tilt", "titulo": ALVO_TILT},
                                  {"id": "bl", "titulo": ALVO_BL}]}
        if escolhido == "bl":
            pesos_alvo = pesos_bl
    try:
        acoes = gerar(df, ret, pesos, alvos, total_brl,
                      macro_impacts=macro.impactos, pesos_alvo=pesos_alvo)
    except Exception:  # noqa: BLE001 - fronteira de isolamento do motor de recomendação
        logger.warning("Falha ao gerar as recomendações do motor", exc_info=True)
        out["info"] = MSG_INDISPONIVEL
        out["avisos"].append(TEXTO_FALHA_MOTOR)
        return out

    if not acoes:
        out["info"] = MSG_INDISPONIVEL
        out["avisos"].append(TEXTO_SEM_SERIE)
        return out

    out["limiares"] = texto_de_limiares_motor()
    out["detalhes"].append(out["limiares"])
    out["resumo"] = cartoes_resumo(acoes)
    nao_calibrados = [a for a in acoes if not a.custo_calibrado]
    out["nao_calibrado"] = cartao_nao_calibrado(nao_calibrados)
    if nao_calibrados:
        out["avisos"].append(texto_nao_calibrados(nao_calibrados))
    ordenadas = ordenar_acoes(acoes)
    out["detalhes"].extend(f"{a.symbol}: {texto_analisadores(a)}" for a in ordenadas)
    out["cards"] = [card_recomendacao(a) for a in ordenadas]
    return out
