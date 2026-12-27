"""Textos e leituras da Carteira-modelo "Seleção integrada" de FIIs.

Ponto único das regras de exibição que a tela Streamlit (``views/fiis.py``)
e a API web (``api/fiis_carteira_integrada.py``) compartilham: avisos de
cessão de proteção, cards de renda recorrente e do protocolo PIT, universo
exibido, diagnóstico de factibilidade, métricas estruturais por tipo e a
correlação dos candidatos. Antes moravam dentro de ``views/fiis.py``, e a
web teria de copiar cada texto -- duas cópias de uma regra são o gêmeo que
fica para trás.

Nada aqui escreve em banco nem desenha tela. A montagem em si (elegibilidade,
score, otimizador, portão da Inteligência) mora nos módulos do motor
(``core/fii_integrated_model.py``, ``core/fii_methodology.py``,
``core/fii_carteira_protegida.py``); aqui ficam só as leituras do resultado.
Os cards devolvem ``dict`` com rótulo, valor, subtítulo e cores; a tela
Streamlit os desenha com ``_kpi_html`` e a web com o próprio card.
"""
from __future__ import annotations

import hashlib
import logging
import math
from typing import Any, Mapping

import pandas as pd

from core.fii_methodology import METHODOLOGY_VERSION
from core.fii_validation import (
    PISO_EXCESSO_MEDIO,
    leitura_do_excesso,
    texto_do_excesso,
    veredito_do_excesso,
)

_log = logging.getLogger(__name__)

TIPOS = ("tijolo", "papel", "fof", "hibrido")

# Emoji, rótulo e cor de destaque por tipo de FII, nos cards e no gráfico de
# composição. Antes morava só em ``views/fiis.py``.
TIPO_META = {
    "tijolo":  ("🧱", "Tijolo",     "#00C896"),
    "papel":   ("📄", "Papel/CRI",  "#4A9EFF"),
    "fof":     ("🏢", "FoF",        "#B084F6"),
    "hibrido": ("🔀", "Híbrido",    "#F6C90E"),
}
TIPO_OUTROS = ("🏦", "Outros", "#9CA3AF")

TITULO_CRITERIO = "Critério de comparação"
TITULO_CENARIOS = "Cenários estruturais"
TEXTO_CENARIOS = ("Sensibilidades quantitativas para comparação; não representam "
                  "previsões.")
TITULO_EXCLUSAO = "Por que os fundos ficaram de fora"
TEXTO_EXCLUSAO_SO_AUSENCIA = (
    "Toda exclusão foi por métrica ausente, e não por reprovação em critério: "
    "sintoma de dado faltando, não de filtro apertado.")


def _card(label: str, value: Any, *, sub: str | None = None,
          sub_color: str = "#00C896", accent: str = "#00C896") -> dict:
    """Mesmos campos e padrões de ``views.fiis._kpi_html``."""
    return {"label": label, "value": str(value), "sub": sub,
            "sub_color": sub_color, "accent": accent}


def number_or_none(value):
    try:
        number = float(value)
        return number if math.isfinite(number) else None
    except (TypeError, ValueError):
        return None


def first_number(*values):
    for value in values:
        number = number_or_none(value)
        if number is not None:
            return number
    return None


def exposure_diversification(exposures) -> float | None:
    """Índice 1-HHI dos pesos divulgados; ausência não vira diversidade zero."""
    if not isinstance(exposures, dict) or not exposures:
        return None
    weights = [number_or_none(value) for value in exposures.values()]
    weights = [value for value in weights if value is not None and value > 0]
    total = sum(weights)
    if not weights or total <= 0:
        return None
    return float(1 - sum((value / total) ** 2 for value in weights))


COLUNAS_ESPECIFICAS = (
    "Ticker", "Qtd. ativos", "Vacância", "Imóveis", "Divers. imóveis",
    "Regiões", "Divers. regiões", "Qtd. papéis", "Divers. papel",
    "Qtd. fundos", "Divers. FoF", "Cresc. a.a.", "Pior queda", "Hist. (m)",
)


def fii_specific_metrics_frame(inputs: pd.DataFrame) -> pd.DataFrame:
    """Métricas estruturais aplicáveis a cada tipo de FII para a tabela única."""
    columns = list(COLUNAS_ESPECIFICAS)
    if inputs is None or inputs.empty:
        return pd.DataFrame(columns=columns)
    rows = []
    for item in inputs.to_dict("records"):
        fii_type = str(item.get("tipo") or "").lower()
        is_brick = fii_type in {"tijolo", "hibrido"}
        is_paper = fii_type in {"papel", "hibrido"}
        is_fof = fii_type in {"fof", "hibrido"}
        holdings = item.get("holdings") if isinstance(item.get("holdings"), dict) else {}
        issuers = item.get("issuers") if isinstance(item.get("issuers"), dict) else {}
        regions = item.get("regions") if isinstance(item.get("regions"), dict) else {}
        property_count = number_or_none(item.get("property_count"))
        financial_count = number_or_none(item.get("financial_asset_count"))
        holding_count = len(holdings) if holdings else None
        total_count = number_or_none(item.get("portfolio_item_count"))
        if total_count is None:
            parts = [value for value in (property_count, financial_count, holding_count)
                     if value is not None]
            total_count = sum(parts) if parts else None
        paper_diversification = first_number(
            item.get("debtor_diversification"), item.get("issuer_diversification"))
        if paper_diversification is None:
            paper_diversification = exposure_diversification(issuers)
        geographic_diversification = number_or_none(item.get("geographic_diversification"))
        if geographic_diversification is None:
            geographic_diversification = exposure_diversification(regions)
        rows.append({
            "Ticker": str(item.get("ticker") or ""),
            "Qtd. ativos": total_count,
            "Vacância": number_or_none(item.get("vacancia_fisica")) if is_brick else None,
            "Imóveis": property_count if is_brick and property_count and property_count > 0 else None,
            "Divers. imóveis": (number_or_none(item.get("property_diversification"))
                                 if is_brick else None),
            "Regiões": (number_or_none(item.get("region_count"))
                        if is_brick and number_or_none(item.get("region_count")) else None),
            "Divers. regiões": geographic_diversification if is_brick else None,
            "Qtd. papéis": financial_count if is_paper and financial_count and financial_count > 0 else None,
            "Divers. papel": paper_diversification if is_paper else None,
            "Qtd. fundos": holding_count if is_fof else None,
            "Divers. FoF": exposure_diversification(holdings) if is_fof else None,
            "Cresc. a.a.": number_or_none(item.get("total_return_trend")),
            "Pior queda": number_or_none(item.get("max_drawdown")),
            "Hist. (m)": number_or_none(item.get("history_months")),
        })
    return pd.DataFrame(rows, columns=columns).drop_duplicates("Ticker", keep="last")


def enrich_portfolio_view(frame: pd.DataFrame, enrichment: pd.DataFrame | None) -> pd.DataFrame:
    if frame is None or frame.empty or enrichment is None or enrichment.empty:
        return frame
    merged = frame.merge(enrichment, on="Ticker", how="left", suffixes=("", "__enrichment"))
    for column in [name for name in merged.columns if name.endswith("__enrichment")]:
        base = column.removesuffix("__enrichment")
        if base in merged.columns:
            merged[base] = merged[base].combine_first(merged[column])
            merged = merged.drop(columns=column)
        else:
            merged = merged.rename(columns={column: base})
    return merged


def portfolio_return_correlation(prices: pd.DataFrame, order: list[str],
                                 *, min_months: int = 12) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Retornos e correlação par-a-par com amostra mínima explícita."""
    if prices is None or prices.empty:
        return pd.DataFrame(), pd.DataFrame()
    returns = prices.pct_change(fill_method=None)
    usable = [ticker for ticker in order if ticker in returns.columns
              and int(returns[ticker].notna().sum()) >= min_months]
    if len(usable) < 2:
        return returns, pd.DataFrame()
    corr = returns[usable].corr(min_periods=min_months)
    return returns, corr


TITULO_CORRELACAO = "Correlação entre os FIIs selecionados"
CORRELACAO_SEM_JANELA = ("Não há pelo menos dois FIIs com 12 meses coincidentes para "
                         "calcular a correlação.")
CODIGO_CORRELACAO_SEM_JANELA = "tela.fii.correlacao_sem_janela_comum"
DETALHE_CORRELACAO = ("Correlação dos retornos totais mensais, com mínimo de 12 "
                      "observações por par.")
CODIGO_DETALHE_CORRELACAO = "fii.correlacao_amostra_minima"
# A escala do mapa: azul (menor correlação), cinza no zero, rosa (maior).
ESCALA_CORRELACAO = ((0.0, "#4A9EFF"), (0.5, "#E2E8F0"), (1.0, "#FC5C7D"))


def ordem_da_correlacao(weights: Mapping[str, float],
                        fii_types: Mapping[str, str] | None) -> list[str]:
    """Ordem dos fundos no mapa: por tipo, depois do maior para o menor peso."""
    tipos = fii_types or {}
    return sorted(weights, key=lambda ticker: (str(tipos.get(ticker) or ""),
                                               -float(weights[ticker]), ticker))


def mapa_de_correlacao(prices: pd.DataFrame, weights: Mapping[str, float],
                       fii_types: Mapping[str, str] | None) -> dict[str, Any]:
    """O mapa de correlação da seleção, como a tela e a web o mostram.

    ``prices`` são os preços mensais só dos fundos da seleção
    (``load_precos_mensais(tuple(sorted(weights)))``). Devolve os retornos
    (a retrospectiva da tela os reusa), a matriz, ``sem_janela`` quando não há
    dois fundos com 12 meses coincidentes, a média entre os pares e a legenda.
    """
    from data_pipeline.market.fii import mean_correlation

    returns, corr = portfolio_return_correlation(prices, ordem_da_correlacao(weights, fii_types))
    sem_janela = bool(corr.empty or corr.notna().to_numpy().sum() <= len(corr))
    media = None if sem_janela else mean_correlation(corr)
    legenda = ("Correlação dos retornos totais mensais. "
               + (f"Média entre os pares: **{media:.2f}**. " if media is not None else "")
               + "Azul indica menor correlação; rosa indica maior correlação.")
    return {"returns": returns, "corr": corr, "sem_janela": sem_janela,
            "media": media, "legenda": None if sem_janela else legenda}


TITULO_RETROSPECTIVA_MERCADO = "Retrospectiva da seleção vs. mercado"
DETALHE_RETROSPECTIVA_MERCADO = (
    "Diagnóstico in-sample das posições atuais na mesma janela. Como estabilidade "
    "histórica participa da seleção, este resultado não é evidência preditiva nem "
    "substitui o backtest point-in-time.")
CODIGO_RETROSPECTIVA_MERCADO = "fii.retrospectiva_in_sample"
TITULO_CURVA_RISCO = "Risco × número de fundos"
CURVA_RISCO_SEM_HISTORICO = ("Sem histórico suficiente entre os fundos selecionados "
                             "para traçar a curva de risco.")
CODIGO_CURVA_RISCO_SEM_HISTORICO = "tela.fii.curva_risco_sem_historico"
EIXO_X_CURVA_RISCO = "Nº de fundos na carteira"
EIXO_Y_CURVA_RISCO = "Volatilidade anual (%)"
_CINZA_MERCADO = "#9CA3AF"
_SUB_MERCADO = "#4A5568"


def _retorno_anualizado(serie: pd.Series) -> float | None:
    """Retorno composto anualizado; None com menos de 6 meses."""
    limpa = serie.dropna()
    if len(limpa) < 6:
        return None
    anos = len(limpa) / 12.0
    acumulado = float((1 + limpa).prod() - 1)
    return (1 + acumulado) ** (1 / anos) - 1 if anos > .5 else None


def _volatilidade_anual(serie: pd.Series) -> float | None:
    """Desvio-padrão mensal × √12; None com menos de 6 meses."""
    limpa = serie.dropna()
    return float(limpa.std(ddof=0) * (12 ** .5)) if len(limpa) >= 6 else None


def retrospectiva_vs_mercado(weights: Mapping[str, float], returns: pd.DataFrame,
                             market: pd.DataFrame) -> dict[str, Any] | None:
    """"Retrospectiva da seleção vs. mercado": a seleção atual, o IFIX e a mediana.

    ``returns`` são os retornos mensais da seleção (os de ``mapa_de_correlacao``)
    e ``market`` os de ``load_mercado_retorno_mensal`` (colunas IFIX e Universo).
    Devolve None com menos de 6 meses comuns a todos os fundos. A volatilidade do
    IFIX sai junto porque a curva de risco a usa como referência.
    """
    port_cols = [ticker for ticker in weights if ticker in getattr(returns, "columns", [])]
    common = returns[port_cols].dropna() if port_cols else pd.DataFrame()
    if len(common) < 6:
        return None
    total = sum(weights[ticker] for ticker in port_cols) or 1.0
    portfolio_return = sum(
        common[ticker] * (weights[ticker] / total) for ticker in port_cols)
    comparison = portfolio_return.rename("Carteira").to_frame()
    if not market.empty:
        comparison = comparison.join(market[["IFIX", "Universo"]], how="inner")
    comparison = comparison.dropna(how="any")
    portfolio_annual = (_retorno_anualizado(comparison["Carteira"])
                        if not comparison.empty else None)
    ifix_annual = _retorno_anualizado(comparison["IFIX"]) if "IFIX" in comparison else None
    universe_annual = (_retorno_anualizado(comparison["Universo"])
                       if "Universo" in comparison else None)
    ifix_volatility = _volatilidade_anual(comparison["IFIX"]) if "IFIX" in comparison else None
    alpha = (portfolio_annual - ifix_annual
             if portfolio_annual is not None and ifix_annual is not None else None)
    cards = [
        _card("Seleção atual",
              f"{portfolio_annual:.1%}" if portfolio_annual is not None else "—",
              accent="#00C896", sub=f"a.a. · {len(comparison)} meses",
              sub_color=_SUB_MERCADO),
        _card("IFIX", f"{ifix_annual:.1%}" if ifix_annual is not None else "—",
              accent=_CINZA_MERCADO, sub="índice de FIIs", sub_color=_SUB_MERCADO),
        _card("Mercado (mediana)",
              f"{universe_annual:.1%}" if universe_annual is not None else "—",
              accent=_CINZA_MERCADO, sub="universo de FIIs", sub_color=_SUB_MERCADO),
        _card("vs. IFIX", f"{alpha:+.1%}" if alpha is not None else "—",
              accent="#00C896" if (alpha or 0) >= 0 else "#FC5C7D",
              sub="retorno anualizado relativo", sub_color=_SUB_MERCADO),
    ]
    return {"cards": cards, "meses": len(comparison), "ifix_volatilidade": ifix_volatility}


def curva_de_risco(returns: pd.DataFrame, weights: Mapping[str, float],
                   ifix_volatilidade: float | None) -> dict[str, Any]:
    """"Risco × número de fundos": a volatilidade da carteira parcial por nº de fundos.

    ``sem_historico`` quando não há dois pontos na janela comum (a tela mostra
    a lacuna). ``referencia`` é a volatilidade do IFIX, em %, para a linha
    tracejada; a legenda traz a janela e o número efetivo de fundos.
    """
    from data_pipeline.market import fii as _fz

    curve = _fz.risk_curve(returns, dict(weights)) if not returns.empty else []
    if len(curve) < 2:
        return {"sem_historico": True, "pontos": [], "referencia": None, "legenda": None}
    months = int(curve[0].get("meses", 0))
    invested = sum(weights.values())
    effective = (_fz.effective_n({ticker: weight / invested for ticker, weight in weights.items()})
                 if invested > 0 else None)
    legenda = (
        f"Efeito incremental da diversificação na mesma janela comum de {months} meses. "
        f"Número efetivo: {effective:.1f} de {len(weights)}." if effective else
        f"Efeito incremental da diversificação na mesma janela comum de {months} meses.")
    referencia = (None if ifix_volatilidade is None else
                  {"valor": ifix_volatilidade * 100,
                   "rotulo": f"Vol. IFIX {ifix_volatilidade:.1%}"})
    pontos = [{"n": int(ponto["n"]), "vol": float(ponto["vol"]) * 100} for ponto in curve]
    return {"sem_historico": False, "pontos": pontos, "referencia": referencia,
            "legenda": legenda}


def candidatos_da_correlacao(pontuadas: list[dict], max_assets: int) -> list[str]:
    """Pool de correlação: o pool máximo do otimizador, tipo a tipo.

    Replica o recorte que a tela sempre fez (``max(max_assets, 12)`` por tipo,
    na ordem de ``TIPOS``) para não consultar séries de centenas de fundos.
    """
    per_type = max(int(max_assets), 12)
    candidatos: list[str] = []
    for fii_type in TIPOS:
        candidatos.extend([
            str(row["ticker"]) for row in pontuadas if row.get("tipo") == fii_type
        ][:per_type])
    return list(dict.fromkeys(candidatos))


def universo_vazio_por_ausencia(eligibility: dict) -> bool:
    """True quando toda exclusão foi métrica ausente (dado, não filtro)."""
    contagem = eligibility.get("exclusion_counts") or {}
    total = eligibility.get("universe_count") or 0
    ausencias = sum(v for k, v in contagem.items() if "ausente" in str(k))
    return bool(total and ausencias >= total)


def mensagem_de_universo_vazio(eligibility: dict) -> str:
    """A saída sugerida tem que corresponder ao que de fato reprovou."""
    if universo_vazio_por_ausencia(eligibility):
        return ("Nenhum FII foi avaliado: todos foram excluídos por métrica ausente. "
                "O problema é de dado, não de filtro — relaxar os critérios não "
                "mudaria o resultado.")
    return "Nenhum FII atende à combinação escolhida. Relaxe os filtros de elegibilidade."


def linhas_de_exclusao(eligibility: dict) -> list[dict]:
    """Contagem por motivo de exclusão, sem filtrar por nome de motivo."""
    contagem = eligibility.get("exclusion_counts") or {}
    return [{"Motivo": str(motivo), "Fundos": int(qtd)}
            for motivo, qtd in contagem.items()]


def linhas_de_factibilidade(result: dict) -> tuple[list[dict], list[dict]]:
    """Converte a evidência do otimizador em tabelas legíveis e testáveis.

    Não infere uma causa nova nem altera a política: preserva na interface as
    bandas e os limites que o motor já aplicou nesta tentativa.
    """
    diagnostics = result.get("feasibility_diagnostics") or {}
    available = diagnostics.get("available_by_type") or {}
    bands = diagnostics.get("effective_type_bands") or {}
    labels = {
        "tijolo": "Tijolo", "papel": "Papel", "fof": "FoF", "hibrido": "Híbrido",
    }
    categories = [
        {
            "Categoria": labels.get(str(fii_type), str(fii_type).title()),
            "FIIs elegíveis": int(available.get(fii_type) or 0),
            "Piso da alocação": float((bands.get(fii_type) or {}).get("min") or 0),
            "Teto da alocação": float((bands.get(fii_type) or {}).get("max") or 0),
        }
        for fii_type in TIPOS
        if fii_type in available or fii_type in bands
    ]
    limits = diagnostics.get("portfolio_limits") or {}
    controls = [
        {"Limite aplicado": "Máximo de FIIs", "Valor": limits.get("max_assets")},
        {"Limite aplicado": "Mínimo de FIIs", "Valor": limits.get("min_assets")},
        {"Limite aplicado": "Peso mínimo por FII", "Valor": limits.get("min_asset_weight")},
        {"Limite aplicado": "Peso máximo por FII", "Valor": limits.get("max_asset")},
        {"Limite aplicado": "Liquidez diária mínima", "Valor": limits.get("min_daily_liquidity")},
        {"Limite aplicado": "Máximo em FIIs ilíquidos", "Valor": limits.get("max_illiquid")},
        {"Limite aplicado": "Incerteza ponderada máxima", "Valor": limits.get("max_weighted_uncertainty")},
    ]
    return categories, controls


def notas_de_factibilidade(result: dict) -> list[str]:
    """Retorno técnico da pré-seleção e notas de viabilidade, como texto."""
    diagnostics = result.get("feasibility_diagnostics") or {}
    candidate_pool = diagnostics.get("candidate_pool") or {}
    notas: list[str] = []
    solver_reason = candidate_pool.get("reason") or candidate_pool.get("solver_message")
    if solver_reason:
        notas.append(f"Retorno técnico da pré-seleção: {solver_reason}")
    for note in candidate_pool.get("viability_notes") or []:
        notas.append(f"Nota de viabilidade: {note}")
    return notas


def rotulo_de_cenario(name: Any) -> str:
    """Nome legível do cenário estrutural, como o card da tela mostra."""
    return str(name).replace("_", " ").title()


def cenarios(values: Mapping[str, float]) -> list[dict]:
    """Cenários estruturais na ordem do motor, com rótulo e impacto."""
    return [{"nome": rotulo_de_cenario(name), "impacto": float(value)}
            for name, value in values.items()]


def avisos_de_cessao_de_protecao(result: dict) -> list[str]:
    """Avisos derivados do resultado da carteira — regra pura, sem Streamlit.

    Fora da tela para poder ser testada pelo comportamento: o teste anterior
    checava o TEXTO-FONTE do render, e texto-fonte passa a valer mesmo quando a
    mensagem deixa de aparecer. A concessão de elegibilidade aparece ticker a
    ticker, com o portão que cada fundo reprovou — proteção cedida não é
    ausência de risco, e nota agregada não diz de quem é o risco.
    """
    avisos: list[str] = []
    cessao = result.get("shape_cession") or {}
    if cessao.get("nivel") == "excecao":
        # Qualificar em vez de rebaixar: a carteira sai, com o numero na mao.
        # Esconde-la nao informa nada; entrega-la calada informa errado.
        avisos.append(
            "CARTEIRA DE EXCEÇÃO — o universo desta data não comportava a "
            "diversificação exigida. Os limites de forma foram cedidos em até "
            f"{float(cessao.get('grau') or 0.0):.0%} e a maior posição ficou "
            f"em {float(cessao.get('maior_posicao') or 0.0):.1%}. A carteira é "
            "entregue porque recusar-se a montá-la não informaria nada, mas "
            "ela não está sob o padrão de diversificação da casa."
        )
    elif cessao.get("grupos"):
        avisos.append(
            "Limites de forma cedidos pelo mínimo necessário para a carteira "
            f"existir ({', '.join(sorted(cessao['grupos']))}); a maior posição "
            f"ficou em {float(cessao.get('maior_posicao') or 0.0):.1%}. "
            "Nenhum portão de risco foi cedido."
        )
    elif cessao.get("nivel") in {"sem universo investivel",
                                 "forma aberta e ainda inviavel"}:
        avisos.append(
            "Nenhuma carteira foi montada nesta data: nem abrindo inteiramente "
            "os limites de forma o universo produz portfólio. Ceder aqui "
            "exigiria afrouxar um portão de risco, e portão de risco não cede."
        )
    if result.get("viability_notes"):
        avisos.append(
            "Proteção ajustada para preservar a viabilidade da carteira: "
            + " ".join(str(nota) for nota in result["viability_notes"])
        )
    if result.get("protecao_cedida_na_elegibilidade"):
        avisos.append(
            "Fundos readmitidos com proteção cedida na elegibilidade (o "
            "universo estrito não fechava a carteira): "
            + " · ".join(
                f"{item['ticker']} — {', '.join(item['motivos'])}"
                + ("" if item["na_carteira"] else " (fora da carteira final)")
                for item in result["protecao_cedida_na_elegibilidade"]
            )
        )
    return avisos


def aviso_de_protecao_excedida(result: dict) -> str:
    """Opacidade cedida além do teto do spec, ticker a ticker.

    A tela Streamlit monta o mesmo texto no próprio corpo de
    ``_carteira_integrada`` (os testes de guarda leem o texto-fonte de lá);
    ``tests/test_fii_carteira_integrada.py`` prova que os dois coincidem.
    """
    if not result.get("protecao_excedida"):
        return ""
    return (
        "Proteção por opacidade cedida além do custo normal do spec: "
        + " ".join(
            f"{item['ticker']} — peso final {item['peso_final']:.1%} "
            f"acima do teto do spec de {item['teto_spec']:.1%}."
            for item in result["protecao_excedida"]
        )
    )


def card_de_renda_recorrente(result: dict) -> dict:
    """Card do DY recorrente ponderado, com a cobertura do cálculo declarada.

    O ponderado só vale para quem divulgou recorrência: se o número sai de
    metade do peso da carteira, o card diz metade. E sem nenhum fundo medido
    ele mostra traço — imprimir 0,0% publicaria ausência de dado como renda
    inexistente.
    """
    recorrente = result.get("recurrent_yield_12m")
    cobertura = float(result.get("recurrent_yield_coverage") or 0.0)
    dy = result.get("trailing_yield_12m")
    divulgado = (f"DY divulgado: {dy:.1%}; não é previsão" if dy is not None
                 else "DY divulgado indisponível; não é previsão")
    if recorrente is None:
        return _card("DY recorrente ponderado", "—",
                     sub=f"nenhum fundo da carteira divulgou recorrência · {divulgado}",
                     sub_color="#F6C90E", accent="#F6C90E")
    if cobertura < .999:
        return _card("DY recorrente ponderado", f"{recorrente:.1%}",
                     sub=(f"ponderado sobre {cobertura:.0%} do peso — o restante "
                          f"não divulgou recorrência · {divulgado}"),
                     sub_color="#F6C90E", accent="#F6C90E")
    return _card("DY recorrente ponderado", f"{recorrente:.1%}", sub=divulgado)


def card_do_protocolo_pit(validation_status: str, validation_metrics: dict) -> dict:
    """Card do veredito do protocolo PIT, com a cessão de proteção da safra.

    `robust_optimizer_point_in_time_backtest` grava `concession_periods` e
    `concession_period_fraction` no `metrics_json` desde que a concessão
    existe, e nenhum consumidor os lia. Na safra real, 42 dos 70 períodos só
    tiveram carteira porque a proteção foi cedida — e o card dizia "Aprovado"
    em verde, sem uma palavra sobre isso. Veredito de integridade temporal
    apresentado como ausência de risco é exatamente o defeito que este branch
    inteiro existe para impedir.

    Função pura de propósito: o teste do texto-fonte do render continua
    passando quando a mensagem some da tela.
    """
    aprovado = validation_status == "passed"
    pit = validation_metrics.get("backtest") or {}
    periodos = int(pit.get("periods") or 0)
    cedidos = int(pit.get("concession_periods") or 0)
    fracao = float(pit.get("concession_period_fraction") or 0.0)
    # A-162: o rótulo diz o que o certificado realmente atesta. Desde
    # 19/11/2026 (protocolo 3.6.0) o portão exige excesso médio > 0 sobre o
    # IFIX (`PISO_EXCESSO_MEDIO`); significância continua fora dele. Um
    # "passed" que perde do índice só pode vir de protocolo anterior, e o card
    # diz isso em vez de repetir a promessa nova sobre um certificado velho.
    excesso = leitura_do_excesso(validation_metrics)
    ganha = excesso["media"] is not None and excesso["media"] > PISO_EXCESSO_MEDIO
    if aprovado and not ganha:
        sub = (f"integridade temporal, metodologia {METHODOLOGY_VERSION}; "
               "certificado anterior ao portão que exige ganhar do IFIX")
    else:
        sub = (f"integridade temporal e excesso médio positivo sobre o IFIX, "
               f"metodologia {METHODOLOGY_VERSION}; significância não exigida")
    valor = "Aprovado" if aprovado else "Pendente"
    accent = sub_color = "#00C896" if aprovado else "#FC5C7D"
    if cedidos > 0:
        valor = f"{valor} com cessão"
        sub += (f" · {cedidos} de {periodos} safras ({fracao:.0%}) só tiveram "
                "carteira porque a proteção foi cedida na elegibilidade — "
                "proteção cedida não é ausência de risco")
        # Âmbar mesmo aprovado, na borda E no subtítulo: o verde desta tela
        # significa "sem ressalva", e a ressalva é justamente o subtítulo.
        accent = sub_color = "#F6C90E"
    # FII-02: o IC do excesso sai junto do selo. No run 90 ele vai de −0,127
    # a +0,380 p.p./mês — "Aprovado" sem isso ao lado é lido como "bate o
    # índice com folga". O piso do IC (`PISO_IC_EXCESSO`) é aviso, não
    # bloqueio; o portão exige só a média positiva.
    sub += " · " + texto_do_excesso(excesso)
    if aprovado and excesso["disponivel"] and not excesso["significativo"]:
        # D12: o rótulo diz de que lado do zero o excesso está. Perder do
        # IFIX com significância pinta o card de vermelho mesmo aprovado: o
        # selo atesta o protocolo, e o número ao lado dele é uma perda.
        valor = f"{valor} · {veredito_do_excesso(excesso)}"
        accent = sub_color = ("#FC5C7D" if excesso["perde_significativo"]
                              else "#F6C90E")
    return _card("Protocolo PIT", valor, sub=sub, sub_color=sub_color,
                 accent=accent)


def universo_exibido(estritos, candidatos, result: dict) -> list[dict]:
    """Universo que a tela realmente apresenta: estrito mais os readmitidos.

    Os KPIs de prontidão e confiança saíam de `scored`, calculado só sobre o
    universo estrito, enquanto a carteira ao lado podia estar cheia de
    readmitidos pela cessão de proteção. Com o estrito vazio e candidatos, a
    tela publicava "0/0" de prontidão junto de uma carteira montada — número
    de um universo medindo outro.

    A distinção não se apaga: o readmitido entra marcado com
    ``STATUS_READMITIDO``, o mesmo carimbo que o orquestrador usa.
    """
    from core.fii_carteira_protegida import STATUS_READMITIDO

    readmitidos = {str(item.get("ticker") or "")
                   for item in (result.get("protecao_cedida_na_elegibilidade") or ())}
    return list(estritos) + [
        {**row, "eligibility_status": STATUS_READMITIDO}
        for row in candidatos if str(row.get("ticker") or "") in readmitidos
    ]


def texto_de_composicao(estritos: int, readmitidos: int) -> str:
    """De onde sai o universo medido nos cards de prontidão e confiança."""
    return (f"{estritos} estritos + {readmitidos} "
            "readmitidos por cessão de proteção" if readmitidos
            else f"{estritos} elegíveis estritos")


def aviso_de_tetos_inativos(inativos: list[dict]) -> str:
    """Nomeia cada teto de concentração que o otimizador deixou de aplicar.

    FII-03 (auditoria de 04/10/2026): com cobertura abaixo do mínimo o
    otimizador faz ``continue`` e o teto some sem aviso — inquilino 0 de 219,
    devedor 8,4%, indexador 57,9% e região 70,8%, contra 80% exigidos. A
    legenda antiga listava só os nomes internos (``tenant``, ``debtor``); quem
    lê a carteira precisa saber que ela pode concentrar nessas dimensões.
    """
    if not inativos:
        return ""
    partes = [
        f"{t['rotulo']} (cobertura {t['cobertura']:.1%} contra mínimo de "
        f"{t['minimo']:.0%}; teto de {t['teto']:.0%} não aplicado)"
        for t in inativos
    ]
    return (
        f"**{len(inativos)} tetos de concentração inativos** por falta de "
        "cobertura: " + "; ".join(partes) + ". A carteira pode concentrar "
        "nessas dimensões sem limite; setor e emissor têm histórico "
        "point-in-time obrigatório."
    )


def aviso_de_concentracao_livre(inativos: list[dict]) -> str:
    """Frase da tela de uso: o risco para a carteira, sem cobertura nem mínimo.

    Desde 05/10/2026 o detalhe técnico (cobertura contra mínimo, teto não
    aplicado) vai para Configurações → Restrições via ``aviso_lacuna``; quem
    investe precisa saber só em que dimensões a carteira pode concentrar.
    """
    if not inativos:
        return ""
    dimensoes = ", ".join(t["rotulo"] for t in inativos)
    return f"A carteira pode concentrar sem limite em: {dimensoes}."


def posicao_no_ranking(explanation: dict) -> str:
    """Sem posição no ranking do tipo, diz isso — não inventa a última.

    Readmitido pela cessão de proteção não foi pontuado contra os pares do seu
    tipo. Publicar "#N de N · top 100%" apresentaria ausência de medição como a
    pior medição possível.
    """
    rank = explanation.get("rank")
    pares = int(explanation.get("peer_count") or 0)
    if rank is None:
        return "sem posição no ranking do tipo"
    return f"#{int(rank)} de {pares} · top {int(explanation.get('top_percent') or 0)}%"


def texto_do_criterio(*, parcial: bool, pode_publicar: bool) -> str:
    """Corpo do card "Critério de comparação" da carteira montada."""
    return (
        "Comparação exclusiva com fundos do mesmo tipo. O score já incorpora renda, P/VP, "
        "liquidez, estabilidade histórica, governança e métricas próprias da categoria. "
        + ("A composição ajustada preserva os tetos de proteção e prioriza qualidade, "
           "confiança e renda recorrente entre os ativos elegíveis. " if parcial else
           "O otimizador combina score (45%), confiança (30%), renda (25%) e uma preferência "
           "moderada por evidência nominal observada, penalizando concentração, estresse e "
           "correlação. ")
        + ("Os destaques passaram pelos gates vigentes."
           if pode_publicar
           else "Os destaques permanecem prioridades de diligência.")
    )


def ajustar_explicacoes_parciais(explanations: list[dict]) -> None:
    """Na composição parcial, o papel e as ressalvas de cada destaque mudam."""
    for explanation in explanations:
        explanation["role"] = explanation["role"].replace(
            "dentro da banda tática de", "na parcela investida em")
        explanation["caveats"] = list(explanation.get("caveats") or []) + [
            "Composição parcial: bandas por tipo são metas, não garantia de enquadramento; "
            "saldo não alocado separado e publicação ainda bloqueada."
        ]


def chave_da_montagem(preferences: dict, portfolio_policy, eligible_rows: list,
                      candidatos_da_concessao, validation_status: str,
                      previous_weights: dict, macro_snapshot, inputs) -> str:
    """Impressão digital de tudo o que entra na montagem da carteira.

    Linhas inteiras, não só os tickers: a mesma lista de fundos com uma métrica
    diferente monta outra carteira. ``repr`` é estável para dicts, números e
    as políticas (dataclasses), e o hash custa milissegundos diante da montagem.
    """
    partes = (
        repr(sorted((k, repr(v)) for k, v in preferences.items()
                    if k != "scenario_provenance")),
        repr(portfolio_policy),
        repr(eligible_rows),
        repr(list(candidatos_da_concessao or ())),
        validation_status,
        repr(sorted(previous_weights.items())),
        repr(getattr(macro_snapshot, "impacts", None)),
        repr(inputs.attrs.get("snapshot_as_of")),
    )
    return hashlib.sha256("\x1f".join(partes).encode("utf-8")).hexdigest()


# Formato e ajuda de cada campo da carteira. Uma cópia só: a API entrega estes
# formatos ao site e o Streamlit os aplica em ``formatar_campo_da_carteira``.
FORMATOS_DA_CARTEIRA = {
    "Peso": "percent", "Peso v4": "percent", "Peso complementar": "percent",
    "Score": "score", "Score v4": "score", "Score complementar": "score",
    "Ajuste macro": "sinal1",
    "Impacto macro": "sinal1", "Confiança": "barra_pct", "Cobertura": "barra_pct",
    "DY recorrente": "percent", "DY divulgado": "percent", "P/VP": "dec2",
    "Liquidez/dia": "reais0", "Qtd. ativos": "inteiro", "Vacância": "percent",
    "Imóveis": "inteiro", "Divers. imóveis": "percent", "Regiões": "inteiro",
    "Divers. regiões": "percent", "Qtd. papéis": "inteiro", "Divers. papel": "percent",
    "Qtd. fundos": "inteiro", "Divers. FoF": "percent", "Cresc. a.a.": "percent",
    "Pior queda": "percent", "Hist. (m)": "inteiro",
}
AJUDAS_DA_CARTEIRA = {
    "Qtd. ativos": "Total de itens declarado na carteira do fundo.",
    "Vacância": "Vacância física; aplicável a tijolo e híbridos.",
    "Divers. imóveis": ("1−HHI da participação na receita por imóvel; exige "
                        "cobertura mínima de 60%."),
    "Divers. regiões": "1−HHI da exposição regional divulgada.",
    "Qtd. papéis": ("Quantidade de ativos financeiros declarados; aplicável a papel "
                    "e híbridos."),
    "Divers. papel": ("1−HHI por devedor ou emissor disponível; não presume que "
                      "emissor seja devedor."),
    "Qtd. fundos": "Quantidade de fundos investidos identificados no look-through.",
    "Divers. FoF": "1−HHI dos pesos dos fundos investidos; aplicável a FoFs e híbridos.",
}


def formatar_campo_da_carteira(coluna: str, valor) -> str:
    """Texto de um campo do card, igual ao ``formatarCelula`` do site.

    Valor ausente sai como "—"; nunca vira zero.
    """
    if valor is None or valor == "":
        return "—"
    if isinstance(valor, str):
        return valor
    try:
        numero = float(valor)
    except (TypeError, ValueError):
        return str(valor)
    if not math.isfinite(numero):
        return "—"
    formato = FORMATOS_DA_CARTEIRA.get(coluna)
    if formato in ("percent", "barra_pct"):
        texto = f"{100 * numero:,.2f}%"
    elif formato == "score":
        texto = f"{numero:,.1f}"
    elif formato == "sinal1":
        texto = f"{numero:+,.1f}"
    elif formato == "dec2":
        texto = f"{numero:,.2f}"
    elif formato == "reais0":
        texto = f"R$ {numero:,.0f}"
    elif formato == "inteiro":
        texto = f"{numero:,.0f}"
    else:
        texto = str(valor)
        return texto
    return texto.translate(str.maketrans(",.", ".,"))


def unir_visoes_da_carteira(primary: pd.DataFrame | None,
                            complementary: pd.DataFrame | None = None) -> pd.DataFrame:
    """Une as seleções v4 e complementar sem duplicar ativos ou métricas comuns."""
    frames = [frame.copy() for frame in (primary, complementary)
              if frame is not None and not frame.empty]
    if not frames:
        return pd.DataFrame()
    merged = frames[0]
    for extra in frames[1:]:
        merged = merged.merge(extra, on="Ticker", how="outer", suffixes=("", "__extra"))
        for column in list(merged.columns):
            if not column.endswith("__extra"):
                continue
            base = column.removesuffix("__extra")
            if base in merged.columns:
                merged[base] = merged[base].combine_first(merged[column])
                merged = merged.drop(columns=column)
            else:
                merged = merged.rename(columns={column: base})
    preferred = [
        "Ticker", "Tipo", "Segmento", "Peso", "Score", "Peso v4", "Peso complementar",
        "Ajuste macro", "Impacto macro",
        "Score v4", "Score complementar", "Confiança", "Cobertura", "DY recorrente", "DY divulgado",
        "P/VP", "Liquidez/dia", "Qtd. ativos", "Vacância", "Imóveis",
        "Divers. imóveis", "Regiões", "Divers. regiões", "Qtd. papéis",
        "Divers. papel", "Qtd. fundos", "Divers. FoF", "Cresc. a.a.",
        "Pior queda", "Hist. (m)", "Status",
    ]
    ordered = [column for column in preferred if column in merged.columns]
    ordered.extend(column for column in merged.columns if column not in ordered)
    sort_columns = [column for column in ("Peso", "Peso v4", "Peso complementar")
                    if column in merged.columns]
    result = merged[ordered]
    if sort_columns:
        result = result.sort_values(by=sort_columns, ascending=False, na_position="last")
    return result.reset_index(drop=True)
