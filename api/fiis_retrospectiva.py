"""Aba "📈 Retrospectiva" da Seleção de FIIs na web (etapa 7d), só leitura.

Espelha ``_tab_backtest`` de ``views/fiis.py``: a validação point-in-time da
metodologia (cards, bruto × líquido, coortes, bloqueios e o alerta sobre o que
os gates não perguntam) e a retrospectiva buy-and-hold da seleção atual. As
regras e os textos moram em ``core/fii_retrospectiva.py``, o mesmo módulo que a
tela Streamlit desenha; aqui só a ordem das chamadas.

A API não grava nada. O que a tela registra como lacuna (``aviso_lacuna``) ou
detalhe técnico (``detalhe_tecnico``) vai aqui em ``avisos`` e ``detalhes``,
sem registro: quem registra é o Streamlit.
"""
from __future__ import annotations

import logging
import math
import re
from typing import Any

import core.market_read as _mr
from api.comum import proteger_logger
from api.investimentos_payload import _json_seguro
from core import fii_retrospectiva as _fre
from core.fii_methodology import METHODOLOGY_VERSION
from data_pipeline.market import fii as _fz

_log = logging.getLogger("api")
proteger_logger(_log)

MAX_FUNDOS = 60
_TOLERANCIA_SOMA = 1e-6
_TICKER = re.compile(r"^[A-Z0-9]{4,12}$")


def _detalhe(texto: str | None, codigo: str) -> dict | None:
    return {"texto": texto, "codigo": codigo} if texto else None


def montar_validacao() -> dict[str, Any]:
    """A validação point-in-time da metodologia, como a aba do Streamlit a mostra."""
    leitura = _fre.ler_validacao(_mr.load_fii_validation_status(METHODOLOGY_VERSION) or {})
    pit, excesso = leitura["pit"], leitura["excesso"]

    liquido = _fre.bloco_liquido(pit)
    if liquido is not None:
        liquido = {
            "pre_liquido": _detalhe(liquido["pre_liquido"], _fre.CODIGO_PRE_LIQUIDO),
            "titulo": liquido.get("titulo"),
            "cards": liquido.get("cards") or [],
            "legenda": liquido.get("legenda"),
            "premissas": _detalhe(liquido.get("premissas"), _fre.CODIGO_PREMISSAS),
        }

    coortes = []
    for bloco in (
        _fre.coortes_por_padrao(pit.get("curvas_por_padrao") or {}),
        _fre.coortes_por_publicacao(pit.get("curvas_por_publicacao") or {},
                                    pit.get("sensibilidade_rascunho")),
    ):
        if bloco is None:
            continue
        coortes.append({
            "cabecalho": bloco["cabecalho"],
            "coortes": bloco["coortes"],
            "detalhe": _detalhe(bloco["detalhe"], bloco["codigo"]),
            "sensibilidade": _detalhe(bloco.get("sensibilidade"),
                                      _fre.CODIGO_SENSIBILIDADE),
        })

    bloqueios = leitura["bloqueios"]
    out = {
        "titulo": _fre.TITULO_VALIDACAO,
        "cards": _fre.cards_da_validacao(leitura["status"], pit, excesso),
        "saida_de_campo": _detalhe(_fre.texto_saida_de_campo(pit),
                                   _fre.CODIGO_SAIDA_DE_CAMPO),
        "liquido": liquido,
        "coortes": coortes,
        "bloqueada": bool(bloqueios),
        "bloqueada_texto": _fre.VALIDACAO_BLOQUEADA if bloqueios else None,
        "bloqueios": (_detalhe(_fre.texto_bloqueios(bloqueios), _fre.CODIGO_BLOQUEIOS)
                      if bloqueios else None),
        "gates_atendidos": None if bloqueios else _fre.GATES_ATENDIDOS,
        "alerta": None if bloqueios else _fre.alerta_dos_gates(excesso),
        "retrospectiva": {
            "titulo": _fre.TITULO_RETROSPECTIVA,
            "sem_carteira": _fre.SEM_CARTEIRA,
        },
    }
    return _json_seguro(out)


def ler_selecao(tickers: str, pesos: str) -> dict[str, float]:
    """Seleção atual ecoada pela tela: tickers e pesos da última montagem.

    Os pesos podem somar menos de 100% (sobra em caixa); o backtest os
    normaliza, como na tela. ``ValueError`` quando a lista não é uma carteira.
    """
    nomes = [t.strip().upper() for t in tickers.split(",") if t.strip()]
    valores = [p.strip() for p in pesos.split(",") if p.strip()]
    if not nomes or len(nomes) != len(valores):
        raise ValueError("tickers e pesos precisam ter o mesmo tamanho")
    if len(nomes) > MAX_FUNDOS:
        raise ValueError(f"no máximo {MAX_FUNDOS} fundos")
    if len(set(nomes)) != len(nomes):
        raise ValueError("ticker repetido")
    selecao: dict[str, float] = {}
    for nome, texto in zip(nomes, valores):
        if not _TICKER.match(nome):
            raise ValueError("ticker inválido")
        peso = float(texto)
        if not math.isfinite(peso) or not 0.0 < peso <= 1.0:
            raise ValueError("peso fora de (0, 1]")
        selecao[nome] = peso
    if sum(selecao.values()) > 1.0 + _TOLERANCIA_SOMA:
        raise ValueError("os pesos somam mais de 100%")
    return selecao


def montar_retrospectiva(selecao: dict[str, float]) -> dict[str, Any]:
    """Retrospectiva buy-and-hold da seleção, com o IFIX (XFIX11) ao lado."""
    out: dict[str, Any] = {
        "titulo": _fre.TITULO_RETROSPECTIVA,
        "legenda": _fre.LEGENDA_RETROSPECTIVA,
        "detalhes": [_detalhe(_fre.VIES_RETROSPECTIVA, _fre.CODIGO_VIES)],
        "bench_nome": _fre.BENCH_NOME,
        "sem_serie": None,
        "avisos": [],
        "kpis": [],
        "serie": [],
        "legenda_grafico": None,
    }
    bench_nome = _fre.BENCH_NOME
    series = _mr.load_fii_series(tuple(sorted(selecao))) or {}
    bench = ((_mr.load_fii_series((_fre.BENCH_TICKER,)) or {}).get("precos") or {}).get(
        _fre.BENCH_TICKER)
    # adjusted_close já é retorno total: dividendos não entram de novo (mesma
    # chamada da tela).
    serie, met = _fz.backtest(selecao, series.get("precos") or {}, {},
                              benchmark=bench, benchmark_nome=bench_nome)
    if serie.empty:
        out["sem_serie"] = _fre.SEM_SERIE
        out["avisos"].append(_fre.LACUNA_SEM_SERIE)
        return _json_seguro(out)
    out["kpis"] = _fre.kpis_da_retrospectiva(met)
    tem_bench = bench_nome in serie.columns
    out["serie"] = [
        {"data": linha["Data"], "carteira": linha["Carteira"],
         "bench": linha[bench_nome] if tem_bench else None}
        for linha in serie.to_dict("records")
    ]
    out["legenda_grafico"] = _fre.LEGENDA_GRAFICO
    out["detalhes"].append(_detalhe(_fre.RETORNO_TOTAL, _fre.CODIGO_RETORNO_TOTAL))
    return _json_seguro(out)
