"""Golden da subaba Tesouro da Análise de Investimentos.

O gravador troca ``st`` e as chamadas de lacuna da view e dos dois módulos de
design e registra o que cada caso desenha. O golden foi gravado com o código
antigo, que fazia a regra dentro da view e dos designs: depois da extração para
o núcleo, o desenho e as lacunas têm de sair idênticos.

Dado sintético: o repositório é público.
"""
from __future__ import annotations

import json
import os
from contextlib import nullcontext
from pathlib import Path

import pytest

import design.portfolio_db_analysis as dda
import design.portfolio_valuations as dpv
import views.investimentos as vi

GOLDEN = Path(__file__).parent / "fixtures" / "tesouro_analise_golden.json"
GOLDEN_MODULO = Path(__file__).parent / "fixtures" / "tesouro_analise_modulo_golden.json"
_MODULOS = (vi, dpv, dda)


class _St:
    def __init__(self, log):
        self._log = log

    def _reg(self, nome, args, kwargs):
        self._log.append((nome, list(args), dict(kwargs)))

    def markdown(self, *a, **k):
        self._reg("markdown", a, k)

    def info(self, *a, **k):
        self._reg("info", a, k)

    def warning(self, *a, **k):
        self._reg("warning", a, k)

    def caption(self, *a, **k):
        self._reg("caption", a, k)

    def dataframe(self, *a, **k):
        self._reg("dataframe", a, k)

    def expander(self, *a, **k):
        self._reg("expander", a, k)
        return nullcontext()

    def columns(self, n, **k):
        self._reg("columns", (n,), k)
        return [nullcontext() for _ in range(n)]


def _gravar(monkeypatch, funcao):
    st_log, lac_log = [], []
    fake = _St(st_log)
    for mod in _MODULOS:
        monkeypatch.setattr(mod, "st", fake)
        for nome in ("aviso_lacuna", "detalhe_tecnico"):
            monkeypatch.setattr(
                mod, nome,
                (lambda n: lambda *a, **k: lac_log.append((n, list(a), dict(k))))(nome))
    retorno = funcao()
    return json.loads(json.dumps(
        {"st": st_log, "lacunas": lac_log, "retorno": retorno},
        ensure_ascii=False, default=str))


def _gravar_registros(monkeypatch, funcao):
    """Registros que chegam ao ``registrar_lacuna``: o ``modulo`` sai do frame
    de quem chamou ``aviso_lacuna``/``detalhe_tecnico``."""
    import design.lacunas as dl

    registros = []
    monkeypatch.setattr(dl, "registrar_lacuna", lambda fonte, codigo, mensagem, **k: registros.append(
        [fonte, codigo, mensagem, k.get("entidade"), k.get("modulo")]))
    fake = _St([])
    for mod in _MODULOS:
        monkeypatch.setattr(mod, "st", fake)
    funcao()
    return json.loads(json.dumps(registros, ensure_ascii=False, default=str))


def _pos(ticker, mercado, custo, pct, cotacao_fonte=None):
    p = {"ticker": ticker, "classe": "Tesouro Direto", "valor_mercado": mercado,
         "total_investido": custo, "pct_carteira": pct}
    if cotacao_fonte:
        p["cotacao_fonte"] = cotacao_fonte
    return p


_IPCA = _pos("TIPCA2029", 1100.0, 1000.0, 11.0, "curva_tesouro")
_SELIC = _pos("TSELIC2027", 2000.0, 2000.0, 20.0, "curva_tesouro")
_PRE = _pos("TPRE2028", 900.0, 1000.0, 9.0, "curva_tesouro_antiga")
_EDUCA = _pos("TEDUCA2035", 500.0, 400.0, 5.0)
_SEM_ANO = _pos("TESOURO", 300.0, 0.0, 3.0)
_TODOS = [_IPCA, _SELIC, _PRE, _EDUCA, _SEM_ANO]
_PRAZOS = [_pos("TIPCA2024", 100.0, 100.0, 1.0), _pos("TIPCA2026", 200.0, 100.0, 2.0),
           _pos("TIPCA2027", 300.0, 400.0, 3.0)]

_ANO = {"ano": 2025, "selic": 10.5, "ipca": 4.0, "juros_real_ex_ante": 6.25,
        "cambio": 5.5, "pib": 2.0}

_CASOS = {
    "kpis_misto": lambda: vi._tesouro_kpis_carteira(_TODOS),
    "kpis_negativo": lambda: vi._tesouro_kpis_carteira([_PRE]),
    "kpis_custo_zero": lambda: vi._tesouro_kpis_carteira([_SEM_ANO]),
    "por_titulo_sem_mtm": lambda: vi._tesouro_analise_por_titulo(
        _TODOS, {}, tem_mtm=False, ano_atual=2026),
    "por_titulo_com_mtm": lambda: vi._tesouro_analise_por_titulo(
        _TODOS, {"TIPCA2029": 0.05, "TPRE2028": -0.02}, tem_mtm=True, ano_atual=2026),
    "por_titulo_prazos": lambda: vi._tesouro_analise_por_titulo(
        _PRAZOS, {}, tem_mtm=False, ano_atual=2026),
    "medias_todos": lambda: dpv.render_valuations_tesouro(_TODOS, 2026),
    "medias_so_curva": lambda: dpv.render_valuations_tesouro([_IPCA, _SELIC], 2026),
    "medias_vazio": lambda: dpv.render_valuations_tesouro([], 2026),
    "macro_vazio": lambda: dda.render_db_macro({}),
    "macro_erro": lambda: dda.render_db_macro({"erro": "Falha X.", "anos": [], "atual": None}),
    "macro_um_ano": lambda: dda.render_db_macro(
        {"anos": [_ANO], "atual": _ANO, "erro": None, "fonte": "public.macro (Supabase)"}),
    "macro_varios": lambda: dda.render_db_macro({
        "anos": [
            {"ano": 2023, "selic": 12.0, "ipca": 5.0, "juros_real_ex_ante": 7.0,
             "cambio": 5.0, "pib": 3.0},
            {"ano": 2024, "selic": 11.0, "ipca": None, "juros_real_ex_ante": 6.5,
             "cambio": 5.25, "pib": 2.5},
            _ANO],
        "atual": _ANO, "erro": None}),
}


@pytest.mark.parametrize("caso", sorted(_CASOS))
def test_golden(caso, monkeypatch):
    obtido = _gravar(monkeypatch, _CASOS[caso])
    if os.environ.get("GERAR_GOLDEN_TESOURO") == "1":
        atual = json.loads(GOLDEN.read_text("utf-8")) if GOLDEN.exists() else {}
        atual[caso] = obtido
        GOLDEN.write_text(json.dumps(atual, ensure_ascii=False, indent=1, sort_keys=True),
                          "utf-8")
        pytest.skip("golden gravado")
    assert obtido == json.loads(GOLDEN.read_text("utf-8"))[caso]


@pytest.mark.parametrize("caso", sorted(_CASOS))
def test_modulo_das_lacunas_igual_ao_original(caso, monkeypatch):
    obtido = _gravar_registros(monkeypatch, _CASOS[caso])
    if os.environ.get("GERAR_GOLDEN_TESOURO_MODULO") == "1":
        atual = json.loads(GOLDEN_MODULO.read_text("utf-8")) if GOLDEN_MODULO.exists() else {}
        atual[caso] = obtido
        GOLDEN_MODULO.write_text(
            json.dumps(atual, ensure_ascii=False, indent=1, sort_keys=True), "utf-8")
        pytest.skip("golden gravado")
    assert obtido == json.loads(GOLDEN_MODULO.read_text("utf-8"))[caso]
