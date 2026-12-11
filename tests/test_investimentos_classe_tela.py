"""Golden das médias da classe e do confronto com o universo.

O gravador troca ``st`` e as chamadas de lacuna dos dois módulos de design e
registra o que cada caso desenha. O golden foi gravado com o código antigo, que
fazia a regra dentro do próprio design: depois da extração para o núcleo, o
desenho e as lacunas têm de sair idênticos.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from contextlib import nullcontext
from pathlib import Path

import pytest

import design.portfolio_db_analysis as dda
import design.portfolio_valuations as dpv
from core.portfolio_valuations import aggregate_valuations

GOLDEN = Path(__file__).parent / "fixtures" / "classe_analise_golden.json"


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

    def subheader(self, *a, **k):
        self._reg("subheader", a, k)

    def spinner(self, *a, **k):
        self._reg("spinner", a, k)
        return nullcontext()

    def columns(self, n, **k):
        self._reg("columns", (n,), k)
        return [nullcontext() for _ in range(n)]


def _gravar(monkeypatch, funcao):
    st_log, lac_log = [], []
    fake = _St(st_log)
    monkeypatch.setattr(dpv, "st", fake)
    monkeypatch.setattr(dda, "st", fake)
    for mod in (dpv, dda):
        for nome in ("aviso_lacuna", "detalhe_tecnico"):
            monkeypatch.setattr(
                mod, nome,
                (lambda n: lambda *a, **k: lac_log.append((n, list(a), dict(k))))(nome))
    monkeypatch.setattr(dpv, "_load", lambda stocks, fiis: (
        {t: _ACOES_FUND.get(t, {}) for t in stocks}
        | {t: _FII_FUND.get(t, {}) for t in fiis}, ["Fonte X"], "01/01/2026 00:00 UTC"))
    retorno = funcao()
    return json.loads(json.dumps(
        {"st": st_log, "lacunas": lac_log, "retorno": retorno},
        ensure_ascii=False, default=str))


def _pos(ticker, mercado, custo, **extra):
    return {"ticker": ticker, "valor_mercado": mercado, "total_investido": custo, **extra}


_EXT = [_pos("USAA", 1000.0, 800.0), _pos("USBB", 3000.0, 2000.0)]
_EXT_FUND = {
    "USAA": {"pe": 20.0, "roe": 10.0, "net_margin": 5.0, "ev_ebitda": 10.0},
    "USBB": {"pe": 10.0, "roe": 20.0, "net_margin": 15.0},
}
_FII = [_pos("CCCC11", 1000.0, 900.0), _pos("DDDD11", 1000.0, 900.0)]
_FII_FUND = {
    "CCCC11": {"dy": 8.0, "pvp": 1.0, "vacancia_media": 5.0, "vacancia_financ": 4.0,
               "vacancia_financ_fonte": "relatorio_gerencial",
               "vacancia_financ_ref": "2026-09-30"},
    "DDDD11": {"dy": 10.0, "pvp": 0.5},
}
_ACOES = [_pos("AAAA3", 2000.0, 1000.0), _pos("BBBB4", 2000.0, 3000.0)]
_ACOES_FUND = {
    "AAAA3": {"dy": 4.0, "pl": 10.0, "pvp": 2.0, "roe": 10.0},
    "BBBB4": {"dy": 6.0, "pl": 20.0, "pvp": 1.0, "roe": 20.0},
}
_EXT_SEM_CUSTO = [_pos("USAA", 1000.0, 0.0), _pos("USBB", 3000.0, 0.0)]
_EXT_PARCIAL = [_pos("USAA", 1000.0, 800.0),
                _pos("USBB", 3000.0, 3000.0, custo_fonte="mercado_fallback")]

_LINHAS_EXT = [
    {"ticker": "USAA", "nome": "Alfa <b>&", "score": 72.34, "classificacao": "Forte",
     "percentil": 0.8, "cobertura": 0.8, "confianca": 0.9, "badge": "sucesso"},
    {"ticker": "USBB", "nome": "Beta", "score": None, "badge": "estranho",
     "faltantes": ["a", "b", "c", "d", "e"]},
]

_CASOS = {
    "val_exterior_com_dado": lambda: dpv.render_valuations_classe("exterior", _EXT, _EXT_FUND),
    "val_exterior_sem_media": lambda: dpv.render_valuations_classe("exterior", _EXT, {}),
    "val_sem_custo": lambda: dpv.render_valuations_classe("exterior", _EXT_SEM_CUSTO, _EXT_FUND),
    "val_custo_desconhecido_parcial":
        lambda: dpv.render_valuations_classe("exterior", _EXT_PARCIAL, _EXT_FUND),
    "val_fiis_vacancia": lambda: dpv.render_valuations_classe("fiis", _FII, _FII_FUND),
    "val_acoes_colunas3":
        lambda: dpv.render_valuations_classe("acoes", _ACOES, _ACOES_FUND, colunas=3),
    "db_vazio_dict": lambda: dda.render_db_analysis("exterior", {}),
    "db_erro": lambda: dda.render_db_analysis(
        "exterior", {"erro": "Banco indisponível.", "linhas": [], "ausentes": []}),
    "db_sem_linhas": lambda: dda.render_db_analysis(
        "exterior", {"linhas": [], "ausentes": []}),
    "db_exterior": lambda: dda.render_db_analysis(
        "exterior", {"linhas": _LINHAS_EXT, "ausentes": ["USCC"]}),
    "db_acoes_sem_historico": lambda: dda.render_db_analysis(
        "acoes", {"linhas": [{"ticker": "AAAA3", "tipo": "X", "pares_tipo": 12,
                              "score": 50.0, "badge": "info"}],
                  "ausentes": [], "crescimento_apurado": False}),
    "db_fiis_sem_validacao": lambda: dda.render_db_analysis(
        "fiis", {"linhas": [
            {"ticker": "CCCC11", "tipo": "Tijolo", "score": 60.0, "badge": "sucesso",
             "status_publicacao": "validated"},
            {"ticker": "DDDD11", "tipo": "Papel", "score": 40.0, "badge": "alerta",
             "status_publicacao": "diligence_only"}],
            "ausentes": ["DDDD11"], "validacao_aplicavel": False}),
}


_CARTEIRA_BR = [
    _pos("AAAA3", 2000.0, 1000.0, classe="Ações"),
    _pos("BBBB4", 2000.0, 3000.0, classe="Ações"),
    _pos("CCCC11", 1000.0, 900.0, classe="FIIs"),
    _pos("USAA", 1000.0, 800.0, classe="Exterior", moeda="USD", pais="US"),
]
_CASOS["carteira_inteira"] = lambda: dpv.render_portfolio_valuations(_CARTEIRA_BR)
_CASOS["carteira_sem_br"] = lambda: dpv.render_portfolio_valuations(
    [_pos("USAA", 1000.0, 800.0, classe="Exterior", moeda="USD", pais="US")])
# Sem ticker e sem rótulo de classe: o original passava entidade=None.
_CASOS["db_entidade_none"] = lambda: dda.render_db_analysis("", {
    "linhas": [{"ticker": "", "nome": "Sem ticker", "score": 50.0, "badge": "info",
                "cobertura": 0.5, "confianca": 0.5, "pares_tipo": 3, "tipo": "X",
                "faltantes": ["a"]}],
    "ausentes": ["USCC"]})
_CASOS["db_erro_sem_classe"] = lambda: dda.render_db_analysis(
    "", {"erro": "Falha.", "linhas": [], "ausentes": []})


def _vacancia_direta():
    resultado = aggregate_valuations(_FII, _FII_FUND, ("vacancia_financ",))
    return dpv._nota_vacancia_financeira(_FII, _FII_FUND, resultado)


_CASOS["nota_vacancia_direta"] = _vacancia_direta


GOLDEN_MODULO = Path(__file__).parent / "fixtures" / "classe_analise_modulo_golden.json"


def _gravar_registros(monkeypatch, funcao):
    """Registros que chegam ao ``registrar_lacuna``: o ``modulo`` sai do frame
    de quem chamou ``aviso_lacuna``/``detalhe_tecnico`` e compõe a impressão
    digital da lacuna na triagem."""
    import design.lacunas as dl

    registros = []
    monkeypatch.setattr(dl, "registrar_lacuna", lambda fonte, codigo, mensagem, **k: registros.append(
        [fonte, codigo, mensagem, k.get("entidade"), k.get("modulo")]))
    fake = _St([])
    monkeypatch.setattr(dpv, "st", fake)
    monkeypatch.setattr(dda, "st", fake)
    monkeypatch.setattr(dpv, "_load", lambda stocks, fiis: (
        {t: _ACOES_FUND.get(t, {}) for t in stocks}
        | {t: _FII_FUND.get(t, {}) for t in fiis}, ["Fonte X"], "01/01/2026 00:00 UTC"))
    funcao()
    return json.loads(json.dumps(registros, ensure_ascii=False, default=str))


@pytest.mark.parametrize("caso", sorted(_CASOS))
def test_modulo_das_lacunas_igual_ao_original(caso, monkeypatch):
    obtido = _gravar_registros(monkeypatch, _CASOS[caso])
    if os.environ.get("GERAR_GOLDEN_MODULO") == "1":
        atual = json.loads(GOLDEN_MODULO.read_text("utf-8")) if GOLDEN_MODULO.exists() else {}
        atual[caso] = obtido
        GOLDEN_MODULO.write_text(
            json.dumps(atual, ensure_ascii=False, indent=1, sort_keys=True), "utf-8")
        pytest.skip("golden gravado")
    assert obtido == json.loads(GOLDEN_MODULO.read_text("utf-8"))[caso]


@pytest.mark.parametrize("caso", sorted(_CASOS))
def test_golden(caso, monkeypatch):
    obtido = _gravar(monkeypatch, _CASOS[caso])
    if os.environ.get("GERAR_GOLDEN_CLASSE") == "1":
        atual = json.loads(GOLDEN.read_text("utf-8")) if GOLDEN.exists() else {}
        atual[caso] = obtido
        GOLDEN.write_text(json.dumps(atual, ensure_ascii=False, indent=1, sort_keys=True),
                          "utf-8")
        pytest.skip("golden gravado")
    esperado = json.loads(GOLDEN.read_text("utf-8"))[caso]
    assert obtido == esperado


# ── Núcleo, direto ───────────────────────────────────────────────────────────

from core import investimentos_classe_tela as nucleo  # noqa: E402


def test_nucleo_sem_streamlit():
    codigo = ("import sys, core.investimentos_classe_tela; "
              "sys.exit(1 if 'streamlit' in sys.modules else 0)")
    raiz = Path(__file__).resolve().parent.parent
    assert subprocess.run([sys.executable, "-c", codigo], cwd=raiz).returncode == 0
    assert "streamlit" not in Path(nucleo.__file__).read_text("utf-8")


def test_valuations_indisponivel_sem_fundamento():
    d = nucleo.montar_valuations_classe("exterior", _EXT, {})
    assert d["disponivel"] is False
    assert d["grades"] == []
    assert d["info"] == "Esta análise não está disponível no momento."
    assert [x["codigo"] for x in d["lacunas"]] == [
        "tela.carteira.valuation_classe_sem_media"]


def test_valuations_cards_com_e_sem_dado():
    d = nucleo.montar_valuations_classe("exterior", _EXT, _EXT_FUND)
    assert d["disponivel"] is True and len(d["grades"]) == 2
    assert d["titulo"] == "📐 Médias de Exterior na carteira"
    cards = {c["chave"]: c["valor"] for c in d["grades"][0]["cards"]}
    assert cards["p_fcf"] == "—"
    assert cards["pe"] == f"{(1000 * 20 + 3000 * 10) / 4000:.2f}x"
    assert cards["ev_ebitda"] == "10.00x"
    assert d["grades"][0]["titulo"] == "Pelo valor de mercado"
    assert d["grades"][1]["info"] is None
    assert d["legenda"]


def test_valuations_sem_custo():
    d = nucleo.montar_valuations_classe("exterior", _EXT_SEM_CUSTO, _EXT_FUND)
    assert d["grades"][1]["cards"] == []
    assert d["grades"][1]["info"].startswith("Sem custo de aquisição conhecido")
    assert any(x["codigo"] == "tela.carteira.valuation_classe_sem_custo"
               for x in d["lacunas"])


def test_nota_vacancia_so_com_fonte():
    res = aggregate_valuations(_FII, _FII_FUND, ("vacancia_financ",))
    nota = nucleo.nota_vacancia(_FII, _FII_FUND, res)
    assert nota["tipo"] == "detalhe"
    assert nota["codigo"] == "carteira.valuation_vacancia_financeira_fonte"
    assert nucleo.nota_vacancia(_FII, {}, res) is None


def test_confronto_none_para_vazio():
    assert nucleo.montar_confronto_universo("exterior", {}) is None
    assert nucleo.montar_confronto_universo("exterior", None) is None


def test_confronto_estados():
    erro = nucleo.montar_confronto_universo("exterior", {"erro": "x"})
    assert erro["estado"] == "erro" and erro["mensagem"] and erro["linhas"] == []
    vazio = nucleo.montar_confronto_universo("exterior", {"linhas": [], "ausentes": []})
    assert vazio["estado"] == "vazio"
    assert vazio["mensagem"] == "Nenhum ativo desta classe para comparar."
    ok = nucleo.montar_confronto_universo(
        "exterior", {"linhas": _LINHAS_EXT, "ausentes": ["USCC", "USDD"]})
    assert ok["estado"] == "ok"
    assert ok["rodape"] == "Sem nota apurada: USCC, USDD."
    a, b = ok["linhas"]
    assert a["subtitulo"] == "Alfa <b>&"
    assert a["nota"] == "72.3" and a["tom"] == "positivo"
    assert b["nota"] == "—" and b["tom"] == "neutro"


def test_tom_erro_e_negativo():
    d = nucleo.montar_confronto_universo(
        "exterior", {"linhas": [{"ticker": "USAA", "badge": "erro", "score": 1}]})
    assert d["linhas"][0]["tom"] == "negativo"
    assert nucleo.TOM_DO_BADGE["erro"] == "negativo"
