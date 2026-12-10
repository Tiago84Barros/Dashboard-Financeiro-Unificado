# App4 web, etapa 4b: Investimentos, Cenário Macro e Dependências Macro — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Levar para a web (só leitura) as três seções da aba Dashboard de Investimentos que ficaram no Streamlit depois da 4a: 🌐 Cenário Macroeconômico, 📐 Dependências Macro do Portfólio e 🧭 Ativos expostos aos fatores macro.

**Architecture:** A conta e os textos saem de `views/investimentos.py` para um módulo novo `core/investimentos_macro.py`, que a view Streamlit e a API passam a usar (função única, com teste de equivalência contra cópias literais das funções antigas). A API ganha duas rotas GET (`/api/investimentos/macro` e `/api/investimentos/dependencias`) que devolvem números crus, tom e textos prontos. O front mostra tudo com componentes do kit; a única regra no front é formatar.

**Tech Stack:** Python 3.12, FastAPI, pytest; React 19, Vite, Tailwind v4, Recharts 3, vitest.

Desenho: `docs/superpowers/specs/2026-12-14-app4-web-etapa4b-investimentos-macro-design.md` (vale como parte deste plano; onde este plano o refina, o plano governa).

Modelo a copiar: etapa 4a (`docs/superpowers/plans/2026-12-13-app4-web-etapa4a-investimentos-dashboard.md`), `api/investimentos_payload.py`, `web/src/telas/investimentos/Dashboard.tsx`.

## Global Constraints

- Worktree `C:\dev\dfu-app4-web-inv-mc` (Git Bash: `/c/dev/dfu-app4-web-inv-mc`), branch `feat/app4-web-investimentos-macro`. Nunca trocar de branch, nunca rebase, nunca push para a main.
- Python: `py -3.12` com `PYTHONIOENCODING=utf-8`. Bash perde o `cd` entre chamadas: sempre `cd /c/dev/dfu-app4-web-inv-mc && …`.
- `git add` só por caminho, nunca `-A` nem `.`. Mensagem de commit termina com a linha `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Repositório PÚBLICO: só dado sintético nos testes e fixtures (tickers como `AAAA3`, `TSELIC2029`, valores redondos). Nada de carteira, cesta ou valor real.
- A API é só GET em 127.0.0.1; nada de escrita, nada de salvar ou reconciliar.
- O front não tem regra financeira: não calcula exposição, faixa, tom nem soma. Só formata número que chega pronto.
- Formatação de número só em `web/src/lib/format.ts`; arredondamento de exibição com `Intl.NumberFormat("pt-BR", { roundingMode: "halfEven" })` (igual ao `format` do Python em empate exato). Nunca `toFixed`.
- Textos visíveis da tela vêm do Python (constantes de `core/investimentos_macro.py`) e devem sair idênticos aos do Streamlit, letra por letra.
- As três abas de ⚙️ Configurações (Mapa do App, Documentação, Grau de Confiança) NÃO mudam nesta etapa: o menu oficial continua sendo o Streamlit, e a estrutura dele não muda.
- Testes Python: `py -3.12 -m pytest tests -q`; lint Python: `ruff check .`. Front: `cd web && npx tsc -b && npm run lint && npm test && npm run build` (o lint tem três avisos conhecidos: `button.tsx`, `Filtros.tsx`, `badge.tsx`; nenhum novo).

---

### Task 1: Núcleo `core/investimentos_macro.py`

**Files:**
- Create: `core/investimentos_macro.py`
- Test: `tests/test_investimentos_macro.py`

**Interfaces:**
- Consumes: `core.dashboard_geral_calc.is_rf_ou_tesouro(classe: str) -> bool`, `core.dashboard_geral_calc.label_tesouro_codigo(ticker: str) -> str | None` (idênticas às cópias locais da view), `core.bcb_sgs.ultimo_valor_sgs(codigo: int, janela_dias: int = 45, timeout: float = 8.0) -> float | None`, `yfinance` (opcional).
- Produces (usados pelas Tasks 2 e 3):
  - `FATORES: list[str]`, `COEFICIENTES: dict[str, list[float]]`
  - `coeficientes_da_classe(classe: str | None) -> list[float]`
  - `dependencias_macro(por_classe: list[dict]) -> list[dict]` — `[{"fator": str, "exposicao": float}]`
  - `rotulo_ativo_macro(pos: dict) -> str`, `rotulo_curto_macro(label: str, max_len: int = 48) -> str`
  - `dependencias_macro_ativos(posicoes: list[dict]) -> list[dict]` — chaves `"Ticker","Ativo","Rotulo","Nome","Classe","Peso (%)","Valor"`, uma por fator, `"Exposicao Total"`
  - `faixa_sensibilidade(v: float) -> tuple[str, str]` — (rótulo, tom)
  - `sensibilidade_da_classe(classe: str | None, fator: str) -> float`
  - `tom_contribuicao(v: float) -> str`
  - `ranking_do_fator(linhas: list[dict], fator: str, n: int = 12) -> list[dict]`
  - `buscar_indicadores_macro() -> dict[str, float | None]` — chaves `selic, ipca_12m, cdi, usdbrl, ibovespa, sp500`
  - textos: `TITULO_MACRO, SUB_MACRO, FONTES_MACRO, INDICADORES_MACRO, TITULO_DEPENDENCIAS, SUB_DEPENDENCIAS, explicacao_dependencias(deps), alerta_concentracao(deps), COMO_CALCULA_DEPENDENCIAS, SEM_ALOCACAO, LEGENDA_FAIXAS, texto_leitura(exposicao, faixa), TITULO_ATIVOS, SUB_ATIVOS, explicacao_ativos(total, fator), NOTA_ATIVOS, AJUDA_PESO, AJUDA_SENSIBILIDADE, AJUDA_CONTRIBUICAO, DICA_GRAFICO_DEPENDENCIAS`

- [ ] **Step 1: Write the failing test**

Criar `tests/test_investimentos_macro.py`. As funções `_antiga_*` são cópias literais das funções que estão hoje em `views/investimentos.py` (linhas ~248–420 e ~1125–1190); elas fixam o comportamento que o núcleo tem de reproduzir.

```python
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
    t = str(ticker or "").upper().strip()
    if not t:
        return None
    ano = t[-4:]
    if t.startswith("TSELIC"):
        return f"Tesouro Selic {ano}"
    if t.startswith("TIPCA"):
        return f"Tesouro IPCA+ {ano}"
    if t.startswith("TPRE"):
        return f"Tesouro Prefixado {ano}"
    if t.startswith("TEDUCA"):
        return f"Tesouro Educa+ {ano}"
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


@pytest.mark.parametrize("classe", ["Ações BR", "FIIs", "Fundo Imobiliário", "Renda Fixa", "Tesouro Direto",
                                    "BDRs", "ETF exterior", "Cripto", "Outros", "", None, "AÇÕES"])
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


def test_tudo_fora_do_ar_vira_none(monkeypatch):
    import core.bcb_sgs as sgs
    monkeypatch.setattr(sgs, "ultimo_valor_sgs", _sgs_falso({432: "erro", 13522: "erro", 4389: "erro", 1: "erro"}, []))
    monkeypatch.setitem(sys.modules, "yfinance", None)  # import yfinance falha
    assert m.buscar_indicadores_macro() == {k: None for k in ("selic", "ipca_12m", "cdi", "usdbrl", "ibovespa", "sp500")}


def test_indicadores_declarados_na_ordem_da_tela():
    assert [i[0] for i in m.INDICADORES_MACRO] == ["selic", "ipca_12m", "cdi", "usdbrl", "ibovespa", "sp500"]
    assert m.INDICADORES_MACRO[3] == ("usdbrl", "USD / BRL", "Câmbio atual", "info", "cambio")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd /c/dev/dfu-app4-web-inv-mc && PYTHONIOENCODING=utf-8 py -3.12 -m pytest tests/test_investimentos_macro.py -q`
Expected: FAIL (`ImportError: cannot import name 'investimentos_macro'`).

- [ ] **Step 3: Write the implementation**

Criar `core/investimentos_macro.py`:

```python
"""Cenário macro e dependências macro da carteira (aba Dashboard de Investimentos).

Função única para a view Streamlit (``views/investimentos.py``) e para a API web
(``api/investimentos_payload.py``, etapa 4b). Antes moravam na view, como
``_MACRO_FATORES``, ``_MACRO_COEF``, ``_calc_dependencias_macro`` e afins.

As sensibilidades são coeficientes fixos por classe de ativo (0 a 1 por fator).
A barra de um fator é a média desses coeficientes ponderada pelo peso das
classes; a contribuição de um ativo é ``peso × coeficiente da sua classe``, e a
soma das contribuições de todos os ativos dá a barra do fator.
"""
from __future__ import annotations

from core.dashboard_geral_calc import is_rf_ou_tesouro, label_tesouro_codigo

FATORES: list[str] = [
    "Brasil / Risco Fiscal",
    "Selic / CDI / Juros",
    "Bolsa Brasil",
    "Câmbio / Dólar",
    "Renda Variável EUA",
    "Inflação / IPCA",
]

# Chaves em minúsculas (substring match contra o nome da classe em minúsculas).
# A ordem importa: vale a primeira chave contida no nome; "default" é a reserva.
COEFICIENTES: dict[str, list[float]] = {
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


def coeficientes_da_classe(classe: str | None) -> list[float]:
    nome_lower = (classe or "").lower()
    for key, vals in COEFICIENTES.items():
        if key != "default" and key in nome_lower:
            return vals
    return COEFICIENTES["default"]


def dependencias_macro(por_classe: list[dict]) -> list[dict]:
    """Exposição da carteira a cada fator, de 0 a 100 (escala própria por fator)."""
    if not por_classe:
        return []
    acumulado = [0.0] * len(FATORES)
    for cls in por_classe:
        coefs = coeficientes_da_classe(cls["nome"])
        w = cls["pct_carteira"] / 100
        for i, c in enumerate(coefs):
            acumulado[i] += w * c * 100
    return [{"fator": f, "exposicao": round(acumulado[i], 1)} for i, f in enumerate(FATORES)]


def rotulo_ativo_macro(pos: dict) -> str:
    """Rótulo do ativo no gráfico e na tabela (Tesouro pelo nome do título)."""
    ticker = str(pos.get("ticker") or "").upper().strip()
    nome = str(pos.get("nome") or "").strip()
    classe = str(pos.get("classe") or "")
    if "tesouro" in classe.lower():
        return label_tesouro_codigo(ticker) or nome or ticker
    if is_rf_ou_tesouro(classe):
        if nome and nome.upper() != ticker:
            return nome
        return ticker
    return ticker or nome


def rotulo_curto_macro(label: str, max_len: int = 48) -> str:
    """Corta o rótulo em ``max_len`` com "...".

    Não é gêmeo de ``core.dashboard_geral_calc.short_asset_label`` (30
    caracteres e "…"): são dois cortes de tela diferentes, cada um com o
    tamanho do seu gráfico.
    """
    texto = " ".join(str(label or "").split())
    if len(texto) <= max_len:
        return texto
    return texto[:max_len - 1].rstrip() + "..."


def dependencias_macro_ativos(posicoes: list[dict]) -> list[dict]:
    """Contribuição de cada posição (peso × sensibilidade da classe), em p.p., por fator."""
    linhas: list[dict] = []
    for pos in posicoes:
        peso_pct = float(pos.get("pct_carteira") or 0)
        if peso_pct <= 0:
            continue
        coefs = coeficientes_da_classe(str(pos.get("classe") or ""))
        ativo_label = rotulo_ativo_macro(pos)
        linha = {
            "Ticker": pos.get("ticker"),
            "Ativo": ativo_label,
            "Rotulo": rotulo_curto_macro(ativo_label),
            "Nome": pos.get("nome"),
            "Classe": pos.get("classe"),
            "Peso (%)": round(peso_pct, 2),
            "Valor": float(pos.get("valor_mercado") or 0),
        }
        for fator, coef in zip(FATORES, coefs):
            linha[fator] = round(peso_pct * float(coef), 2)
        linha["Exposicao Total"] = round(sum(linha[f] for f in FATORES), 2)
        linhas.append(linha)
    return linhas


def faixa_sensibilidade(v: float) -> tuple[str, str]:
    """(rótulo, tom) da faixa: 70–100 alta, 50–69 moderada, 0–49 baixa."""
    if v >= 70:
        return "Alta", "negativo"
    if v >= 50:
        return "Moderada", "alerta"
    return "Baixa", "info"


def sensibilidade_da_classe(classe: str | None, fator: str) -> float:
    """Coeficiente da classe para o fator, em 0–100 (0.0 para fator desconhecido)."""
    if fator not in FATORES:
        return 0.0
    coefs = coeficientes_da_classe(classe)
    return round(float(coefs[FATORES.index(fator)]) * 100, 0)


def tom_contribuicao(v: float) -> str:
    """Tom da barra de contribuição: ≥10 p.p. negativo, ≥5 alerta, senão info."""
    if v >= 10:
        return "negativo"
    if v >= 5:
        return "alerta"
    return "info"


def ranking_do_fator(linhas: list[dict], fator: str, n: int = 12) -> list[dict]:
    """As ``n`` maiores contribuições ao fator, em ordem decrescente (estável nos empates)."""
    return sorted(linhas, key=lambda linha: -linha[fator])[:n]


# ── Indicadores do cenário macro ─────────────────────────────────────────────
_CHAVES_MACRO = ("selic", "ipca_12m", "cdi", "usdbrl", "ibovespa", "sp500")


def buscar_indicadores_macro() -> dict[str, float | None]:
    """SELIC, IPCA 12M, CDI, câmbio, Ibovespa e S&P 500. Fonte fora do ar vira None.

    Sem valores de referência fixos: antes, a falha da fonte mostrava Selic
    14,75 ou Ibovespa 130k como se fossem atuais. Agora a tela diz
    "indisponível".

    - SELIC: série 432 do SGS (meta definida pelo Copom). A 4189 é a taxa
      efetiva, outra coisa.
    - CDI: série 4389 (CDI anualizado base 252, medido).
    - O SGS usa REST com reserva SOAP, desde que o DNS de api.bcb.gov.br
      sumiu em 03/10/2026 (ver ``core.bcb_sgs``).
    - Yahoo falha símbolo a símbolo na Streamlit Cloud (04/10/2026): cada
      símbolo tem o seu ``try``. Sem câmbio do Yahoo, a PTAX (série 1) entra
      como reserva.
    """
    dados: dict[str, float | None] = {k: None for k in _CHAVES_MACRO}
    try:
        import yfinance as yf
    except Exception:  # noqa: BLE001
        yf = None

    from core import bcb_sgs

    for codigo, chave, janela in ((432, "selic", 15), (13522, "ipca_12m", 120), (4389, "cdi", 15)):
        try:
            dados[chave] = bcb_sgs.ultimo_valor_sgs(codigo, janela_dias=janela)
        except Exception:  # noqa: BLE001
            pass

    for simbolo, chave in (("USDBRL=X", "usdbrl"), ("^BVSP", "ibovespa"), ("^GSPC", "sp500")):
        if yf is None:
            break
        try:
            hist = yf.Ticker(simbolo).history(period="5d")
            if not hist.empty:
                dados[chave] = round(float(hist["Close"].iloc[-1]), 2)
        except Exception:  # noqa: BLE001
            pass

    if dados["usdbrl"] is None:
        try:
            ptax = bcb_sgs.ultimo_valor_sgs(1, janela_dias=10)
            dados["usdbrl"] = round(ptax, 4) if ptax is not None else None
        except Exception:  # noqa: BLE001
            pass
    return dados


# ── Textos da tela (iguais aos do Streamlit) ─────────────────────────────────
TITULO_MACRO = "🌐 Cenário Macroeconômico"
SUB_MACRO = "Dados atualizados a cada 15 minutos"
FONTES_MACRO = (
    "Fontes: BCB/SGS (SELIC, IPCA, CDI; PTAX como reserva do câmbio) · Yahoo Finance "
    "(câmbio, bolsas). Fonte fora do ar aparece como indisponível, nunca como valor fixo."
)
# (chave, título, detalhe, tom, formato)
INDICADORES_MACRO: list[tuple[str, str, str, str, str]] = [
    ("selic", "SELIC", "Meta SELIC a.a.", "negativo", "percentual"),
    ("ipca_12m", "IPCA 12M", "Acumulado 12 meses", "alerta", "percentual"),
    ("cdi", "CDI", "CDI anualizado (base 252)", "alerta", "percentual"),
    ("usdbrl", "USD / BRL", "Câmbio atual", "info", "cambio"),
    ("ibovespa", "IBOVESPA", "Índice Bovespa (pts)", "positivo", "milhares"),
    ("sp500", "S&P 500", "Índice S&P 500 (pts)", "positivo", "milhares"),
]

TITULO_DEPENDENCIAS = "📐 Dependências Macro do Portfólio"
SUB_DEPENDENCIAS = (
    "Quanto a carteira reage a cada fator — seis medidas independentes, "
    "de 0 a 100 cada"
)
DICA_GRAFICO_DEPENDENCIAS = "escala própria deste fator — não é fatia da carteira"
COMO_CALCULA_DEPENDENCIAS = (
    "Como é calculado: cada classe de ativo tem uma sensibilidade fixa "
    "(0 a 1) a cada fator; a barra é a média dessas sensibilidades "
    "ponderada pelo peso das classes na carteira. Estimativa indicativa."
)
SEM_ALOCACAO = "Sem dados de alocação para calcular dependências macro."
LEGENDA_FAIXAS: list[tuple[str, str]] = [
    ("70–100 alta", "negativo"),
    ("50–69 moderada", "alerta"),
    ("0–49 baixa", "info"),
]


def explicacao_dependencias(deps: list[dict]) -> str:
    """O aviso que vem ANTES do gráfico: as barras têm escala própria e não somam 100%."""
    soma = sum(d["exposicao"] for d in deps)
    return (
        "**Cada fator tem escala própria, de 0 a 100.** As barras não são "
        "fatias da carteira e **não somam 100%**. A mesma ação brasileira "
        "reage ao mesmo tempo à Bolsa, ao risco fiscal e aos juros, então "
        "aparece em mais de uma barra. A soma das seis barras aqui é "
        f"{soma:.0f}, e isso é esperado. "
        "Leia cada barra sozinha: *“de 0 a 100, o quanto minha carteira "
        "sente este fator”*."
    )


def alerta_concentracao(deps: list[dict]) -> str | None:
    """Alerta quando o fator mais forte passa de 60 (o primeiro, nos empates)."""
    if not deps:
        return None
    fator_max = max(deps, key=lambda d: d["exposicao"])
    if fator_max["exposicao"] < 60:
        return None
    return (
        f"⚠️ Sensibilidade alta a **{fator_max['fator']}**: "
        f"{fator_max['exposicao']:.0f} de 100 — considere diversificar "
        "para reduzir a concentração nesse fator."
    )


def texto_leitura(exposicao: float, faixa: str) -> str:
    """Rótulo da barra e da coluna "Leitura por fator": "72/100 · Alta"."""
    return f"{exposicao:.0f}/100 · {faixa}"


TITULO_ATIVOS = "🧭 Ativos expostos aos fatores macro"
SUB_ATIVOS = (
    "Quanto cada posição contribui, em pontos percentuais, para a "
    "sensibilidade do fator escolhido"
)


def explicacao_ativos(total: float, fator: str) -> str:
    """Como ler os p.p., ancorado na barra do fator na seção anterior."""
    return (
        f"**Como ler os números:** cada valor é quanto o ativo contribui, em "
        f"**pontos percentuais (p.p.)**. Não é nota, nível nem ranking. "
        f"A conta é `peso do ativo na carteira × sensibilidade da classe`. "
        f"Exemplo: um ativo com 5% da carteira, numa classe de sensibilidade "
        f"60/100, contribui com `5 × 0,60 = 3,0 p.p.`. "
        f"A soma de **todos** os ativos dá "
        f"**{total:.0f} de 100**, a mesma barra de "
        f"*{fator}* no gráfico acima."
    )


NOTA_ATIVOS = (
    "Sensibilidades são coeficientes fixos por classe de ativo — a "
    "mesma tabela que alimenta as barras da seção anterior. Dois ativos "
    "da mesma classe têm a mesma sensibilidade e diferem só pelo peso."
)
AJUDA_PESO = "Participação do ativo no valor de mercado."
AJUDA_SENSIBILIDADE = (
    "O quanto a CLASSE do ativo reage a este fator, "
    "de 0 (indiferente) a 100 (reage integralmente)."
)
AJUDA_CONTRIBUICAO = (
    "Peso × sensibilidade. Somando todos os ativos "
    "resulta na sensibilidade total do fator."
)
```

Antes de seguir, confira à mão que cada texto acima bate letra por letra com o que está hoje em `views/investimentos.py` (linhas ~2276–2474 e ~1133–1247): título, subtítulo, fontes, a explicação, o alerta, o "Como é calculado", as ajudas da tabela e a nota. Se algum divergir, vale o texto da view.

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd /c/dev/dfu-app4-web-inv-mc && PYTHONIOENCODING=utf-8 py -3.12 -m pytest tests/test_investimentos_macro.py -q && ruff check core/investimentos_macro.py tests/test_investimentos_macro.py`
Expected: todos PASS; ruff sem achados.

- [ ] **Step 5: Commit**

```bash
cd /c/dev/dfu-app4-web-inv-mc && git add core/investimentos_macro.py tests/test_investimentos_macro.py && git commit -m "Investimentos: nucleo do cenario e das dependencias macro em core

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 2: A view Streamlit passa a usar o núcleo

**Files:**
- Modify: `views/investimentos.py` (constantes ~248–268; funções ~270–420, ~1125–1247, ~1348–1403; bloco macro de `_tab_dashboard` ~2276–2474)
- Modify: `tests/test_investimentos_analise_ui.py:102-106`

**Interfaces:**
- Consumes: tudo o que a Task 1 produz em `core.investimentos_macro`.
- Produces: nada novo. Os nomes antigos da view continuam existindo (os testes e outras partes da view os usam), mas delegam ao núcleo.

A regra: o Streamlit tem de mostrar exatamente o que mostrava. Esta task só troca de onde vêm a conta e os textos.

- [ ] **Step 1: Ajustar o teste que lia o texto de dentro de `_tab_dashboard`**

Em `tests/test_investimentos_analise_ui.py`, trocar `test_dependencias_macro_declaram_que_nao_somam_cem` por:

```python
def test_dependencias_macro_declaram_que_nao_somam_cem():
    from core import investimentos_macro as macro
    texto = macro.explicacao_dependencias([{"fator": "Bolsa Brasil", "exposicao": 80.0}])
    assert "não somam 100%" in texto
    assert "escala própria" in texto
    assert "_macro.explicacao_dependencias(" in inspect.getsource(inv._tab_dashboard)
```

Run: `cd /c/dev/dfu-app4-web-inv-mc && PYTHONIOENCODING=utf-8 py -3.12 -m pytest tests/test_investimentos_analise_ui.py -q`
Expected: FAIL só nesse teste (a view ainda não chama o núcleo).

- [ ] **Step 2: Importar o núcleo e trocar as constantes**

No bloco de imports de `views/investimentos.py`, junto de `from core import investimentos_painel as _painel`, acrescentar:

```python
from core import investimentos_macro as _macro
```

Trocar a definição literal de `_MACRO_FATORES` e `_MACRO_COEF` (com o comentário "# Chaves em minúsculas…") por:

```python
# Fatores e coeficientes moram em core.investimentos_macro (função única com a API web).
_MACRO_FATORES = _macro.FATORES
_MACRO_COEF = _macro.COEFICIENTES
```

- [ ] **Step 3: Trocar o corpo das funções antigas por delegação**

Substituir as definições de `_calc_dependencias_macro`, `_macro_coefs_for_class`, `_asset_display_label`, `_short_asset_label`, `_calc_dependencias_macro_ativos`, `_faixa_sensibilidade` e `_sensibilidade_da_classe` por:

```python
def _calc_dependencias_macro(por_classe: list) -> list:
    return _macro.dependencias_macro(por_classe)


def _macro_coefs_for_class(classe: str) -> list:
    return _macro.coeficientes_da_classe(classe)


def _asset_display_label(pos: dict) -> str:
    return _macro.rotulo_ativo_macro(pos)


def _short_asset_label(label: str, max_len: int = 48) -> str:
    return _macro.rotulo_curto_macro(label, max_len)


def _calc_dependencias_macro_ativos(posicoes: list) -> pd.DataFrame:
    return pd.DataFrame(_macro.dependencias_macro_ativos(posicoes))


_COR_DO_TOM_MACRO = {"negativo": _COR_NEGATIVO, "alerta": _COR_ALERTA, "info": _COR_INFO}


def _faixa_sensibilidade(v: float) -> tuple[str, str]:
    rotulo, tom = _macro.faixa_sensibilidade(v)
    return rotulo, _COR_DO_TOM_MACRO[tom]


def _sensibilidade_da_classe(classe: str, fator: str) -> float:
    return _macro.sensibilidade_da_classe(classe, fator)
```

Atenção: `_faixa_sensibilidade` e o mapa `_COR_DO_TOM_MACRO` precisam vir depois das constantes `_COR_*` (linhas ~69–75); as outras ficam onde estavam. As funções locais `_is_rf_ou_tesouro` e `_label_tesouro_codigo` só eram usadas por `_asset_display_label`: apague as duas definições locais e, para não quebrar quem as importe pelo nome, acrescente

```python
from core.dashboard_geral_calc import is_rf_ou_tesouro as _is_rf_ou_tesouro  # noqa: F401
from core.dashboard_geral_calc import label_tesouro_codigo as _label_tesouro_codigo  # noqa: F401
```

ao lado dos imports existentes de `core.dashboard_geral_calc`. Antes de apagar, rode `grep -rn "_is_rf_ou_tesouro\|_label_tesouro_codigo" --include=*.py .` e confirme que só há os usos já conhecidos.

- [ ] **Step 4: `_get_macro_dados` vira um invólucro com cache**

Manter o decorador e trocar o corpo inteiro:

```python
@user_cache_data(ttl=900)
def _get_macro_dados() -> dict:
    """Indicadores do cenário macro (núcleo em core.investimentos_macro), em cache de 15 min."""
    return _macro.buscar_indicadores_macro()
```

O comentário longo que estava no corpo antigo (sem valores fixos, série 432 × 4189, CDI 4389, SOAP, Yahoo por símbolo) já está na docstring do núcleo; não o repita aqui.

- [ ] **Step 5: Cores do gráfico de ativos pelo tom do núcleo**

Em `_fig_macro_ativos`, trocar a lista de cores (≥10 → `_COR_NEGATIVO`, ≥5 → `_COR_ALERTA`, senão `_COR_INFO`) por:

```python
cores = [_COR_DO_TOM_MACRO[_macro.tom_contribuicao(float(v))] for v in valores]
```

usando o mesmo nome de variável que a função já usa para a série de valores (leia a função e ajuste o nome; a lógica de limiares sai daqui).

- [ ] **Step 6: Textos de `_tab_dashboard` vindos do núcleo**

No bloco macro de `_tab_dashboard`, sem mudar a ordem nem os componentes Streamlit:

- `_secao_titulo_orig("🌐", "Cenário Macroeconômico", "Dados atualizados a cada 15 minutos")` → subtítulo `_macro.SUB_MACRO`.
- As seis colunas de KPI viram um laço sobre `_macro.INDICADORES_MACRO`, com os mesmos moldes de antes:

```python
_MOLDE_MACRO = {"percentual": ("{:.2f}%", 1), "cambio": ("R$ {:.4f}", 1), "milhares": ("{:,.1f}k", 1000)}
_COR_KPI_MACRO = {"negativo": _COR_NEGATIVO, "alerta": _COR_ALERTA, "info": _COR_INFO, "positivo": _COR_POSITIVO}
for col, (chave, titulo, detalhe, tom, formato) in zip(st.columns(6, gap="small"), _macro.INDICADORES_MACRO):
    molde, escala = _MOLDE_MACRO[formato]
    with col:
        st.markdown(_kpi_macro(titulo, _fmt_macro(chave, molde, escala), detalhe, _COR_KPI_MACRO[tom]),
                    unsafe_allow_html=True)
```

  (Os dois dicionários podem ficar no topo do módulo, perto de `_COR_DO_TOM_MACRO`. Mantenha `_fmt_macro` como está.)
- `detalhe_tecnico(<texto das fontes>, codigo="investimentos.macro.fontes")` → `detalhe_tecnico(_macro.FONTES_MACRO, codigo="investimentos.macro.fontes")`.
- Subtítulo de Dependências → `_macro.SUB_DEPENDENCIAS`.
- O `st.info(...)` da explicação → `st.info(_macro.explicacao_dependencias(deps), icon="📐")`.
- O bloco do `fator_max`/`st.warning` → `alerta = _macro.alerta_concentracao(deps)` e `if alerta: st.warning(alerta)`.
- Na coluna "Leitura por fator", o texto `f'{d["exposicao"]:.0f}/100 · {_faixa_sensibilidade(d["exposicao"])[0]}'` → `_macro.texto_leitura(d["exposicao"], _faixa_sensibilidade(d["exposicao"])[0])` (o HTML em volta fica igual).
- `st.caption("Como é calculado…")` → `st.caption(_macro.COMO_CALCULA_DEPENDENCIAS)`; `st.caption("Sem dados de alocação…")` → `st.caption(_macro.SEM_ALOCACAO)`.
- Subtítulo dos Ativos → `_macro.SUB_ATIVOS`.
- O `st.info(f"**Como ler os números:** …")` → `st.info(_macro.explicacao_ativos(_total_fator, fator_sel), icon="🧭")`.
- `help=` das três colunas → `_macro.AJUDA_PESO`, `_macro.AJUDA_SENSIBILIDADE`, `_macro.AJUDA_CONTRIBUICAO`.
- `st.caption("Sensibilidades são coeficientes fixos…")` → `st.caption(_macro.NOTA_ATIVOS)`.
- Em `_fig_dependencias_macro`, o texto `f"{v:.0f}/100 · {f}"` → `_macro.texto_leitura(v, f)` e a frase do hover "escala própria deste fator — não é fatia da carteira" → `_macro.DICA_GRAFICO_DEPENDENCIAS` (o teste `test_grafico_macro_usa_escala_fixa_de_zero_a_cem` procura "não é fatia da carteira" no código de `_fig_dependencias_macro`; troque esse assert por `assert "_macro.DICA_GRAFICO_DEPENDENCIAS" in corpo` e mantenha o do `"range": [0, 128]`).

- [ ] **Step 7: Rodar os testes da view e a suíte inteira**

Run: `cd /c/dev/dfu-app4-web-inv-mc && PYTHONIOENCODING=utf-8 py -3.12 -m pytest tests/test_investimentos_analise_ui.py tests/test_investimentos_macro.py -q && PYTHONIOENCODING=utf-8 py -3.12 -m pytest tests -q -x -p no:cacheprovider && ruff check .`
Expected: tudo PASS; ruff limpo.

- [ ] **Step 8: Commit**

```bash
cd /c/dev/dfu-app4-web-inv-mc && git add views/investimentos.py tests/test_investimentos_analise_ui.py && git commit -m "Investimentos (Streamlit): macro e dependencias leem o nucleo em core

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 3: API — rotas `/api/investimentos/macro` e `/api/investimentos/dependencias`

**Files:**
- Modify: `api/investimentos_payload.py`
- Modify: `api/telas/investimentos.py`
- Modify: `tests/test_investimentos_payload.py`
- Modify: `tests/test_api_investimentos_http.py`

**Interfaces:**
- Consumes: `core.investimentos_macro` (Task 1); `_carteira()` e `TelaIndisponivel` já existentes em `api/investimentos_payload.py`.
- Produces (o front da Task 5 espelha estes formatos):
  - `montar_macro() -> dict`: `{"titulo": str, "subtitulo": str, "kpis": [{"id": "macro-<chave>", "titulo", "valor": float|None, "formato": "percentual"|"cambio"|"milhares", "detalhe", "tom"}], "fontes": str, "avisos": []}`. Nunca levanta 503.
  - `montar_dependencias() -> dict`: `{"titulo", "subtitulo", "fatores": [{"fator", "exposicao", "faixa", "tom", "texto"}], "soma": float, "explicacao": str|None, "alerta": str|None, "leitura": [mesmo formato de fatores, ordem decrescente], "legenda_faixas": [{"rotulo", "tom"}], "como_calcula": str|None, "dica_grafico": str, "vazio": str|None, "ativos": None | {"titulo", "subtitulo", "fatores": [str], "fator_padrao": str, "por_fator": {fator: {"total": float, "explicacao": str, "linhas": [{"ticker", "ativo", "rotulo", "classe", "peso", "sensibilidade", "contribuicao", "tom"}]}}, "nota", "ajuda": {"peso", "sensibilidade", "contribuicao"}}, "avisos": []}`. 503 (TelaIndisponivel) quando a carteira falha.
  - `_limpar_cache_macro() -> None` (para os testes).
  - `NOTA_FIM_DA_ABA = "Correlação entre ativos ainda está no Streamlit."`

- [ ] **Step 1: Write the failing tests**

Em `tests/test_investimentos_payload.py`:

1. Acrescentar o import `from core import investimentos_macro as macro` ao lado de `from core import investimentos_painel as painel`.
2. Acrescentar uma fixture autouse no topo do arquivo (depois dos imports):

```python
@pytest.fixture(autouse=True)
def _sem_cache_macro():
    ip._limpar_cache_macro()
    yield
    ip._limpar_cache_macro()
```

3. No teste parametrizado `test_carteira_em_erro_vira_503_nas_duas_rotas`, trocar a tupla `(ip.montar_base, ip.montar_dashboard)` por `(ip.montar_base, ip.montar_dashboard, ip.montar_dependencias)`.
4. Procurar no arquivo o assert da nota antiga ("Cenário macroeconômico, dependências e correlação ainda estão no Streamlit.") e trocar pelo texto novo, `"Correlação entre ativos ainda está no Streamlit."`.
5. Acrescentar no fim:

```python
# ── Etapa 4b: cenário macro ──────────────────────────────────────────────────
_MACRO_CHEIO = {"selic": 10.5, "ipca_12m": 4.25, "cdi": 10.4, "usdbrl": 5.12, "ibovespa": 130250.0, "sp500": 6002.0}


def test_macro_monta_os_seis_kpis_na_ordem(monkeypatch):
    monkeypatch.setattr(macro, "buscar_indicadores_macro", lambda: dict(_MACRO_CHEIO))
    p = ip.montar_macro()
    assert p["titulo"] == macro.TITULO_MACRO and p["subtitulo"] == macro.SUB_MACRO
    assert p["fontes"] == macro.FONTES_MACRO and p["avisos"] == []
    assert [k["id"] for k in p["kpis"]] == ["macro-selic", "macro-ipca_12m", "macro-cdi",
                                           "macro-usdbrl", "macro-ibovespa", "macro-sp500"]
    usd = p["kpis"][3]
    assert usd == {"id": "macro-usdbrl", "titulo": "USD / BRL", "valor": 5.12, "formato": "cambio",
                   "detalhe": "Câmbio atual", "tom": "info"}
    assert p["kpis"][4]["formato"] == "milhares" and p["kpis"][0]["formato"] == "percentual"
    json.dumps(p)


def test_macro_fonte_fora_vira_none_e_nunca_503(monkeypatch):
    monkeypatch.setattr(macro, "buscar_indicadores_macro", lambda: {**_MACRO_CHEIO, "selic": None})
    assert ip.montar_macro()["kpis"][0]["valor"] is None

    def quebra():
        raise RuntimeError("tudo fora")
    ip._limpar_cache_macro()
    monkeypatch.setattr(macro, "buscar_indicadores_macro", quebra)
    assert all(k["valor"] is None for k in ip.montar_macro()["kpis"])


def test_macro_usa_cache_de_quinze_minutos(monkeypatch):
    chamadas = []

    def busca():
        chamadas.append(1)
        return dict(_MACRO_CHEIO)
    relogio = [1000.0]
    monkeypatch.setattr(macro, "buscar_indicadores_macro", busca)
    monkeypatch.setattr(ip.time, "monotonic", lambda: relogio[0])
    ip.montar_macro()
    relogio[0] += 899
    ip.montar_macro()
    assert len(chamadas) == 1
    relogio[0] += 2
    ip.montar_macro()
    assert len(chamadas) == 2


def test_macro_falha_nao_fica_em_cache(monkeypatch):
    estado = {"falha": True}

    def busca():
        if estado["falha"]:
            raise RuntimeError("fora")
        return dict(_MACRO_CHEIO)
    monkeypatch.setattr(macro, "buscar_indicadores_macro", busca)
    assert ip.montar_macro()["kpis"][0]["valor"] is None
    estado["falha"] = False
    assert ip.montar_macro()["kpis"][0]["valor"] == 10.5


# ── Etapa 4b: dependências macro ─────────────────────────────────────────────
def _carteira_macro():
    return _carteira(
        posicoes=[
            {"ticker": "AAAA3", "nome": "A", "classe": "Ações BR", "pct_carteira": 60.0, "valor_mercado": 600.0},
            {"ticker": "TSELIC2029", "nome": "T", "classe": "Tesouro Direto",
             "pct_carteira": 40.0, "valor_mercado": 400.0},
            {"ticker": "ZERO3", "nome": "Z", "classe": "Ações BR", "pct_carteira": 0.0, "valor_mercado": 0.0},
        ],
        por_classe=[
            {"nome": "Ações BR", "pct_carteira": 60.0, "valor_mercado": 600.0, "cor": None},
            {"nome": "Tesouro Direto", "pct_carteira": 40.0, "valor_mercado": 400.0, "cor": None},
        ],
    )


def test_dependencias_monta_fatores_faixas_e_textos(monkeypatch):
    _usa(monkeypatch, carteira=_carteira_macro())
    p = ip.montar_dependencias()
    deps = macro.dependencias_macro(_carteira_macro()["por_classe"])
    assert [f["fator"] for f in p["fatores"]] == macro.FATORES
    for f, d in zip(p["fatores"], deps):
        rot, tom = macro.faixa_sensibilidade(d["exposicao"])
        assert f == {"fator": d["fator"], "exposicao": d["exposicao"], "faixa": rot, "tom": tom,
                     "texto": macro.texto_leitura(d["exposicao"], rot)}
    assert p["soma"] == round(sum(d["exposicao"] for d in deps), 1)
    assert p["explicacao"] == macro.explicacao_dependencias(deps)
    assert p["alerta"] == macro.alerta_concentracao(deps)
    assert [f["exposicao"] for f in p["leitura"]] == sorted((d["exposicao"] for d in deps), reverse=True)
    assert p["legenda_faixas"] == [{"rotulo": r, "tom": t} for r, t in macro.LEGENDA_FAIXAS]
    assert p["como_calcula"] == macro.COMO_CALCULA_DEPENDENCIAS and p["vazio"] is None
    assert p["dica_grafico"] == macro.DICA_GRAFICO_DEPENDENCIAS
    assert p["titulo"] == macro.TITULO_DEPENDENCIAS and p["subtitulo"] == macro.SUB_DEPENDENCIAS
    assert p["avisos"] == []
    json.dumps(p)


def test_dependencias_ativos_por_fator(monkeypatch):
    _usa(monkeypatch, carteira=_carteira_macro())
    a = ip.montar_dependencias()["ativos"]
    deps = macro.dependencias_macro(_carteira_macro()["por_classe"])
    assert a["fatores"] == macro.FATORES
    assert a["fator_padrao"] == max(deps, key=lambda d: d["exposicao"])["fator"]
    assert set(a["por_fator"]) == set(macro.FATORES)
    bolsa = a["por_fator"]["Bolsa Brasil"]
    assert [x["ticker"] for x in bolsa["linhas"]] == ["AAAA3", "TSELIC2029"]  # ZERO3 fica de fora
    primeira = bolsa["linhas"][0]
    assert primeira == {"ticker": "AAAA3", "ativo": "AAAA3", "rotulo": "AAAA3", "classe": "Ações BR",
                        "peso": 60.0, "sensibilidade": 85.0, "contribuicao": 51.0, "tom": "negativo"}
    assert bolsa["linhas"][1]["ativo"] == "Tesouro Selic 2029"
    for fator in macro.FATORES:
        d = next(x["exposicao"] for x in deps if x["fator"] == fator)
        assert abs(a["por_fator"][fator]["total"] - d) < 0.05
        assert a["por_fator"][fator]["explicacao"] == macro.explicacao_ativos(
            sum(x[fator] for x in macro.dependencias_macro_ativos(_carteira_macro()["posicoes"])), fator)
    assert a["nota"] == macro.NOTA_ATIVOS
    assert a["ajuda"] == {"peso": macro.AJUDA_PESO, "sensibilidade": macro.AJUDA_SENSIBILIDADE,
                          "contribuicao": macro.AJUDA_CONTRIBUICAO}
    assert a["titulo"] == macro.TITULO_ATIVOS and a["subtitulo"] == macro.SUB_ATIVOS


def test_dependencias_ranking_limita_a_doze_mas_total_soma_todos(monkeypatch):
    posicoes = [{"ticker": f"T{i:02d}3", "nome": "", "classe": "Ações BR", "pct_carteira": 5.0,
                 "valor_mercado": 50.0} for i in range(20)]
    _usa(monkeypatch, carteira=_carteira(posicoes=posicoes,
                                          por_classe=[{"nome": "Ações BR", "pct_carteira": 100.0,
                                                       "valor_mercado": 1000.0, "cor": None}]))
    bolsa = ip.montar_dependencias()["ativos"]["por_fator"]["Bolsa Brasil"]
    assert len(bolsa["linhas"]) == 12
    assert bolsa["total"] == 85.0


def test_dependencias_sem_alocacao(monkeypatch):
    _usa(monkeypatch, carteira=_carteira(por_classe=[], posicoes=[]))
    p = ip.montar_dependencias()
    assert p["fatores"] == [] and p["leitura"] == [] and p["soma"] == 0
    assert p["explicacao"] is None and p["alerta"] is None and p["como_calcula"] is None
    assert p["vazio"] == macro.SEM_ALOCACAO
    assert p["ativos"] is None


def test_dependencias_sem_por_classe_mas_com_posicoes_usa_o_primeiro_fator(monkeypatch):
    _usa(monkeypatch, carteira=_carteira(por_classe=[]))
    p = ip.montar_dependencias()
    assert p["fatores"] == [] and p["ativos"]["fator_padrao"] == macro.FATORES[0]
```

Em `tests/test_api_investimentos_http.py`:

- Na parametrização da linha 23, acrescentar `("dependencias", "montar_dependencias")`.
- No `test_nao_aceita_escrita`, além das rotas que ele já testa, fazer POST em `/api/investimentos/macro` e `/api/investimentos/dependencias` e esperar 405 (siga o formato do teste existente: se ele percorre uma lista de rotas, acrescente as duas; se testa uma só, parametrize com as quatro).
- Acrescentar:

```python
def test_macro_responde_200_mesmo_com_fonte_fora(monkeypatch):
    from core import investimentos_macro as macro
    investimentos._limpar_cache_macro()
    monkeypatch.setattr(macro, "buscar_indicadores_macro", lambda: {k: None for k in
                        ("selic", "ipca_12m", "cdi", "usdbrl", "ibovespa", "sp500")})
    r = cliente.get("/api/investimentos/macro")
    investimentos._limpar_cache_macro()
    assert r.status_code == 200
    assert [k["valor"] for k in r.json()["kpis"]] == [None] * 6
```

(`investimentos` aqui é o mesmo nome que o arquivo já usa para o módulo patchado nos outros testes; se ele aponta para o módulo do router e não para `api.investimentos_payload`, importe `import api.investimentos_payload as ip` e use `ip._limpar_cache_macro()`. `cliente` é o `TestClient` que o arquivo já cria; use o nome que estiver lá.)

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd /c/dev/dfu-app4-web-inv-mc && PYTHONIOENCODING=utf-8 py -3.12 -m pytest tests/test_investimentos_payload.py tests/test_api_investimentos_http.py -q`
Expected: FAIL (`AttributeError: ... has no attribute '_limpar_cache_macro'` etc.).

- [ ] **Step 3: Write the implementation**

Em `api/investimentos_payload.py`:

Docstring do módulo → `"""Payload da tela Investimentos (etapas 4a e 4b): cabeçalho e aba Dashboard, só leitura."""`.

Imports: acrescentar `import threading` e `import time` (junto de `import logging`) e `from core import investimentos_macro as macro` (junto de `from core import investimentos_painel as painel`).

Trocar a constante:

```python
NOTA_FIM_DA_ABA = "Correlação entre ativos ainda está no Streamlit."
```

Acrescentar no fim do arquivo:

```python
# ── Etapa 4b: cenário macro ──────────────────────────────────────────────────
# O Streamlit guarda os indicadores 15 minutos (user_cache_data, ttl=900). A API
# faz o mesmo em memória do processo, com trava: só uma busca por vez, e quem
# chega durante a busca espera e lê o resultado dela. Falha não fica em cache.
_MACRO_TTL_S = 900.0
_macro_trava = threading.Lock()
_macro_cache: dict[str, Any] = {"em": None, "dados": None}


def _limpar_cache_macro() -> None:
    with _macro_trava:
        _macro_cache.update(em=None, dados=None)


def _indicadores_macro() -> dict[str, float | None]:
    with _macro_trava:
        agora = time.monotonic()
        em = _macro_cache["em"]
        if _macro_cache["dados"] is not None and em is not None and agora - em < _MACRO_TTL_S:
            return dict(_macro_cache["dados"])
        try:
            dados = macro.buscar_indicadores_macro()
        except Exception:  # noqa: BLE001
            _log.warning("Indicadores macro indisponíveis", exc_info=True)
            return {chave: None for chave, *_ in macro.INDICADORES_MACRO}
        _macro_cache.update(em=agora, dados=dict(dados))
        return dict(dados)


def montar_macro() -> dict[str, Any]:
    """Seis indicadores do cenário macro. Fonte fora do ar vira None; nunca 503."""
    dados = _indicadores_macro()
    return {
        "titulo": macro.TITULO_MACRO,
        "subtitulo": macro.SUB_MACRO,
        "kpis": [
            {"id": f"macro-{chave}", "titulo": titulo, "valor": dados.get(chave),
             "formato": formato, "detalhe": detalhe, "tom": tom}
            for chave, titulo, detalhe, tom, formato in macro.INDICADORES_MACRO
        ],
        "fontes": macro.FONTES_MACRO,
        "avisos": [],
    }


# ── Etapa 4b: dependências macro e ativos expostos ───────────────────────────
def _fator_item(d: dict) -> dict[str, Any]:
    faixa, tom = macro.faixa_sensibilidade(d["exposicao"])
    return {"fator": d["fator"], "exposicao": d["exposicao"], "faixa": faixa, "tom": tom,
            "texto": macro.texto_leitura(d["exposicao"], faixa)}


def _ativos_expostos(linhas: list[dict], deps: list[dict]) -> dict[str, Any] | None:
    if not linhas:
        return None
    fator_padrao = macro.FATORES[0]
    if deps:
        nome = max(deps, key=lambda d: d["exposicao"])["fator"]
        if nome in macro.FATORES:
            fator_padrao = nome
    por_fator: dict[str, Any] = {}
    for fator in macro.FATORES:
        total = sum(linha[fator] for linha in linhas)
        por_fator[fator] = {
            "total": round(total, 2),
            "explicacao": macro.explicacao_ativos(total, fator),
            "linhas": [
                {"ticker": linha["Ticker"], "ativo": linha["Ativo"], "rotulo": linha["Rotulo"],
                 "classe": linha["Classe"], "peso": linha["Peso (%)"],
                 "sensibilidade": macro.sensibilidade_da_classe(linha["Classe"], fator),
                 "contribuicao": linha[fator], "tom": macro.tom_contribuicao(linha[fator])}
                for linha in macro.ranking_do_fator(linhas, fator)
            ],
        }
    return {
        "titulo": macro.TITULO_ATIVOS,
        "subtitulo": macro.SUB_ATIVOS,
        "fatores": list(macro.FATORES),
        "fator_padrao": fator_padrao,
        "por_fator": por_fator,
        "nota": macro.NOTA_ATIVOS,
        "ajuda": {"peso": macro.AJUDA_PESO, "sensibilidade": macro.AJUDA_SENSIBILIDADE,
                  "contribuicao": macro.AJUDA_CONTRIBUICAO},
    }


def montar_dependencias() -> dict[str, Any]:
    """Dependências macro da carteira e a contribuição de cada ativo. Carteira fora → 503."""
    carteira = _carteira()
    deps = macro.dependencias_macro(carteira.get("por_classe") or [])
    fatores = [_fator_item(d) for d in deps]
    linhas = macro.dependencias_macro_ativos(carteira.get("posicoes") or [])
    return {
        "titulo": macro.TITULO_DEPENDENCIAS,
        "subtitulo": macro.SUB_DEPENDENCIAS,
        "fatores": fatores,
        "soma": round(sum(d["exposicao"] for d in deps), 1),
        "explicacao": macro.explicacao_dependencias(deps) if deps else None,
        "alerta": macro.alerta_concentracao(deps),
        "leitura": sorted(fatores, key=lambda f: -f["exposicao"]),
        "legenda_faixas": [{"rotulo": r, "tom": t} for r, t in macro.LEGENDA_FAIXAS],
        "como_calcula": macro.COMO_CALCULA_DEPENDENCIAS if deps else None,
        "dica_grafico": macro.DICA_GRAFICO_DEPENDENCIAS,
        "vazio": None if deps else macro.SEM_ALOCACAO,
        "ativos": _ativos_expostos(linhas, deps),
        "avisos": [],
    }
```

(Se `Any` ainda não estiver importado de `typing` no arquivo, ele já está: `from typing import Any`.)

Em `api/telas/investimentos.py`:

```python
"""Rotas da tela Investimentos (etapas 4a e 4b), só GET."""
from fastapi import APIRouter

from api.investimentos_payload import montar_base, montar_dashboard, montar_dependencias, montar_macro

router = APIRouter(prefix="/api")


@router.get("/investimentos/base")
def base() -> dict:
    return montar_base()


@router.get("/investimentos/dashboard")
def dashboard() -> dict:
    return montar_dashboard()


@router.get("/investimentos/macro")
def macro() -> dict:
    return montar_macro()


@router.get("/investimentos/dependencias")
def dependencias() -> dict:
    return montar_dependencias()
```

(Mantenha a formatação e as linhas em branco do arquivo atual; o importante é o import e as duas rotas novas. O teste HTTP faz `monkeypatch.setattr(investimentos, montador, quebra)` no módulo do router, por isso as rotas chamam o nome importado no módulo.)

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd /c/dev/dfu-app4-web-inv-mc && PYTHONIOENCODING=utf-8 py -3.12 -m pytest tests/test_investimentos_payload.py tests/test_api_investimentos_http.py tests/test_investimentos_macro.py -q && ruff check api tests`
Expected: tudo PASS; ruff limpo.

- [ ] **Step 5: Commit**

```bash
cd /c/dev/dfu-app4-web-inv-mc && git add api/investimentos_payload.py api/telas/investimentos.py tests/test_investimentos_payload.py tests/test_api_investimentos_http.py && git commit -m "API Investimentos: rotas de cenario macro e dependencias macro

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 4: Kit — código em `TextoSimples`, câmbio e milhares, `GraficoBarrasFaixa`, ajuda e cabeçalho fixo na `Tabela`

**Files:**
- Modify: `web/src/kit/TextoSimples.tsx`
- Modify: `web/src/lib/format.ts`
- Create: `web/src/kit/GraficoBarrasFaixa.tsx`
- Modify: `web/src/kit/Tabela.tsx`
- Test: `web/src/kit/Kit.macro.test.tsx` (novo)

**Interfaces:**
- Consumes: `corDoTom(t: Tom)` de `@/lib/tons`; `useMenosMovimento` de `@/hooks/useMenosMovimento`; `Tom` de `@/types`; `comContainerFixo` de `@/test/recharts`.
- Produces (usados pela Task 5):
  - `TextoSimples` passa a mostrar `` `trecho` `` como `<code>`.
  - `format.ts`: `cambio(v: number | null | undefined): string` ("R$ 5,1235"), `milhares(v: number | null | undefined): string` ("130,2k"), `casasFixas(v: number | null | undefined, casas: number): string` ("3,00").
  - `GraficoBarrasFaixa({ rotulo, dados: { nome: string; valor: number; tom: Tom; texto: string }[], dominio?: [number, number], marcas?: number[], dica?: string, maxCaracteres?: number, larguraCategoria?: number, altura?: number })`.
  - `Tabela`: `Coluna.ajuda?: string` (vira `title` do botão do cabeçalho) e prop `alturaMax?: number` (rolagem vertical com cabeçalho fixo).

- [ ] **Step 1: Write the failing tests**

Criar `web/src/kit/Kit.macro.test.tsx`:

```tsx
import { render, screen } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"
import { cambio, casasFixas, milhares } from "@/lib/format"
import { GraficoBarrasFaixa } from "./GraficoBarrasFaixa"
import { Tabela } from "./Tabela"
import { TextoSimples } from "./TextoSimples"

vi.mock("recharts", async (original) => {
  const { comContainerFixo } = await import("@/test/recharts")
  return comContainerFixo(await original<typeof import("recharts")>())
})

const n = (s: string | null) => (s ?? "").replace(/[\u00a0\u202f]/g, " ")

function semAnimacao() {
  vi.stubGlobal("matchMedia", (q: string) => ({
    matches: q.includes("reduce"), media: q, onchange: null,
    addEventListener: () => {}, removeEventListener: () => {}, addListener: () => {}, removeListener: () => {},
    dispatchEvent: () => false,
  }))
}

afterEach(() => vi.unstubAllGlobals())

describe("format: câmbio, milhares e casas fixas", () => {
  it("câmbio com quatro casas em pt-BR", () => {
    expect(n(cambio(5.12345))).toBe("R$ 5,1234")   // empate exato? não: 5.12345 é binário abaixo; confere o Python
    expect(n(cambio(5.4322))).toBe("R$ 5,4322")
    expect(cambio(null)).toBe("N/D")
  })
  it("milhares divide por mil, uma casa, meio-par como o Python", () => {
    expect(n(milhares(130250))).toBe("130,2k")
    expect(n(milhares(130350))).toBe("130,4k")
    expect(n(milhares(1234567))).toBe("1.234,6k")
    expect(milhares(undefined)).toBe("N/D")
  })
  it("casas fixas", () => {
    expect(casasFixas(3, 2)).toBe("3,00")
    expect(casasFixas(62.5, 0)).toBe("62")
    expect(casasFixas(null, 2)).toBe("N/D")
  })
})

describe("TextoSimples com código", () => {
  it("crase vira <code>, sem HTML injetado", () => {
    const { container } = render(<TextoSimples texto={"A conta é `peso × sensibilidade` e **negrito** <b>x</b>"} />)
    expect(container.querySelector("code")?.textContent).toBe("peso × sensibilidade")
    expect(container.querySelector("strong")?.textContent).toBe("negrito")
    expect(container.querySelector("b")).toBeNull()
  })
})

describe("GraficoBarrasFaixa", () => {
  const dados = [
    { nome: "Bolsa Brasil", valor: 72, tom: "negativo" as const, texto: "72/100 · Alta" },
    { nome: "Câmbio / Dólar", valor: 20, tom: "info" as const, texto: "20/100 · Baixa" },
  ]
  it("uma barra por item, com o texto pronto ao lado", () => {
    semAnimacao()
    const { container } = render(<GraficoBarrasFaixa rotulo="Dependências" dados={dados} dominio={[0, 128]} marcas={[0, 25, 50, 75, 100]} />)
    expect(screen.getByRole("img", { name: "Dependências" })).toBeInTheDocument()
    expect(container.querySelectorAll(".recharts-bar-rectangle").length).toBe(2)
    expect(container.textContent).toContain("72/100 · Alta")
    expect(container.textContent).toContain("20/100 · Baixa")
  })
  it("cor da barra vem do tom", () => {
    semAnimacao()
    const { container } = render(<GraficoBarrasFaixa rotulo="D" dados={dados} />)
    const cores = [...container.querySelectorAll(".recharts-bar-rectangle path")].map((p) => p.getAttribute("fill"))
    expect(cores).toEqual(["var(--cor-negativo)", "var(--cor-info)"])
  })
  it("rótulo longo é cortado no eixo", () => {
    semAnimacao()
    const longo = { nome: "Um nome de ativo bem comprido que não cabe", valor: 3, tom: "info" as const, texto: "3,00 p.p." }
    const { container } = render(<GraficoBarrasFaixa rotulo="A" dados={[longo]} maxCaracteres={10} />)
    expect(container.textContent).toContain("Um nome d…")
  })
  it("vazio", () => {
    render(<GraficoBarrasFaixa rotulo="V" dados={[]} />)
    expect(screen.getByText("Sem dados para mostrar.")).toBeInTheDocument()
  })
})

describe("Tabela com ajuda e cabeçalho fixo", () => {
  type L = { id: string; v: number }
  const colunas = [
    { chave: "id", rotulo: "Ativo", valor: (l: L) => l.id },
    { chave: "v", rotulo: "Peso", valor: (l: L) => l.v, ajuda: "Participação do ativo." },
  ]
  it("ajuda vira title no cabeçalho", () => {
    render(<Tabela rotulo="T" colunas={colunas} linhas={[{ id: "a", v: 1 }]} idLinha={(l) => l.id} />)
    expect(screen.getByRole("button", { name: "Peso" })).toHaveAttribute("title", "Participação do ativo.")
    expect(screen.getByRole("button", { name: "Ativo" })).not.toHaveAttribute("title")
  })
  it("alturaMax liga a rolagem e fixa o cabeçalho", () => {
    const { container } = render(<Tabela rotulo="T" colunas={colunas} linhas={[{ id: "a", v: 1 }]} idLinha={(l) => l.id} alturaMax={300} />)
    const caixa = container.firstElementChild as HTMLElement
    expect(caixa.style.maxHeight).toBe("300px")
    expect(container.querySelector("thead")?.className).toContain("sticky")
  })
})
```

Ajuste o primeiro caso de `cambio` depois de conferir no Python: rode `py -3.12 -c "print('R$ {:.4f}'.format(5.12345))"` e use no teste exatamente a saída (trocando o ponto por vírgula). O objetivo do caso é provar que o front arredonda igual ao Python; o comentário da linha some.

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd /c/dev/dfu-app4-web-inv-mc/web && npx vitest run src/kit/Kit.macro.test.tsx`
Expected: FAIL (módulos e exports inexistentes).

- [ ] **Step 3: Implement**

`web/src/lib/format.ts` — acrescentar depois de `decimal`:

```ts
// Meio-par ("halfEven") arredonda o empate exato como o format do Python:
// 130,25 → "130,2". Sem isso, o Intl arredonda o empate para cima.
const meioPar = (casas: number) =>
  new Intl.NumberFormat("pt-BR", {
    minimumFractionDigits: casas, maximumFractionDigits: casas, roundingMode: "halfEven",
  } as Intl.NumberFormatOptions)
const CAMBIO = meioPar(4)
const MILHARES = meioPar(1)
const CASAS = new Map<number, Intl.NumberFormat>()

/** Câmbio com quatro casas: "R$ 5,1234". */
export function cambio(v: number | null | undefined): string {
  return valido(v) ? `R$ ${CAMBIO.format(v)}` : ND
}

/** Pontos de índice em milhares, uma casa: 130250 → "130,2k". */
export function milhares(v: number | null | undefined): string {
  return valido(v) ? `${MILHARES.format(v / 1000)}k` : ND
}

/** Número com `casas` decimais fixas, meio-par: (3, 2) → "3,00". */
export function casasFixas(v: number | null | undefined, casas: number): string {
  if (!valido(v)) return ND
  let f = CASAS.get(casas)
  if (!f) {
    f = meioPar(casas)
    CASAS.set(casas, f)
  }
  return f.format(v)
}
```

`web/src/kit/TextoSimples.tsx` — trocar a função `Inline` por:

```tsx
function Inline({ texto }: { texto: string }) {
  return (
    <>
      {texto.split(/(\*\*[^*]+\*\*|\*[^*]+\*|`[^`]+`)/g).map((p, i) => {
        if (p.length > 4 && p.startsWith("**") && p.endsWith("**")) return <strong key={i}>{p.slice(2, -2)}</strong>
        if (p.length > 2 && p.startsWith("*") && p.endsWith("*")) return <em key={i}>{p.slice(1, -1)}</em>
        if (p.length > 2 && p.startsWith("`") && p.endsWith("`")) {
          return (
            <code key={i} className="rounded px-1 text-[0.85em]" style={{ background: "var(--borda)" }}>
              {p.slice(1, -1)}
            </code>
          )
        }
        return <Fragment key={i}>{p}</Fragment>
      })}
    </>
  )
}
```

e a docstring do componente: `/** Texto simples (negrito, itálico, código, listas) como elementos React. Nunca injeta HTML. */`

Criar `web/src/kit/GraficoBarrasFaixa.tsx`:

```tsx
import { Bar, BarChart, CartesianGrid, Cell, LabelList, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts"
import { useMenosMovimento } from "@/hooks/useMenosMovimento"
import { corDoTom } from "@/lib/tons"
import type { Tom } from "@/types"

export interface BarraFaixa { nome: string; valor: number; tom: Tom; texto: string }

interface Props {
  rotulo: string
  dados: BarraFaixa[]
  /** Eixo fixo (ex.: [0, 128] para deixar espaço ao texto depois de 100). Sem ele, 0 a 130% do maior valor. */
  dominio?: [number, number]
  marcas?: number[]
  /** Frase extra no passar do mouse. */
  dica?: string
  maxCaracteres?: number
  larguraCategoria?: number
  altura?: number
}

const cortar = (s: string, max: number) => (s.length <= max ? s : `${s.slice(0, max - 1).trimEnd()}…`)

function Dica({ active, payload, dica }: { active?: boolean; payload?: { payload: BarraFaixa }[]; dica?: string }) {
  if (!active || !payload?.length) return null
  const b = payload[0].payload
  return (
    <div className="rounded-md border px-3 py-2 text-xs shadow"
         style={{ background: "var(--cartao)", borderColor: "var(--borda)", color: "var(--texto)" }}>
      <div className="font-semibold">{b.nome}</div>
      <div style={{ color: corDoTom(b.tom) }}>{b.texto}</div>
      {dica && <div style={{ color: "var(--texto-suave)" }}>{dica}</div>}
    </div>
  )
}

/** Barras horizontais, uma cor por tom e o texto pronto (vindo da API) ao lado de cada barra. */
export function GraficoBarrasFaixa({ rotulo, dados, dominio, marcas, dica, maxCaracteres = 28, larguraCategoria = 170, altura }: Props) {
  const menosMovimento = useMenosMovimento()
  if (dados.length === 0) return <p style={{ color: "var(--texto-suave)" }}>Sem dados para mostrar.</p>
  const maior = Math.max(...dados.map((d) => d.valor), 0)
  const eixo: [number, number] = dominio ?? [0, maior > 0 ? maior * 1.3 : 1]
  return (
    <div role="img" aria-label={rotulo} style={{ height: altura ?? Math.max(220, 32 * dados.length + 60) }}>
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={dados} layout="vertical" margin={{ top: 4, right: 12, bottom: 4, left: 4 }}>
          <CartesianGrid horizontal={false} stroke="var(--borda)" />
          <XAxis type="number" domain={eixo} ticks={marcas} allowDataOverflow tick={{ fill: "var(--texto-suave)", fontSize: 11 }} />
          <YAxis type="category" dataKey="nome" width={larguraCategoria} interval={0}
                 tickFormatter={(s: string) => cortar(s, maxCaracteres)} tick={{ fill: "var(--texto)", fontSize: 12 }} />
          <Tooltip cursor={{ fill: "var(--borda)", opacity: 0.3 }} content={<Dica dica={dica} />} />
          <Bar dataKey="valor" isAnimationActive={!menosMovimento} radius={[0, 4, 4, 0]}>
            {dados.map((d) => <Cell key={d.nome} fill={corDoTom(d.tom)} />)}
            <LabelList dataKey="texto" position="right" style={{ fill: "var(--texto)", fontSize: 11 }} />
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}
```

Se o tipo de `content={<Dica … />}` ou de `tickFormatter` não passar no `npx tsc -b` com o Recharts 3.11, ajuste só a tipagem (por exemplo `content={(p) => <Dica {...(p as object)} dica={dica} />}`), sem mudar o comportamento. Se o teste "cor da barra vem do tom" não achar `path` dentro de `.recharts-bar-rectangle`, leia o DOM gerado (`container.innerHTML`) e aponte o seletor para o elemento que carrega o `fill` da barra; a afirmação (cores na ordem dos dados) não muda.

`web/src/kit/Tabela.tsx`:

1. Em `Coluna<L>`, acrescentar `/** Explicação curta da coluna (aparece ao passar o mouse no cabeçalho). */ ajuda?: string`.
2. Em `Props<L>`, acrescentar `/** Altura máxima em px: a tabela rola por dentro e o cabeçalho fica fixo. */ alturaMax?: number`.
3. Desestruturar `alturaMax` na assinatura do componente.
4. Trocar o `<div className="overflow-x-auto">` por

```tsx
<div className={alturaMax ? "overflow-auto" : "overflow-x-auto"} style={alturaMax ? { maxHeight: alturaMax } : undefined}>
```

5. Trocar `<thead>` por

```tsx
<thead className={alturaMax ? "sticky top-0 z-10" : undefined} style={alturaMax ? { background: "var(--cartao)" } : undefined}>
```

6. No `<button>` do cabeçalho, acrescentar `title={c.ajuda}`.

- [ ] **Step 4: Run tests and checks**

Run: `cd /c/dev/dfu-app4-web-inv-mc/web && npx vitest run src/kit && npx tsc -b && npm run lint`
Expected: PASS; lint só com os três avisos conhecidos.

- [ ] **Step 5: Commit**

```bash
cd /c/dev/dfu-app4-web-inv-mc && git add web/src/kit/TextoSimples.tsx web/src/lib/format.ts web/src/kit/GraficoBarrasFaixa.tsx web/src/kit/Tabela.tsx web/src/kit/Kit.macro.test.tsx && git commit -m "Kit web: barras por faixa, cambio e milhares, codigo no texto, ajuda na tabela

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 5: Tela — seções Macro, Dependências e Ativos expostos no Dashboard de Investimentos

**Files:**
- Modify: `web/src/telas/investimentos/tipos.ts`
- Modify: `web/src/telas/investimentos/api.ts`
- Modify: `web/src/telas/investimentos/valorKpi.ts`
- Create: `web/src/telas/investimentos/Macro.tsx`
- Create: `web/src/telas/investimentos/Macro.test.tsx`
- Modify: `web/src/telas/investimentos/Dashboard.tsx`
- Modify: `web/src/telas/investimentos/Dashboard.test.tsx`
- Modify: `web/src/telas/investimentos/Tela.test.tsx`
- Modify: `web/src/test/investimentos.ts`

**Interfaces:**
- Consumes: formatos da Task 3 (`montar_macro`, `montar_dependencias`); kit da Task 4 (`GraficoBarrasFaixa`, `Tabela` com `ajuda`/`alturaMax`, `TextoSimples` com código, `cambio`, `milhares`, `casasFixas`); `KpiCard`, `CarregaDados`, `Secao`, `Cartao`, `Avisos`, `corDoTom`.
- Produces: `<Macro />` (exportado de `Macro.tsx`), mostrado no Dashboard depois de Distribuição; fixtures `macroInvFixture` e `depsInvFixture`.

- [ ] **Step 1: Tipos, API e valorKpi**

`tipos.ts` — trocar a linha do `FormatoKpi` e acrescentar no fim:

```ts
export type FormatoKpi = "moeda" | "moeda_sinal" | "percentual" | "inteiro" | "cambio" | "milhares"
```

```ts
// ── Etapa 4b ──
export interface MacroInvest { titulo: string; subtitulo: string; kpis: KpiInvest[]; fontes: string; avisos: string[] }
export interface FatorDep { fator: string; exposicao: number; faixa: string; tom: Tom; texto: string }
export interface LinhaAtivoMacro {
  ticker: string | null; ativo: string; rotulo: string; classe: string | null
  peso: number; sensibilidade: number; contribuicao: number; tom: Tom
}
export interface AtivosMacro {
  titulo: string; subtitulo: string; fatores: string[]; fator_padrao: string
  por_fator: Record<string, { total: number; explicacao: string; linhas: LinhaAtivoMacro[] }>
  nota: string; ajuda: { peso: string; sensibilidade: string; contribuicao: string }
}
export interface DependenciasInvest {
  titulo: string; subtitulo: string
  fatores: FatorDep[]; soma: number; explicacao: string | null; alerta: string | null
  leitura: FatorDep[]; legenda_faixas: { rotulo: string; tom: Tom }[]
  como_calcula: string | null; dica_grafico: string; vazio: string | null
  ativos: AtivosMacro | null; avisos: string[]
}
```

`api.ts`:

```ts
import { buscarJson } from "@/lib/api"
import type { BaseInvest, DashboardInvest, DependenciasInvest, MacroInvest } from "./tipos"

const RAIZ = "/api/investimentos"

export const buscarBase = () => buscarJson<BaseInvest>(`${RAIZ}/base`)
export const buscarDashboard = () => buscarJson<DashboardInvest>(`${RAIZ}/dashboard`)
export const buscarMacro = () => buscarJson<MacroInvest>(`${RAIZ}/macro`)
export const buscarDependencias = () => buscarJson<DependenciasInvest>(`${RAIZ}/dependencias`)
```

`valorKpi.ts`:

```ts
import { cambio, milhares, moeda } from "@/lib/format"
import type { KpiInvest } from "./tipos"

/** Só apresentação: o número e o detalhe chegam prontos da API. `nulo` é o texto de valor ausente. */
export function valorKpi(k: KpiInvest, nulo = "—"): string {
  const v = k.valor
  if (v === null) return nulo
  if (k.formato === "moeda") return moeda(v)
  if (k.formato === "moeda_sinal") return (v >= 0 ? "+" : "") + moeda(v)
  if (k.formato === "percentual") return v.toLocaleString("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + "%"
  if (k.formato === "cambio") return cambio(v)
  if (k.formato === "milhares") return milhares(v)
  return String(v)
}
```

- [ ] **Step 2: Fixtures**

Em `web/src/test/investimentos.ts`: trocar `nota` de `dashInvFixture` por `"Correlação entre ativos ainda está no Streamlit."`; acrescentar `MacroInvest, DependenciasInvest` ao import de tipos (siga o import que o arquivo já tem de `@/telas/investimentos/tipos`) e acrescentar antes de `mockarApi`:

```ts
export const macroInvFixture: MacroInvest = {
  titulo: "🌐 Cenário Macroeconômico",
  subtitulo: "Dados atualizados a cada 15 minutos",
  kpis: [
    { id: "macro-selic", titulo: "SELIC", valor: 10.5, formato: "percentual", detalhe: "Meta SELIC a.a.", tom: "negativo" },
    { id: "macro-ipca_12m", titulo: "IPCA 12M", valor: 4.25, formato: "percentual", detalhe: "Acumulado 12 meses", tom: "alerta" },
    { id: "macro-cdi", titulo: "CDI", valor: null, formato: "percentual", detalhe: "CDI anualizado (base 252)", tom: "alerta" },
    { id: "macro-usdbrl", titulo: "USD / BRL", valor: 5.4322, formato: "cambio", detalhe: "Câmbio atual", tom: "info" },
    { id: "macro-ibovespa", titulo: "IBOVESPA", valor: 130250, formato: "milhares", detalhe: "Índice Bovespa (pts)", tom: "positivo" },
    { id: "macro-sp500", titulo: "S&P 500", valor: 6002, formato: "milhares", detalhe: "Índice S&P 500 (pts)", tom: "positivo" },
  ],
  fontes: "Fontes: BCB/SGS (SELIC, IPCA, CDI; PTAX como reserva do câmbio) · Yahoo Finance (câmbio, bolsas). Fonte fora do ar aparece como indisponível, nunca como valor fixo.",
  avisos: [],
}

const fator = (f: string, e: number, faixa: string, tom: "negativo" | "alerta" | "info") =>
  ({ fator: f, exposicao: e, faixa, tom, texto: `${e.toFixed(0)}/100 · ${faixa}` })
// (toFixed só para montar a fixture; o texto real vem do Python.)
const fatoresFixture = [
  fator("Brasil / Risco Fiscal", 76, "Alta", "negativo"),
  fator("Selic / CDI / Juros", 50, "Moderada", "alerta"),
  fator("Bolsa Brasil", 52.2, "Moderada", "alerta"),
  fator("Câmbio / Dólar", 7.2, "Baixa", "info"),
  fator("Renda Variável EUA", 7.2, "Baixa", "info"),
  fator("Inflação / IPCA", 44, "Baixa", "info"),
]

export const depsInvFixture: DependenciasInvest = {
  titulo: "📐 Dependências Macro do Portfólio",
  subtitulo: "Quanto a carteira reage a cada fator — seis medidas independentes, de 0 a 100 cada",
  fatores: fatoresFixture,
  soma: 236.6,
  explicacao: "**Cada fator tem escala própria, de 0 a 100.** As barras não são fatias da carteira e **não somam 100%**.",
  alerta: "⚠️ Sensibilidade alta a **Brasil / Risco Fiscal**: 76 de 100 — considere diversificar para reduzir a concentração nesse fator.",
  leitura: [...fatoresFixture].sort((a, b) => b.exposicao - a.exposicao),
  legenda_faixas: [
    { rotulo: "70–100 alta", tom: "negativo" }, { rotulo: "50–69 moderada", tom: "alerta" }, { rotulo: "0–49 baixa", tom: "info" },
  ],
  como_calcula: "Como é calculado: cada classe de ativo tem uma sensibilidade fixa (0 a 1) a cada fator.",
  dica_grafico: "escala própria deste fator — não é fatia da carteira",
  vazio: null,
  ativos: {
    titulo: "🧭 Ativos expostos aos fatores macro",
    subtitulo: "Quanto cada posição contribui, em pontos percentuais, para a sensibilidade do fator escolhido",
    fatores: fatoresFixture.map((f) => f.fator),
    fator_padrao: "Brasil / Risco Fiscal",
    por_fator: Object.fromEntries(fatoresFixture.map((f) => [f.fator, {
      total: f.exposicao,
      explicacao: `**Como ler os números:** a conta é \`peso do ativo na carteira × sensibilidade da classe\`. A soma dá **${f.exposicao.toFixed(0)} de 100**, a mesma barra de *${f.fator}*.`,
      linhas: [
        { ticker: "AAAA3", ativo: "AAAA3", rotulo: "AAAA3", classe: "Ações BR", peso: 60, sensibilidade: f.fator === "Bolsa Brasil" ? 85 : 90,
          contribuicao: f.fator === "Bolsa Brasil" ? 51 : 54, tom: "negativo" as const },
        { ticker: "TSELIC2029", ativo: "Tesouro Selic 2029", rotulo: "Tesouro Selic 2029", classe: "Tesouro Direto", peso: 40,
          sensibilidade: 55, contribuicao: 22, tom: "negativo" as const },
      ],
    }])),
    nota: "Sensibilidades são coeficientes fixos por classe de ativo — a mesma tabela que alimenta as barras da seção anterior.",
    ajuda: {
      peso: "Participação do ativo no valor de mercado.",
      sensibilidade: "O quanto a CLASSE do ativo reage a este fator, de 0 (indiferente) a 100 (reage integralmente).",
      contribuicao: "Peso × sensibilidade. Somando todos os ativos resulta na sensibilidade total do fator.",
    },
  },
  avisos: [],
}
```

- [ ] **Step 3: Write the failing screen test**

Criar `web/src/telas/investimentos/Macro.test.tsx`:

```tsx
import { fireEvent, render, screen, within } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"
import { depsInvFixture, macroInvFixture, mockarApi } from "@/test/investimentos"
import { Macro } from "./Macro"
import type { DependenciasInvest } from "./tipos"

vi.mock("recharts", async (original) => {
  const { comContainerFixo } = await import("@/test/recharts")
  return comContainerFixo(await original<typeof import("recharts")>())
})

const n = (s: string | null) => (s ?? "").replace(/[\u00a0\u202f]/g, " ")

afterEach(() => vi.unstubAllGlobals())

async function abrir(deps: DependenciasInvest = depsInvFixture, macro = macroInvFixture) {
  mockarApi({ macro, dependencias: deps })
  render(<Macro />)
  await screen.findByTestId("kpi-macro-selic")
}

describe("Cenário macro", () => {
  it("seis KPIs formatados; fonte fora vira 'indisponível'", async () => {
    await abrir()
    const t = (id: string) => n(screen.getByTestId(`kpi-macro-${id}`).textContent)
    expect(t("selic")).toContain("10,50%")
    expect(t("ipca_12m")).toContain("4,25%")
    expect(t("cdi")).toContain("indisponível")
    expect(t("usdbrl")).toContain("R$ 5,4322")
    expect(t("ibovespa")).toContain("130,2k")
    expect(t("sp500")).toContain("6,0k")
    expect(screen.getByText("Dados atualizados a cada 15 minutos")).toBeInTheDocument()
    expect(screen.getByText(/Fontes: BCB\/SGS/)).toBeInTheDocument()
  })

  it("macro fora do ar não derruba as dependências", async () => {
    mockarApi({ dependencias: depsInvFixture }, { macro: 503 })
    render(<Macro />)
    expect(await screen.findByText("📐 Dependências Macro do Portfólio")).toBeInTheDocument()
  })
})

describe("Dependências macro", () => {
  it("explicação, alerta, barras, leitura e como calcula", async () => {
    await abrir()
    expect(await screen.findByText("📐 Dependências Macro do Portfólio")).toBeInTheDocument()
    expect(screen.getByText("não somam 100%")).toBeInTheDocument()
    expect(screen.getByRole("note", { name: "Alerta de concentração" })).toHaveTextContent("Brasil / Risco Fiscal")
    expect(screen.getByRole("img", { name: "Dependências macro por fator" })).toBeInTheDocument()
    const leitura = screen.getByRole("list", { name: "Leitura por fator" })
    const itens = within(leitura).getAllByRole("listitem")
    expect(itens).toHaveLength(6)
    expect(itens[0]).toHaveTextContent("Brasil / Risco Fiscal")
    expect(itens[0]).toHaveTextContent("76/100 · Alta")
    expect(screen.getByText("70–100 alta")).toBeInTheDocument()
    expect(screen.getByText(/Como é calculado/)).toBeInTheDocument()
  })

  it("sem alocação mostra a frase e nada mais", async () => {
    await abrir({ ...depsInvFixture, fatores: [], leitura: [], soma: 0, explicacao: null, alerta: null,
                  como_calcula: null, vazio: "Sem dados de alocação para calcular dependências macro.", ativos: null })
    expect(await screen.findByText("Sem dados de alocação para calcular dependências macro.")).toBeInTheDocument()
    expect(screen.queryByRole("img", { name: "Dependências macro por fator" })).toBeNull()
    expect(screen.queryByText("🧭 Ativos expostos aos fatores macro")).toBeNull()
  })

  it("sem alerta quando a API não manda", async () => {
    await abrir({ ...depsInvFixture, alerta: null })
    await screen.findByText("📐 Dependências Macro do Portfólio")
    expect(screen.queryByRole("note", { name: "Alerta de concentração" })).toBeNull()
  })
})

describe("Ativos expostos", () => {
  it("abre no fator padrão, com explicação, barras e tabela", async () => {
    await abrir()
    expect(await screen.findByText("🧭 Ativos expostos aos fatores macro")).toBeInTheDocument()
    const sel = screen.getByLabelText("Fator macro") as HTMLSelectElement
    expect(sel.value).toBe("Brasil / Risco Fiscal")
    expect(within(sel).getAllByRole("option")).toHaveLength(6)
    expect(screen.getByText("peso do ativo na carteira × sensibilidade da classe").tagName).toBe("CODE")
    const tabela = screen.getByRole("table", { name: "Ativos expostos ao fator" })
    expect(n(within(tabela).getByTestId("linha-0").textContent)).toContain("60,00%")
    expect(n(within(tabela).getByTestId("linha-0").textContent)).toContain("90/100")
    expect(n(within(tabela).getByTestId("linha-0").textContent)).toContain("54,00 p.p.")
    expect(within(tabela).getByRole("button", { name: "Peso na carteira" })).toHaveAttribute("title", "Participação do ativo no valor de mercado.")
    expect(screen.getByText(/Sensibilidades são coeficientes fixos/)).toBeInTheDocument()
  })

  it("trocar o fator troca a tabela e a explicação", async () => {
    await abrir()
    const sel = await screen.findByLabelText("Fator macro")
    fireEvent.change(sel, { target: { value: "Bolsa Brasil" } })
    const tabela = screen.getByRole("table", { name: "Ativos expostos ao fator" })
    expect(n(within(tabela).getByTestId("linha-0").textContent)).toContain("51,00 p.p.")
    expect(screen.getByText("Bolsa Brasil", { selector: "em" })).toBeInTheDocument()
  })
})
```

Run: `cd /c/dev/dfu-app4-web-inv-mc/web && npx vitest run src/telas/investimentos/Macro.test.tsx`
Expected: FAIL (`Macro.tsx` não existe).

- [ ] **Step 4: Implementar `Macro.tsx`**

```tsx
import { useState } from "react"
import { Avisos } from "@/kit/Avisos"
import { Cartao } from "@/kit/Cartao"
import { CarregaDados } from "@/kit/CarregaDados"
import { GraficoBarrasFaixa } from "@/kit/GraficoBarrasFaixa"
import { KpiCard } from "@/kit/KpiCard"
import { Secao } from "@/kit/Secao"
import { Tabela, type Coluna } from "@/kit/Tabela"
import { TextoSimples } from "@/kit/TextoSimples"
import { casasFixas } from "@/lib/format"
import { corDoTom } from "@/lib/tons"
import { buscarDependencias, buscarMacro } from "./api"
import { valorKpi } from "./valorKpi"
import type { AtivosMacro, DependenciasInvest, LinhaAtivoMacro, MacroInvest } from "./tipos"

const suave = { color: "var(--texto-suave)" }

function Caixa({ tom, rotulo, texto }: { tom: "info" | "alerta"; rotulo: string; texto: string }) {
  return (
    <div role="note" aria-label={rotulo} className="mb-3 rounded-md border-l-4 px-3 py-2"
         style={{ borderColor: corDoTom(tom), background: "var(--cartao)" }}>
      <TextoSimples texto={texto} />
    </div>
  )
}

function CenarioMacro({ m }: { m: MacroInvest }) {
  return (
    <Secao titulo={m.titulo} subtitulo={m.subtitulo}>
      <div className="grid gap-3 [grid-template-columns:repeat(auto-fill,minmax(11rem,1fr))]">
        {m.kpis.map((k, i) => (
          <KpiCard key={k.id} id={k.id} titulo={k.titulo} valor={valorKpi(k, "indisponível")} detalhe={k.detalhe} tom={k.tom} atrasoMs={i * 40} />
        ))}
      </div>
      <details className="mt-2 text-xs" style={suave}>
        <summary className="cursor-pointer">Detalhe técnico</summary>
        <p className="mt-1">{m.fontes}</p>
      </details>
      <Avisos avisos={m.avisos} />
    </Secao>
  )
}

function Dependencias({ d }: { d: DependenciasInvest }) {
  if (d.vazio) {
    return (
      <Secao titulo={d.titulo} subtitulo={d.subtitulo}>
        <p className="text-sm" style={suave}>{d.vazio}</p>
      </Secao>
    )
  }
  return (
    <Secao titulo={d.titulo} subtitulo={d.subtitulo}>
      {d.explicacao && <Caixa tom="info" rotulo="Como ler as barras" texto={d.explicacao} />}
      {d.alerta && <Caixa tom="alerta" rotulo="Alerta de concentração" texto={d.alerta} />}
      <div className="grid gap-4 lg:grid-cols-3">
        <Cartao className="lg:col-span-2">
          <GraficoBarrasFaixa rotulo="Dependências macro por fator" dominio={[0, 128]} marcas={[0, 25, 50, 75, 100]}
                              dica={d.dica_grafico}
                              dados={d.fatores.map((f) => ({ nome: f.fator, valor: f.exposicao, tom: f.tom, texto: f.texto }))} />
        </Cartao>
        <Cartao titulo="Leitura por fator">
          <ul aria-label="Leitura por fator" className="text-sm">
            {d.leitura.map((f) => (
              <li key={f.fator} className="flex justify-between gap-3 border-b py-1.5" style={{ borderColor: "var(--borda)" }}>
                <span style={suave}>{f.fator}</span>
                <span className="whitespace-nowrap font-bold" style={{ color: corDoTom(f.tom) }}>{f.texto}</span>
              </li>
            ))}
          </ul>
          <p className="mt-3 text-xs" style={suave}>
            {d.legenda_faixas.map((l, i) => (
              <span key={l.rotulo}>
                {i > 0 && " · "}
                <span aria-hidden="true" style={{ color: corDoTom(l.tom) }}>■</span> <span>{l.rotulo}</span>
              </span>
            ))}
          </p>
        </Cartao>
      </div>
      {d.como_calcula && <p className="mt-2 text-xs" style={suave}>{d.como_calcula}</p>}
      {d.ativos && <AtivosExpostos a={d.ativos} />}
      <Avisos avisos={d.avisos} />
    </Secao>
  )
}

type LinhaComId = LinhaAtivoMacro & { id: string }

function AtivosExpostos({ a }: { a: AtivosMacro }) {
  const [fator, setFator] = useState(a.fator_padrao)
  const dados = a.por_fator[fator] ?? a.por_fator[a.fator_padrao]
  const linhas: LinhaComId[] = dados.linhas.map((l, i) => ({ ...l, id: String(i) }))
  const colunas: Coluna<LinhaComId>[] = [
    { chave: "ativo", rotulo: "Ativo", valor: (l) => l.ativo },
    { chave: "ticker", rotulo: "Ticker", valor: (l) => l.ticker },
    { chave: "classe", rotulo: "Classe", valor: (l) => l.classe },
    { chave: "peso", rotulo: "Peso na carteira", valor: (l) => l.peso, ajuda: a.ajuda.peso,
      formatar: (v) => `${casasFixas(v as number, 2)}%` },
    { chave: "sensibilidade", rotulo: "Sensib. classe", valor: (l) => l.sensibilidade, ajuda: a.ajuda.sensibilidade,
      formatar: (v) => `${casasFixas(v as number, 0)}/100` },
    { chave: "contribuicao", rotulo: "Contribuição (p.p.)", valor: (l) => l.contribuicao, ajuda: a.ajuda.contribuicao,
      formatar: (v) => `${casasFixas(v as number, 2)} p.p.` },
  ]
  return (
    <div className="mt-8">
      <h3 className="text-lg font-semibold">{a.titulo}</h3>
      <p className="mb-3 text-sm" style={suave}>{a.subtitulo}</p>
      <label className="mb-3 flex max-w-sm flex-col gap-1 text-sm">
        <span>Fator macro</span>
        <select value={fator} onChange={(e) => setFator(e.target.value)} className="rounded-md border px-2 py-1.5"
                style={{ borderColor: "var(--borda)", background: "var(--cartao)", color: "var(--texto)" }}>
          {a.fatores.map((f) => <option key={f} value={f}>{f}</option>)}
        </select>
      </label>
      <Caixa tom="info" rotulo="Como ler os números" texto={dados.explicacao} />
      <div className="grid gap-4 xl:grid-cols-2">
        <Cartao>
          <GraficoBarrasFaixa rotulo={`Contribuição dos ativos: ${fator}`} larguraCategoria={190}
                              dados={dados.linhas.map((l) => ({ nome: l.rotulo, valor: l.contribuicao, tom: l.tom,
                                                                 texto: `${casasFixas(l.contribuicao, 2)} p.p.` }))} />
        </Cartao>
        <Cartao>
          <Tabela rotulo="Ativos expostos ao fator" colunas={colunas} linhas={linhas} idLinha={(l) => l.id} alturaMax={420} />
        </Cartao>
      </div>
      <p className="mt-2 text-xs" style={suave}>{a.nota}</p>
    </div>
  )
}

/** Seções macro da aba Dashboard: cenário (indicadores) e dependências macro da carteira. */
export function Macro() {
  return (
    <>
      <CarregaDados buscar={buscarMacro}>{(m) => <CenarioMacro m={m} />}</CarregaDados>
      <CarregaDados buscar={buscarDependencias}>{(d) => <Dependencias d={d} />}</CarregaDados>
    </>
  )
}
```

Notas para o implementador:
- Confira as props de `Cartao` (`web/src/kit/Cartao.tsx`): se ele não aceita `className`, envolva-o num `<div className="lg:col-span-2">` em vez de passar `className`.
- Confira as props de `Secao`: o `titulo` pode precisar ser `string`; os títulos já trazem o emoji vindo da API.
- `getByText("não somam 100%")` no teste depende do `TextoSimples` produzir `<strong>não somam 100%</strong>`; a fixture tem esse trecho em negrito.
- O `label` envolvendo o `select` faz `getByLabelText("Fator macro")` funcionar; não troque por `aria-label` solto.

- [ ] **Step 5: Ligar no Dashboard e ajustar testes antigos**

`Dashboard.tsx`: acrescentar `import { Macro } from "./Macro"` e inserir `<Macro />` logo depois do fechamento da `<Secao titulo="🟠 Distribuição do Portfólio" …>…</Secao>` e antes de `<p className="mt-6 text-xs" style={suave}>{dash.nota}</p>`.

`Dashboard.test.tsx`:
- Importar também `depsInvFixture, macroInvFixture` de `@/test/investimentos`.
- Em `abrir`, trocar `mockarApi({ dashboard: dados })` por `mockarApi({ dashboard: dados, macro: macroInvFixture, dependencias: depsInvFixture })`.
- Trocar `expect(screen.getAllByTestId(/^kpi-/)).toHaveLength(7)` por `expect(screen.getAllByTestId(/^kpi-(?!macro-)/)).toHaveLength(7)`.
- Procurar asserts da nota antiga e trocar pelo texto novo ("Correlação entre ativos ainda está no Streamlit.").
- Acrescentar:

```tsx
  it("as seções macro aparecem depois da Distribuição", async () => {
    await abrir(dashInvFixture)
    await screen.findByTestId("kpi-macro-selic")
    const distrib = screen.getByText("🟠 Distribuição do Portfólio")
    const macro = screen.getByText("🌐 Cenário Macroeconômico")
    expect(distrib.compareDocumentPosition(macro) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(await screen.findByText("📐 Dependências Macro do Portfólio")).toBeInTheDocument()
  })
```

`Tela.test.tsx`: importar `depsInvFixture, macroInvFixture` e, em cada `mockarApi({ base: …, dashboard: dashInvFixture })`, acrescentar `macro: macroInvFixture, dependencias: depsInvFixture`. (O caso `mockarApi({}, { base: 503 })` fica como está.)

- [ ] **Step 6: Run all front checks**

Run: `cd /c/dev/dfu-app4-web-inv-mc/web && npx tsc -b && npm run lint && npm test && npm run build`
Expected: tudo verde; lint só com os três avisos conhecidos.

- [ ] **Step 7: Commit**

```bash
cd /c/dev/dfu-app4-web-inv-mc && git add web/src/telas/investimentos/tipos.ts web/src/telas/investimentos/api.ts web/src/telas/investimentos/valorKpi.ts web/src/telas/investimentos/Macro.tsx web/src/telas/investimentos/Macro.test.tsx web/src/telas/investimentos/Dashboard.tsx web/src/telas/investimentos/Dashboard.test.tsx web/src/telas/investimentos/Tela.test.tsx web/src/test/investimentos.ts && git commit -m "Web Investimentos: cenario macro, dependencias e ativos expostos no Dashboard

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 6: Conferência e checagem completa

**Files:**
- Modify: `docs/app4_web_conferencia.md` (nova seção antes de `## Medida de tempo`)

**Interfaces:**
- Consumes: tudo das Tasks 1–5.
- Produces: tabela de conferência da etapa 4b.

- [ ] **Step 1: Escrever a seção**

Inserir antes da linha `## Medida de tempo`:

```markdown
## Tabela de conferência: Investimentos, Cenário Macro e Dependências Macro (etapa 4b, só leitura)

Preparo: Streamlit e API com `MOCK_MODE=false` e a mesma carteira. Abra
📈 Investimentos, aba Dashboard, nas duas versões, e role até depois da
Distribuição do Portfólio. Os indicadores macro têm cache de 15 minutos nas
duas versões: abra as duas na mesma janela de tempo. Preencha com os números
de cada versão; sem valores reais neste arquivo.

| Bloco | Número/elemento | Streamlit | Web | Igual? |
|---|---|---|---|---|
| Cenário macro | SELIC (duas casas) | | | |
| Cenário macro | IPCA 12M (duas casas) | | | |
| Cenário macro | CDI (duas casas) | | | |
| Cenário macro | USD / BRL (quatro casas) | | | |
| Cenário macro | IBOVESPA (milhares, uma casa) | | | |
| Cenário macro | S&P 500 (milhares, uma casa) | | | |
| Cenário macro | Indicador fora do ar aparece como "indisponível" | | | |
| Dependências | Soma das seis barras citada na explicação | | | |
| Dependências | Alerta de concentração (fator e valor), se houver | | | |
| Dependências | Cada barra: valor de 0 a 100 e faixa (alta, moderada, baixa) | | | |
| Dependências | Leitura por fator: mesma ordem, valores e cores | | | |
| Ativos expostos | Fator que abre selecionado | | | |
| Ativos expostos | "dá N de 100" da explicação, para o fator aberto | | | |
| Ativos expostos | Até 12 ativos do gráfico, na mesma ordem, e a contribuição de cada um | | | |
| Ativos expostos | Tabela: ativo, ticker, classe, peso, sensibilidade e contribuição de cada linha | | | |
| Ativos expostos | Trocar o fator: a tabela e a explicação mudam igual nas duas | | | |

Diferenças aceitas (layout além do Streamlit, números iguais):

- Os números saem no padrão brasileiro (vírgula decimal): "R$ 5,4322",
  "130,2k", "3,00 p.p."; o Streamlit mostra "R$ 5.4322", "130.2k",
  "3.00 p.p.".
- Os seis indicadores se distribuem em quantas colunas a largura permitir.
- O trecho entre crases da explicação dos ativos aparece como código.
- A "Leitura por fator" fica ao lado do gráfico em telas largas e abaixo dele
  nas estreitas.
- No gráfico dos ativos, o rótulo com mais de 28 caracteres é cortado com
  "…"; o nome inteiro aparece ao passar o mouse e na tabela.
- O maior ativo fica no topo do gráfico (no Streamlit, também; a web não
  precisa inverter a lista).
- A tabela dos ativos rola por dentro com o cabeçalho fixo; a explicação de
  cada coluna aparece ao passar o mouse no cabeçalho.
- Em empate exato de contribuição, a ordem dos ativos segue a da carteira; no
  Streamlit, a ordenação do pandas pode trocar dois ativos empatados de lugar.
  Os números são os mesmos.
- A nota do fim da aba passa a dizer "Correlação entre ativos ainda está no
  Streamlit.".
```

- [ ] **Step 2: Checagem completa**

Run:

```bash
cd /c/dev/dfu-app4-web-inv-mc && PYTHONIOENCODING=utf-8 py -3.12 -m pytest tests -q -p no:cacheprovider && ruff check .
cd /c/dev/dfu-app4-web-inv-mc/web && npx tsc -b && npm run lint && npm test && npm run build
```

Expected: tudo verde; lint só com os três avisos conhecidos.

- [ ] **Step 3: Commit**

```bash
cd /c/dev/dfu-app4-web-inv-mc && git add docs/app4_web_conferencia.md && git commit -m "Conferencia da etapa 4b (cenario e dependencias macro)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```
