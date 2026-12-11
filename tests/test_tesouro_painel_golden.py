"""Golden do painel "levar até o vencimento × vender antes" (subaba Tesouro).

O gravador troca ``st`` e as chamadas de lacuna da view, as leituras de banco
(engine, curva, cardápio, lotes, série de marcação) e o ``date.today()`` e
registra o que cada caso desenha: HTML, figuras plotly em JSON, selectbox e
caption. O golden foi gravado com o código antigo, que fazia a regra dentro da
view e do design: depois da extração para o núcleo, tudo sai idêntico.

Dado sintético: o repositório é público.
"""
from __future__ import annotations

import datetime as _dt
import json
import os
from pathlib import Path

import pandas as pd
import pytest

import core.database as _db
import core.tesouro_curva as _curva
import views.investimentos as vi
from core.tesouro_mtm import LoteTesouro, TaxaContratada
from core.tesouro_posicao import avaliar_titulo

GOLDEN = Path(__file__).parent / "fixtures" / "tesouro_painel_golden.json"

HOJE = _dt.date(2026, 10, 2)
_DATA_REAL = _dt.date


class _MetaHoje(type):
    def __instancecheck__(cls, obj):
        return isinstance(obj, _DATA_REAL)


class _Hoje(_DATA_REAL, metaclass=_MetaHoje):
    @classmethod
    def today(cls):
        return HOJE


def _lote(aplicacao, quantidade, investido, indexador, taxa):
    return LoteTesouro(
        data_aplicacao=aplicacao, quantidade=quantidade,
        preco_aplicacao=investido / quantidade, valor_investido=investido,
        taxa_contratada=TaxaContratada(indexador, taxa, f"{taxa:.2%}"),
        valor_bruto_extrato=investido * 1.1,
    )


_CARTEIRA = (
    # chave, nome, vencimento, indexador, lotes, cotação (taxa, pu), índice
    ("TPRE2028", "Tesouro Prefixado 2028", _dt.date(2028, 1, 1), "PRE",
     [(_dt.date(2024, 3, 1), 10.0, 6000.0, 0.1150),
      (_dt.date(2025, 1, 10), 5.0, 3500.0, 0.1300)], (0.1400, 800.0), 0.0),
    ("TIPCA2029", "Tesouro IPCA+ 2029", _dt.date(2029, 5, 15), "IPCA",
     [(_dt.date(2023, 6, 1), 3.0, 9000.0, 0.0600)], (0.0750, 3500.0), 0.045),
    ("TSELIC2027", "Tesouro Selic 2027", _dt.date(2027, 3, 1), "SELIC",
     [(_dt.date(2024, 8, 1), 1.0, 14000.0, 0.0010)], (0.0005, 16000.0), 0.12),
)


_CARTEIRA_AGIO = (
    _CARTEIRA[1],
    ("TPRE2028", "Tesouro Prefixado 2028", _dt.date(2028, 1, 1), "PRE",
     [(_dt.date(2024, 3, 1), 10.0, 6000.0, 0.1500)], (0.0900, 900.0), 0.0),
)


def _titulos(data_curva, *, com_curva=True, carteira=_CARTEIRA):
    titulos = []
    for chave, nome, venc, idx, lotes, (taxa, pu), indice in carteira:
        cotacao = ({"sell_rate_dec": taxa, "buy_rate_dec": taxa - 0.0010,
                    "sell_pu": pu, "base_date": data_curva}
                   if com_curva else None)
        titulos.append(avaliar_titulo(
            security_key=chave, titulo=nome, vencimento=venc, custodiante="CORRETORA X",
            report_date=_dt.date(2026, 9, 30),
            lotes=[_lote(a, q, i, idx, t) for a, q, i, t in lotes],
            cotacao=cotacao, data_avaliacao=data_curva or HOJE,
            taxa_indice=indice if com_curva else None,
        ))
    return titulos


def _serie(chave, data_curva):
    """Três cotações por título, recuando 30 dias a partir da curva."""
    if data_curva is None:
        return []
    base = {c: (t, p) for c, _n, _v, _i, _l, (t, p), _x in _CARTEIRA}[chave]
    return [{"base_date": data_curva - _dt.timedelta(days=30 * k),
             "sell_rate_dec": base[0] + 0.0020 * k, "sell_pu": base[1] * (1 - 0.01 * k)}
            for k in (2, 1, 0)]


def _ofertados(extra=()):
    return pd.DataFrame([*extra,
        {"security_key": "TPRE2031", "title_name": "Tesouro Prefixado 2031",
         "maturity_date": _dt.date(2031, 1, 1), "buy_rate_dec": 0.1350},
        {"security_key": "TPRE2026", "title_name": "Tesouro Prefixado 2026",
         "maturity_date": _dt.date(2026, 1, 1), "buy_rate_dec": 0.1500},
    ])


class _St:
    def __init__(self, log):
        self._log = log

    def markdown(self, *a, **k):
        self._log.append(("markdown", list(a), dict(k)))

    def caption(self, *a, **k):
        self._log.append(("caption", list(a), dict(k)))

    def plotly_chart(self, fig, **k):
        dados = json.loads(fig.to_json())
        dados.get("layout", {}).pop("template", None)
        self._log.append(("plotly_chart", [dados], dict(k)))

    def selectbox(self, rotulo, opcoes, index=0, **k):
        self._log.append(("selectbox", [rotulo, list(opcoes)], {"index": index, **k}))
        return list(opcoes)[index]


def _gravar(monkeypatch, *, titulos, diagnostico, data_curva, ofertas=()):
    st_log, lac_log = [], []
    monkeypatch.setattr(vi, "st", _St(st_log))
    for nome in ("aviso_lacuna", "detalhe_tecnico"):
        monkeypatch.setattr(
            vi, nome,
            (lambda n: lambda *a, **k: lac_log.append((n, list(a), dict(k))))(nome))
    monkeypatch.setattr(_db, "get_engine", lambda: object())
    monkeypatch.setattr(_curva, "curva_disponivel", lambda engine: data_curva)
    monkeypatch.setattr(_curva, "titulos_ofertados", lambda engine: _ofertados(ofertas))

    def _titulos_do_painel(engine, owner, diagnostico=None):
        if diagnostico is not None:
            diagnostico.update(diag)
        return titulos

    diag = diagnostico
    monkeypatch.setattr(vi._it, "titulos_do_painel", _titulos_do_painel)
    monkeypatch.setattr(vi, "_serie_marcacao", lambda chave, dc: _serie(chave, dc))
    monkeypatch.setattr(_dt, "date", _Hoje)
    try:
        retorno = vi._painel_tesouro_venda([], ano_atual=2026)
    finally:
        monkeypatch.setattr(_dt, "date", _DATA_REAL)
    return json.loads(json.dumps(
        {"st": st_log, "lacunas": lac_log, "retorno": retorno},
        ensure_ascii=False, default=str))


def _casos():
    curva_velha = HOJE - _dt.timedelta(days=10)
    return {
        "extrato_curva_do_dia": dict(
            titulos=_titulos(HOJE), diagnostico={"origem": "extrato"}, data_curva=HOJE),
        "movimentacao_curva_velha": dict(
            titulos=_titulos(curva_velha),
            diagnostico={"origem": "movimentacao", "sem_taxa": ["TIPCA2029"],
                         "divergentes": [("TSELIC2027", 1.0, 2.0)],
                         "ultima_movimentacao": _dt.date(2026, 9, 15)},
            data_curva=curva_velha),
        "sem_curva": dict(
            titulos=_titulos(None, com_curva=False), diagnostico={"origem": "extrato"},
            data_curva=None),
        "sem_titulos": dict(titulos=[], diagnostico={}, data_curva=HOJE),
        "agio_vender": dict(
            titulos=_titulos(HOJE, carteira=_CARTEIRA_AGIO),
            diagnostico={"origem": "extrato"}, data_curva=HOJE,
            ofertas=[{"security_key": "TPRE2032", "title_name": "Tesouro Prefixado 2032",
                      "maturity_date": _dt.date(2032, 1, 1), "buy_rate_dec": 0.2500}]),
    }


@pytest.mark.parametrize("caso", list(_casos()))
def test_painel_igual_ao_golden(monkeypatch, caso):
    obtido = _gravar(monkeypatch, **_casos()[caso])
    if os.environ.get("GRAVAR_GOLDEN") == "1":
        dados = json.loads(GOLDEN.read_text(encoding="utf-8")) if GOLDEN.exists() else {}
        dados[caso] = obtido
        GOLDEN.write_text(json.dumps(dados, ensure_ascii=False, indent=1, sort_keys=True),
                          encoding="utf-8")
    esperado = json.loads(GOLDEN.read_text(encoding="utf-8"))[caso]
    assert obtido == esperado


def test_golden_cobre_os_ramos():
    """O golden só prova algo se os casos exercitam os ramos que importam."""
    dados = json.loads(GOLDEN.read_text(encoding="utf-8"))
    assert dados["sem_titulos"]["retorno"] is False
    assert dados["sem_titulos"]["st"] == []
    codigos = {lac[2]["codigo"] for lac in dados["movimentacao_curva_velha"]["lacunas"]}
    assert codigos == {"investimentos.tesouro.lotes_da_movimentacao",
                       "tela.investimentos.tesouro_lote_sem_taxa",
                       "tela.investimentos.tesouro_lotes_divergem_da_custodia",
                       "tela.investimentos.tesouro_curva_velha"}
    assert [lac[2]["codigo"] for lac in dados["sem_curva"]["lacunas"]] == [
        "tela.investimentos.tesouro_sem_curva"]
    escolha = [c for c in dados["agio_vender"]["st"] if c[0] == "selectbox"][0]
    assert escolha[2]["index"] == 1  # o destaque não é o primeiro da carteira
    legenda = [c for c in dados["agio_vender"]["st"] if c[0] == "caption"][0]
    assert legenda[1][0].startswith("Mais vantajoso de vender hoje")
    nomes = [chamada[0] for chamada in dados["extrato_curva_do_dia"]["st"]]
    assert nomes.count("plotly_chart") == 2 and "selectbox" in nomes
