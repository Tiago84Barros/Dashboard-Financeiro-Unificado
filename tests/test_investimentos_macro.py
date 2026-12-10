"""Núcleo do cenário macro e das dependências macro (etapa 4b). Dados sintéticos."""
from __future__ import annotations

import sys
from types import SimpleNamespace

import pandas as pd
import pytest

from core import investimentos_macro as m

# ── Cópias literais do código antigo de views/investimentos.py ──────────────
_ANT_FATORES = [
    "Brasil / Risco Fiscal",
    "Selic / CDI / Juros",
    "Bolsa Brasil",
    "Câmbio / Dólar",
    "Renda Variável EUA",
    "Inflação / IPCA",
]
_ANT_COEF = {
    "ações":      [0.90, 0.20, 0.85, 0.10, 0.10, 0.30],
    "fii":        [0.85, 0.65, 0.25, 0.05, 0.05, 0.40],
    "fundo imob": [0.85, 0.65, 0.25, 0.05, 0.05, 0.40],
    "renda fixa": [0.60, 0.95, 0.05, 0.05, 0.05, 0.55],
    "tesouro":    [0.55, 0.95, 0.03, 0.03, 0.03, 0.65],
    "bdr":        [0.20, 0.10, 0.15, 0.80, 0.85, 0.10],
    "etf":        [0.20, 0.10, 0.20, 0.75, 0.80, 0.10],
    "cripto":     [0.20, 0.05, 0.15, 0.50, 0.60, 0.15],
    "default":    [0.55, 0.35, 0.35, 0.25, 0.20, 0.30],
}


def _antiga_deps(por_classe):
    if not por_classe:
        return []
    acumulado = [0.0] * len(_ANT_FATORES)
    for cls in por_classe:
        nome_lower = cls["nome"].lower()
        coefs = _ANT_COEF["default"]
        for key, vals in _ANT_COEF.items():
            if key != "default" and key in nome_lower:
                coefs = vals
                break
        w = cls["pct_carteira"] / 100
        for i, c in enumerate(coefs):
            acumulado[i] += w * c * 100
    return [{"fator": f, "exposicao": round(acumulado[i], 1)} for i, f in enumerate(_ANT_FATORES)]


def _antiga_coefs(classe):
    nome_lower = (classe or "").lower()
    for key, vals in _ANT_COEF.items():
        if key != "default" and key in nome_lower:
            return vals
    return _ANT_COEF["default"]


def _antiga_is_rf(classe):
    nome_lower = (classe or "").lower()
    return any(k in nome_lower for k in ("tesouro", "renda fixa", "fundo rf", "fundo renda fixa"))


def _antiga_label_tesouro(ticker):
    # Igual à antiga views/investimentos.py::_label_tesouro_codigo: o ano vem dos
    # dígitos do código, não dos quatro últimos caracteres.
    codigo = (ticker or "").upper().strip()
    if not codigo:
        return None
    ano = "".join(ch for ch in codigo if ch.isdigit())
    ano = ano[-4:] if len(ano) >= 4 else ""
    if codigo.startswith("TSELIC"):
        return f"Tesouro Selic {ano}".strip()
    if codigo.startswith("TIPCA"):
        return f"Tesouro IPCA+ {ano}".strip()
    if codigo.startswith("TPRE"):
        return f"Tesouro Prefixado {ano}".strip()
    if codigo.startswith("TEDUCA"):
        return f"Tesouro Educa+ {ano}".strip()
    return None


def _antiga_label(pos):
    ticker = str(pos.get("ticker") or "").upper().strip()
    nome = str(pos.get("nome") or "").strip()
    classe = str(pos.get("classe") or "")
    if "tesouro" in classe.lower():
        return _antiga_label_tesouro(ticker) or nome or ticker
    if _antiga_is_rf(classe):
        if nome and nome.upper() != ticker:
            return nome
        return ticker
    return ticker or nome


def _antiga_curto(label, max_len=48):
    texto = " ".join(str(label or "").split())
    if len(texto) <= max_len:
        return texto
    return texto[:max_len - 1].rstrip() + "..."


def _antiga_ativos(posicoes):
    rows = []
    for pos in posicoes:
        peso_pct = float(pos.get("pct_carteira") or 0)
        if peso_pct <= 0:
            continue
        coefs = _antiga_coefs(str(pos.get("classe") or ""))
        ativo_label = _antiga_label(pos)
        row = {"Ticker": pos.get("ticker"), "Ativo": ativo_label, "Rotulo": _antiga_curto(ativo_label),
               "Nome": pos.get("nome"), "Classe": pos.get("classe"), "Peso (%)": round(peso_pct, 2),
               "Valor": float(pos.get("valor_mercado") or 0)}
        for fator, coef in zip(_ANT_FATORES, coefs):
            row[fator] = round(peso_pct * float(coef), 2)
        row["Exposicao Total"] = round(sum(row[f] for f in _ANT_FATORES), 2)
        rows.append(row)
    return pd.DataFrame(rows)


def _antiga_sens(classe, fator):
    if fator not in _ANT_FATORES:
        return 0.0
    coefs = _antiga_coefs(classe)
    return round(float(coefs[_ANT_FATORES.index(fator)]) * 100, 0)


# ── Dados sintéticos ─────────────────────────────────────────────────────────
POR_CLASSE = [
    {"nome": "Ações BR", "pct_carteira": 45.0},
    {"nome": "FIIs", "pct_carteira": 20.0},
    {"nome": "Tesouro Direto", "pct_carteira": 15.0},
    {"nome": "Renda Fixa", "pct_carteira": 10.0},
    {"nome": "BDRs", "pct_carteira": 5.0},
    {"nome": "Outros", "pct_carteira": 5.0},
]
POSICOES = [
    {"ticker": "AAAA3", "nome": "Empresa A", "classe": "Ações BR", "pct_carteira": 30.0, "valor_mercado": 300.0},
    {"ticker": "BBBB4", "nome": "Empresa B", "classe": "Ações BR", "pct_carteira": 15.0, "valor_mercado": 150.0},
    {"ticker": "CCCC11", "nome": "Fundo C", "classe": "FIIs", "pct_carteira": 20.0, "valor_mercado": 200.0},
    {"ticker": "TSELIC2029", "nome": "Tesouro Selic 2029", "classe": "Tesouro Direto",
     "pct_carteira": 15.0, "valor_mercado": 150.0},
    {"ticker": "CDB001", "nome": "CDB Banco X", "classe": "Renda Fixa", "pct_carteira": 10.0, "valor_mercado": 100.0},
    {"ticker": "DDDD34", "nome": "", "classe": "BDRs", "pct_carteira": 5.0, "valor_mercado": 50.0},
    {"ticker": "ZZZZ", "nome": "Outro ativo com um nome muito comprido para caber no rótulo do gráfico",
     "classe": None, "pct_carteira": 5.0, "valor_mercado": 50.0},
    {"ticker": "VAZIO3", "nome": "Sem peso", "classe": "Ações BR", "pct_carteira": 0.0, "valor_mercado": 0.0},
    {"ticker": "NEG3", "nome": "Peso negativo", "classe": "Ações BR", "pct_carteira": -1.0, "valor_mercado": -10.0},
]


# ── Equivalência com o código antigo ─────────────────────────────────────────
def test_fatores_e_coeficientes_iguais_aos_antigos():
    assert m.FATORES == _ANT_FATORES
    assert m.COEFICIENTES == _ANT_COEF
    assert list(m.COEFICIENTES) == list(_ANT_COEF)  # a ordem decide o casamento por substring


@pytest.mark.parametrize("classe", ["Ações BR", "FIIs", "FUNDO IMOBILIÁRIO", "Renda Fixa", "Tesouro Direto",
                                    "BDRs", "ETF exterior", "cripto", "Outros", "", None, "AÇÕES"])
def test_coeficientes_da_classe_igual_ao_antigo(classe):
    assert m.coeficientes_da_classe(classe) == _antiga_coefs(classe)


def test_dependencias_iguais_as_antigas():
    assert m.dependencias_macro(POR_CLASSE) == _antiga_deps(POR_CLASSE)
    assert m.dependencias_macro([]) == []


def test_rotulos_iguais_aos_antigos():
    for pos in POSICOES:
        assert m.rotulo_ativo_macro(pos) == _antiga_label(pos)
        assert m.rotulo_curto_macro(_antiga_label(pos)) == _antiga_curto(_antiga_label(pos))
    longo = "x" * 60
    assert m.rotulo_curto_macro(longo) == _antiga_curto(longo)
    assert m.rotulo_curto_macro(longo).endswith("...")


def test_ativos_iguais_aos_antigos():
    novo = pd.DataFrame(m.dependencias_macro_ativos(POSICOES))
    antigo = _antiga_ativos(POSICOES)
    pd.testing.assert_frame_equal(novo, antigo)
    assert "VAZIO3" not in set(novo["Ticker"]) and "NEG3" not in set(novo["Ticker"])


def test_ativos_vazio():
    assert m.dependencias_macro_ativos([]) == []


@pytest.mark.parametrize("fator", _ANT_FATORES + ["fator inexistente"])
@pytest.mark.parametrize("classe", ["Ações BR", "Tesouro Direto", "Outros", None])
def test_sensibilidade_igual_a_antiga(classe, fator):
    assert m.sensibilidade_da_classe(classe, fator) == _antiga_sens(str(classe or ""), fator)


# ── Regras próprias ──────────────────────────────────────────────────────────
def test_contribuicao_soma_a_exposicao_do_fator():
    """A âncora que a tela promete: soma das contribuições == barra do fator."""
    posicoes = [p for p in POSICOES if p["pct_carteira"] > 0]
    por_classe = {}
    for p in posicoes:
        nome = p["classe"] or "Outros"
        por_classe[nome] = por_classe.get(nome, 0.0) + p["pct_carteira"]
    deps = {d["fator"]: d["exposicao"]
            for d in m.dependencias_macro([{"nome": k, "pct_carteira": v} for k, v in por_classe.items()])}
    linhas = m.dependencias_macro_ativos(posicoes)
    for fator in m.FATORES:
        assert abs(sum(linha[fator] for linha in linhas) - deps[fator]) < 0.05, fator


@pytest.mark.parametrize("v,esperado", [
    (100, ("Alta", "negativo")), (70, ("Alta", "negativo")), (69.9, ("Moderada", "alerta")),
    (50, ("Moderada", "alerta")), (49.9, ("Baixa", "info")), (0, ("Baixa", "info")),
])
def test_faixa_sensibilidade(v, esperado):
    assert m.faixa_sensibilidade(v) == esperado


@pytest.mark.parametrize("v,tom", [(12, "negativo"), (10, "negativo"), (9.99, "alerta"), (5, "alerta"),
                                   (4.99, "info"), (0, "info")])
def test_tom_contribuicao(v, tom):
    assert m.tom_contribuicao(v) == tom


def test_ranking_do_fator_decrescente_estavel_e_limitado():
    linhas = [{"Ticker": f"T{i}", "Bolsa Brasil": v} for i, v in enumerate([1.0, 5.0, 5.0, 3.0] + [0.5] * 12)]
    r = m.ranking_do_fator(linhas, "Bolsa Brasil")
    assert len(r) == 12
    assert [x["Ticker"] for x in r[:4]] == ["T1", "T2", "T3", "T0"]
    assert m.ranking_do_fator(linhas, "Bolsa Brasil", n=2) == [linhas[1], linhas[2]]


# ── Textos ───────────────────────────────────────────────────────────────────
def test_explicacao_dependencias_declara_escala_propria_e_soma():
    deps = m.dependencias_macro(POR_CLASSE)
    texto = m.explicacao_dependencias(deps)
    assert "não somam 100%" in texto and "escala própria" in texto
    soma = sum(d["exposicao"] for d in deps)
    assert f"A soma das seis barras aqui é {soma:.0f}, e isso é esperado." in texto
    assert texto.startswith("**Cada fator tem escala própria, de 0 a 100.**")


def test_alerta_concentracao():
    assert m.alerta_concentracao([{"fator": "Bolsa Brasil", "exposicao": 59.9}]) is None
    assert m.alerta_concentracao([]) is None
    deps = [{"fator": "Bolsa Brasil", "exposicao": 72.4}, {"fator": "Câmbio / Dólar", "exposicao": 72.4}]
    assert m.alerta_concentracao(deps) == (
        "⚠️ Sensibilidade alta a **Bolsa Brasil**: 72 de 100 — considere diversificar "
        "para reduzir a concentração nesse fator."
    )


def test_texto_leitura():
    assert m.texto_leitura(72.4, "Alta") == "72/100 · Alta"


def test_explicacao_ativos():
    texto = m.explicacao_ativos(41.7, "Bolsa Brasil")
    assert "**42 de 100**" in texto and "*Bolsa Brasil*" in texto
    assert "`5 × 0,60 = 3,0 p.p.`" in texto


# ── Indicadores ──────────────────────────────────────────────────────────────
class _Hist:
    def __init__(self, fechamentos):
        self._f = fechamentos
        self.empty = not fechamentos

    def __getitem__(self, chave):
        assert chave == "Close"
        return pd.Series(self._f)


def _yf_falso(valores: dict):
    def ticker(sym):
        if valores.get(sym) == "erro":
            def history(period):
                raise RuntimeError("yahoo fora")
            return SimpleNamespace(history=history)
        return SimpleNamespace(history=lambda period: _Hist(valores.get(sym, [])))
    return SimpleNamespace(Ticker=ticker)


def _sgs_falso(valores: dict, chamadas: list):
    def ultimo(codigo, janela_dias=45, timeout=8.0):
        chamadas.append((codigo, janela_dias))
        v = valores.get(codigo)
        if v == "erro":
            raise RuntimeError("sgs fora")
        return v
    return ultimo


def test_indicadores_com_todas_as_fontes(monkeypatch):
    import core.bcb_sgs as sgs
    chamadas = []
    monkeypatch.setattr(sgs, "ultimo_valor_sgs", _sgs_falso({432: 10.5, 13522: 4.25, 4389: 10.4}, chamadas))
    monkeypatch.setitem(sys.modules, "yfinance", _yf_falso({
        "USDBRL=X": [5.0, 5.123456], "^BVSP": [100000.0, 130250.004], "^GSPC": [6000.0, 6001.999]}))
    assert m.buscar_indicadores_macro() == {
        "selic": 10.5, "ipca_12m": 4.25, "cdi": 10.4,
        "usdbrl": 5.12, "ibovespa": 130250.0, "sp500": 6002.0,
    }
    assert (432, 15) in chamadas and (13522, 120) in chamadas and (4389, 15) in chamadas
    assert all(c != 1 for c, _ in chamadas)  # PTAX só como reserva


def test_cambio_cai_para_a_ptax_com_quatro_casas(monkeypatch):
    import core.bcb_sgs as sgs
    chamadas = []
    monkeypatch.setattr(sgs, "ultimo_valor_sgs", _sgs_falso({1: 5.432198}, chamadas))
    monkeypatch.setitem(sys.modules, "yfinance", _yf_falso({"USDBRL=X": "erro", "^BVSP": [], "^GSPC": "erro"}))
    dados = m.buscar_indicadores_macro()
    assert dados["usdbrl"] == 5.4322
    assert (1, 10) in chamadas
    assert dados["ibovespa"] is None and dados["sp500"] is None


def test_ultimo_fechamento_nan_usa_o_anterior(monkeypatch):
    import core.bcb_sgs as sgs
    monkeypatch.setattr(sgs, "ultimo_valor_sgs", _sgs_falso({}, []))
    monkeypatch.setitem(sys.modules, "yfinance", _yf_falso({
        "USDBRL=X": [5.0, float("nan")], "^BVSP": [float("nan")], "^GSPC": [6000.0]}))
    dados = m.buscar_indicadores_macro()
    assert dados["usdbrl"] == 5.0
    assert dados["ibovespa"] is None
    assert dados["sp500"] == 6000.0


def test_tudo_fora_do_ar_vira_none(monkeypatch):
    import core.bcb_sgs as sgs
    monkeypatch.setattr(sgs, "ultimo_valor_sgs", _sgs_falso({432: "erro", 13522: "erro", 4389: "erro", 1: "erro"}, []))
    monkeypatch.setitem(sys.modules, "yfinance", None)  # import yfinance falha
    assert m.buscar_indicadores_macro() == {k: None for k in ("selic", "ipca_12m", "cdi", "usdbrl", "ibovespa", "sp500")}


def test_indicadores_declarados_na_ordem_da_tela():
    assert [i[0] for i in m.INDICADORES_MACRO] == ["selic", "ipca_12m", "cdi", "usdbrl", "ibovespa", "sp500"]
    assert m.INDICADORES_MACRO[3] == ("usdbrl", "USD / BRL", "Câmbio atual", "info", "cambio")


def test_rotulo_gemeo_do_dashboard_geral_so_diverge_na_rf_com_codigo_numerico():
    """Gêmeo declarado: ``rotulo_ativo_macro`` x ``portfolio_position_label``.

    Iguais em tudo, menos na renda fixa sem nome próprio e com código que começa
    por dígito: lá vira "<classe> <código>", aqui fica só o código.
    """
    from core.dashboard_geral_calc import portfolio_position_label

    casos = list(POSICOES) + [
        {"ticker": "123ABC", "nome": "", "classe": "Renda Fixa"},
        {"ticker": "9XYZ", "nome": "9XYZ", "classe": "Fundo RF"},
    ]
    divergentes = []
    for pos in casos:
        if m.rotulo_ativo_macro(pos) != portfolio_position_label(pos):
            divergentes.append(pos["ticker"])
    assert divergentes == ["123ABC", "9XYZ"]
    assert m.rotulo_ativo_macro(casos[-2]) == "123ABC"
    assert portfolio_position_label(casos[-2]) == "Renda Fixa 123ABC"


def test_total_do_fator_e_a_soma_exata():
    valores = [0.1] * 10
    assert m.total_do_fator(valores) == 1.0
    assert m.total_do_fator([]) == 0.0
    assert m.total_do_fator(iter([2.5, 0.5])) == 3.0
