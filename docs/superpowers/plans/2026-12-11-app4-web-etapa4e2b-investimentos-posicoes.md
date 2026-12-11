# App4 Web — Etapa 4e2b: Posições da Carteira (tabela + cards) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Levar para a web a tabela "Posições por tipo de ativo" e o modo "Ver posições em cards, por classe" da aba Análise → Visão Geral de Investimentos, com as regras num núcleo sem Streamlit que a tela Streamlit também usa.

**Architecture:** Dois núcleos novos em `core/` (`investimentos_posicoes_tela.py` e `investimentos_cards_tela.py`) concentram toda regra de apresentação (rótulos, tons, larguras, textos de aporte, logos, métricas do card). `design/tabela_posicoes.py` e `views/investimentos.py` passam a delegar a eles e devolvem HTML **idêntico byte a byte** ao de hoje (golden fixtures capturados antes da mudança). Uma rota GET nova, `/api/investimentos/analise/posicoes`, monta o payload; o front `AnalisePosicoes.tsx` só desenha.

**Tech Stack:** Python 3.12, FastAPI, pytest; React 19 + Vite + Tailwind v4 + vitest; kit em `web/src/kit/`.

**Desenho:** `docs/superpowers/specs/2026-12-11-app4-web-etapa4e2b-investimentos-posicoes-design.md`

**Modelo a copiar:** a 4e2a (Desempenho por Categoria): `core/investimentos_desempenho_tela.py`, `api/investimentos_payload.py::montar_analise_desempenho`, `web/src/telas/investimentos/AnaliseDesempenho.tsx` e seus testes.

## Global Constraints

- Worktree `/c/dev/dfu-app4-web-inv-analise3`, branch `feat/app4-web-investimentos-analise-3`. Todo comando começa com `cd /c/dev/dfu-app4-web-inv-analise3 && …`.
- Python é `PYTHONIOENCODING=utf-8 py -3.12`. pytest sem `-n`.
- `git add` só por caminho, nunca `-A` nem `.`. Commits terminam com `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Repositório PÚBLICO: fixtures e testes só com dado sintético (AAAA3, BBBB4, CCCC11, ZZZZ34, TIPCA2029, valores redondos).
- API só GET, em 127.0.0.1. Nada de escrita, LLM ou scraping. A API não chama `registrar_lacuna`, `aviso_lacuna`, `detalhe_tecnico` nem `registrar_limitacoes`: mensagens vão para `avisos`/`detalhes`.
- Front sem regra financeira: só desenha o que a API manda. Número formatado só com `web/src/lib/format.ts` (nunca `toFixed`/`toLocaleString`).
- Streamlit inalterado para quem usa: mesmo HTML (golden), mesma chave `analise_vg_cards` do toggle, mesmo texto "Ver posições em cards, por classe", a chamada `detalhe_tecnico("Nenhuma posição encontrada: executar o ETL de posições.", codigo="investimentos.carteira.sem_posicoes")` em `_tab_analise` continua lá.
- Testes existentes continuam passando sem mudança, com UMA exceção decidida aqui: `tests/test_carteira_tesouro_pela_curva.py::test_tela_diz_que_a_curva_esta_desatualizada` passa a inspecionar o núcleo `core.investimentos_cards_tela` (onde o texto "curva do Tesouro desatualizada" passa a morar) em vez de `inv._card_ativo`. As outras três asserções do teste ficam iguais.
- Funções chamadas por monkeypatch nos testes da view continuam sendo buscadas pelo módulo (não importar nome solto onde um teste faz `monkeypatch.setattr(inv, ...)`).
- `tests/test_lacunas_guarda.py`: linha removida que chama um dos escritores de lacuna tem de reaparecer idêntica.
- `tests/test_categorias.py`: nenhum `.py` com 5+ nomes de categoria entre aspas.
- Regra dos gêmeos (CLAUDE.md): cada regra vive numa função de `core/`; a view, o design e a API a usam. Golden tests provam a equivalência.
- As três abas de Configurações NÃO mudam (o Streamlit segue o menu oficial); o PR diz isso.
- Valuations da carteira (Fundamentus ao vivo) e o editor de preço médio (escreve) ficam FORA desta etapa.
- Antes do PR: suíte Python inteira, `py -3.12 -m ruff check .`, e no `web/`: `npm run lint`, `npx tsc -b`, `npx vitest run`, `npm run build`. Flakes conhecidos: test_fii_ausencia_gravavel, test_cenario_investimentos::test_editor_salva_manual, timeout do Cartao.test.tsx, 3 avisos do oxlint (button.tsx, Filtros.tsx, badge.tsx).

---

### Task 1: Núcleo da tabela de posições + golden do HTML

**Files:**
- Create: `tests/fixtures/tabela_posicoes_golden.html` (gerado no Step 1, ANTES de mexer no design)
- Create: `tests/test_investimentos_posicoes_tela.py`
- Create: `core/investimentos_posicoes_tela.py`
- Modify: `design/tabela_posicoes.py` (passa a delegar; nomes públicos `CSS`, `fmt_quantidade`, `fmt_data_aporte`, `render_tabela_posicoes` ficam)

**Interfaces:**
- Consumes: `core.carteira_tabela` (`ABERTURA`, `GRUPO_ACOES`, `GRUPO_AMERICANAS`, `GRUPO_FII`, `GRUPO_RENDA_FIXA`, `INICIO_EXTRATO_B3`, `montar_tabela`).
- Produces (usado na Task 3):
  - `montar_tela_tabela(tabela: dict, fontes_ausentes: list[str] | None, hoje: date | None = None) -> dict` com as chaves descritas no Step 3.
  - `num_br(v: float, casas: int) -> str`, `fmt_quantidade(q: float) -> str`, `aporte(iso, fonte, hoje=None) -> dict` (`{"texto": str|None, "nota": str|None}`), `cor_grupo(nome) -> str`, `icone_grupo(nome) -> str`, `tag_ativo(ln: dict, grupo: str) -> str | None`, `nome_visivel(ln: dict) -> str | None`, `largura_peso(v: float, escala: float) -> float`, `RODAPE: list[tuple[str, str]]`, `aviso_ausentes(ausentes) -> str | None`, `COLUNAS`, `TITULO`.

- [ ] **Step 1: Capturar o golden ANTES de qualquer mudança**

Escrever `tests/test_investimentos_posicoes_tela.py` com a tabela sintética abaixo e um gerador de golden. A função `fmt_data_aporte` usa `date.today()` quando `hoje` é None; por isso o teste congela a data com monkeypatch numa classe `date` falsa dentro de `design.tabela_posicoes`.

```python
from __future__ import annotations

import datetime as _dt
from pathlib import Path

import pytest

import design.tabela_posicoes as tp
from core.carteira_tabela import (
    ABERTURA, GRUPO_ACOES, GRUPO_AMERICANAS, GRUPO_FII, GRUPO_RENDA_FIXA, montar_tabela,
)

GOLDEN = Path(__file__).parent / "fixtures" / "tabela_posicoes_golden.html"
HOJE = _dt.date(2026, 12, 10)


class _DataFixa(_dt.date):
    @classmethod
    def today(cls):
        return HOJE


def _posicoes():
    return [
        {"ticker": "AAAA3", "nome": "Empresa A", "classe": "Ações", "setor": "Bancos",
         "moeda": "BRL", "cor": "#4C9BE8", "total_investido": 1000.0, "quantidade": 100,
         "preco_medio": 10.0, "valor_mercado": 1200.0, "rentab_pct": 20.0},
        {"ticker": "BBBB4", "nome": "BBBB4", "classe": "Ações", "setor": "Bancos",
         "moeda": "BRL", "cor": "#4C9BE8", "total_investido": 500.0, "quantidade": 50.5,
         "preco_medio": 10.0, "valor_mercado": 400.0, "rentab_pct": -20.0},
        {"ticker": "CCCC11", "nome": "Fundo C", "classe": "FIIs", "setor": "Logística",
         "moeda": "BRL", "cor": "#E84C9B", "total_investido": 2000.0, "quantidade": 20,
         "preco_medio": 100.0, "valor_mercado": 2100.0, "rentab_pct": None},
        {"ticker": "ZZZZ34", "nome": "Empresa Z", "classe": "Ações Americanas", "setor": "Tecnologia",
         "moeda": "USD", "cor": "#22B8A6", "total_investido": 3000.0, "quantidade": 1.25,
         "preco_medio": 2400.0, "preco_medio_moeda_original": 480.0, "valor_mercado": 3300.0,
         "rentab_pct": 10.0, "pais": "US"},
        {"ticker": "TIPCA2029", "nome": "Tesouro IPCA+ 2029", "classe": "Tesouro Direto",
         "setor": "Tesouro Direto", "moeda": "BRL", "cor": "#A855F7", "total_investido": 1000.0,
         "quantidade": 0.5, "preco_medio": 0.0, "valor_mercado": 1000.0, "rentab_pct": 0.0},
    ]


def _extras():
    return {
        "primeiro_aporte": {
            "AAAA3": {"data": "2024-01-15", "fonte": "negociacao"},
            "BBBB4": {"data": "2026-11-20", "fonte": "negociacao"},
            "CCCC11": {"data": "2025-03-05", "fonte": "foto"},
            "ZZZZ34": {"data": None, "fonte": ABERTURA},
            "TIPCA2029": {"data": "2026-12-01", "fonte": "movimentacao"},
        },
        "corretoras": {"AAAA3": ["Corretora X"], "CCCC11": ["Corretora X", "Corretora Y"]},
    }


def _tabela():
    return montar_tabela(_posicoes(), {"AAAA3": 50.0, "CCCC11": 120.0}, _extras())


def _render(monkeypatch, ausentes=None):
    monkeypatch.setattr(tp, "date", _DataFixa)
    return tp.render_tabela_posicoes(_tabela(), ausentes)


def test_html_igual_ao_golden(monkeypatch):
    html = _render(monkeypatch, ["corretoras"])
    assert html == GOLDEN.read_text(encoding="utf-8")


def test_tabela_vazia_devolve_vazio():
    assert tp.render_tabela_posicoes({"grupos": [], "total": {}}) == ""
```

Antes de qualquer mudança no design, se a tabela sintética não passar pelos 4 grupos (`GRUPO_ACOES`, `GRUPO_FII`, `GRUPO_AMERICANAS`, `GRUPO_RENDA_FIXA`), ajustar `classe`/`pais` das posições até `{g["grupo"] for g in _tabela()["grupos"]}` conter os quatro — conferir com `core.carteira_tabela.grupo_da_posicao`. Depois gravar o golden uma única vez:

```bash
cd /c/dev/dfu-app4-web-inv-analise3 && PYTHONIOENCODING=utf-8 py -3.12 - <<'EOF'
import datetime as dt, pathlib, sys
sys.path.insert(0, "tests")
import design.tabela_posicoes as tp
import test_investimentos_posicoes_tela as t
tp.date = t._DataFixa
pathlib.Path("tests/fixtures").mkdir(exist_ok=True)
pathlib.Path("tests/fixtures/tabela_posicoes_golden.html").write_text(
    tp.render_tabela_posicoes(t._tabela(), ["corretoras"]), encoding="utf-8")
EOF
```

- [ ] **Step 2: Rodar o golden contra o design atual (deve PASSAR)**

Run: `cd /c/dev/dfu-app4-web-inv-analise3 && PYTHONIOENCODING=utf-8 py -3.12 -m pytest tests/test_investimentos_posicoes_tela.py -q`
Expected: 2 passed. Commit só do teste e do golden:

```bash
git add tests/test_investimentos_posicoes_tela.py tests/fixtures/tabela_posicoes_golden.html
git commit -m "Posicoes: golden do HTML da tabela antes da extracao para o nucleo"
```

- [ ] **Step 3: Testes do núcleo (falham: módulo não existe)**

Acrescentar ao mesmo arquivo:

```python
import core.investimentos_posicoes_tela as pt


def test_aporte_textos():
    assert pt.aporte(None, ABERTURA, HOJE) == {"texto": "antes de " + pt.INICIO_EXTRATO_B3,
                                               "nota": "posição de abertura"}
    assert pt.aporte(None, "negociacao", HOJE) == {"texto": None, "nota": None}
    assert pt.aporte("xx", "negociacao", HOJE) == {"texto": None, "nota": None}
    assert pt.aporte("2024-01-15", "negociacao", HOJE) == {"texto": "15/01/2024", "nota": "há 2 anos"}
    assert pt.aporte("2025-12-10", "negociacao", HOJE) == {"texto": "10/12/2025", "nota": "há 1 ano"}
    assert pt.aporte("2026-11-10", "negociacao", HOJE) == {"texto": "10/11/2026", "nota": "há 1 mês"}
    assert pt.aporte("2026-09-10", "negociacao", HOJE) == {"texto": "10/09/2026", "nota": "há 3 meses"}
    assert pt.aporte("2026-11-20", "negociacao", HOJE) == {"texto": "20/11/2026", "nota": "este mês"}
    assert pt.aporte("2025-03-05", "foto", HOJE) == {"texto": "até 05/03/2025", "nota": "1ª foto de posição"}


def test_quantidade_e_num_br():
    assert pt.fmt_quantidade(1000) == "1.000"
    assert pt.fmt_quantidade(50.5) == "50,5"
    assert pt.fmt_quantidade(1.25) == "1,25"
    assert pt.num_br(1234.5, 2) == "1.234,50"


def test_tag_nome_e_largura():
    assert pt.tag_ativo({"classe": "Tesouro Direto", "moeda": "BRL"}, GRUPO_RENDA_FIXA) == "Tesouro Direto"
    assert pt.tag_ativo({"classe": "Ações", "moeda": "USD"}, GRUPO_AMERICANAS) == "USD"
    assert pt.tag_ativo({"classe": "Ações", "moeda": "BRL"}, GRUPO_ACOES) is None
    assert pt.nome_visivel({"ticker": "BBBB4", "nome": "bbbb4"}) is None
    assert pt.nome_visivel({"ticker": "AAAA3", "nome": "Empresa A"}) == "Empresa A"
    assert pt.largura_peso(0.0, 10.0) == 0
    assert pt.largura_peso(0.01, 10.0) == 2.0
    assert pt.largura_peso(5.0, 10.0) == 50.0
    assert pt.largura_peso(5.0, 0.0) == 0


def test_cor_e_icone_de_grupo():
    assert pt.cor_grupo(GRUPO_FII) == "#E84C9B"
    assert pt.cor_grupo("Outro") == "#F5A623"
    assert pt.icone_grupo(GRUPO_ACOES) == "📈"
    assert pt.icone_grupo("Outro") == "◆"


def test_montar_tela_tabela():
    tela = pt.montar_tela_tabela(_tabela(), ["corretoras", ""], HOJE)
    assert tela["titulo"] == "Posições por tipo de ativo"
    assert tela["n_ativos"] == 5 and tela["rotulo_tipos"] == "tipos"
    assert [c["rotulo"] for c in tela["colunas"]][0] == "Ativo"
    assert {g["grupo"] for g in tela["grupos"]} == {GRUPO_ACOES, GRUPO_FII, GRUPO_AMERICANAS, GRUPO_RENDA_FIXA}
    acoes = next(g for g in tela["grupos"] if g["grupo"] == GRUPO_ACOES)
    assert acoes["rotulo_n"] == "2 ativos" and acoes["cor"] == "#4C9BE8" and acoes["icone"] == "📈"
    a = next(ln for ln in acoes["linhas"] if ln["ticker"] == "AAAA3")
    assert a["nome"] == "Empresa A" and a["tag"] is None
    assert a["quantidade_texto"] == "100"
    assert a["aporte_texto"] == "15/01/2024" and a["aporte_nota"] == "há 2 anos"
    assert a["corretoras"] == ["Corretora X"]
    z = next(ln for g in tela["grupos"] for ln in g["linhas"] if ln["ticker"] == "ZZZZ34")
    assert z["tag"] == "USD" and z["preco_medio_usd"] == 480.0
    assert z["aporte_texto"].startswith("antes de ")
    t = next(ln for g in tela["grupos"] for ln in g["linhas"] if ln["ticker"] == "TIPCA2029")
    assert t["preco_medio"] is None  # preço médio zero vira "—"
    assert tela["total"]["n"] == 5
    assert tela["aviso_ausentes"] == "corretoras"
    assert [neg for neg, _ in tela["rodape"]] == ["Valores em R$", "% do setor", "1º aporte", "Corretora"]
    assert pt.montar_tela_tabela({"grupos": [], "total": {}}, None, HOJE) is None
```

Run: `… -m pytest tests/test_investimentos_posicoes_tela.py -q` → FAIL (ModuleNotFoundError).

- [ ] **Step 4: Escrever `core/investimentos_posicoes_tela.py`**

```python
"""Regras de apresentação da tabela "Posições por tipo de ativo", sem Streamlit.

A tela Streamlit (``design.tabela_posicoes``) e a API web usam estas funções;
o HTML do Streamlit fica igual byte a byte (golden em
``tests/fixtures/tabela_posicoes_golden.html``).
"""
from __future__ import annotations

from datetime import date
from typing import Any

from core.carteira_tabela import (
    ABERTURA,
    GRUPO_ACOES,
    GRUPO_AMERICANAS,
    GRUPO_FII,
    GRUPO_RENDA_FIXA,
    INICIO_EXTRATO_B3,
)

TITULO = "Posições por tipo de ativo"

COR_GRUPO = {
    GRUPO_ACOES: "#4C9BE8",
    GRUPO_FII: "#E84C9B",
    GRUPO_AMERICANAS: "#22B8A6",
    GRUPO_RENDA_FIXA: "#A855F7",
}
COR_OUTROS = "#F5A623"
ICONE_GRUPO = {GRUPO_ACOES: "📈", GRUPO_FII: "🏢", GRUPO_AMERICANAS: "🌎", GRUPO_RENDA_FIXA: "🏦"}
ICONE_OUTROS = "◆"

# (rótulo, alinhamento l/r/c, dica)
COLUNAS: list[tuple[str, str, str]] = [
    ("Ativo", "l", ""),
    ("Valor investido", "r", "Custo de aquisição em R$"),
    ("Quantidade", "r", "Ações ou cotas em custódia"),
    ("Dividendos 12M", "r", "Dividendos, JCP e rendimentos recebidos nos últimos 12 meses"),
    ("Preço médio", "r", "Custo médio por ação/cota"),
    ("Valor de mercado", "r", "Quantidade × última cotação, em R$"),
    ("% patrimônio", "r", "Peso no valor de mercado total da carteira"),
    ("% do setor", "r", "Peso do ativo dentro das posições do mesmo setor"),
    ("1º aporte", "c", "Evidência de posse mais antiga nos extratos importados"),
    ("Corretora", "l", "Onde o ativo está custodiado"),
]

# Rodapé: (trecho em negrito, texto que segue). Texto literal, sem escape.
RODAPE: list[tuple[str, str]] = [
    ("Valores em R$", "; ativo em dólar convertido pelo câmbio da carteira. "),
    ("% do setor", ": peso do ativo entre as posições do mesmo setor. "),
    ("1º aporte", ": compra mais antiga no extrato de Negociação da B3 (começa em "
                  f"{INICIO_EXTRATO_B3}) ou nas notas da Nomad, ou o crédito mais antigo na Movimentação; "
                  '"até" marca ativo que só aparece em foto de posição — a data é a da primeira foto, não a do aporte. '),
    ("Corretora", ": instituição do crédito mais recente na Movimentação da B3; fora da B3, "
                  "a da foto da corretora."),
]


def num_br(v: float, casas: int) -> str:
    return f"{v:_.{casas}f}".replace(".", ",").replace("_", ".")


def fmt_quantidade(q: float) -> str:
    """Inteiro sem casas; fracionário com até 4 casas, sem zeros à direita."""
    if abs(q - round(q)) < 1e-9:
        return num_br(round(q), 0)
    return num_br(q, 4).rstrip("0").rstrip(",")


def aporte(iso: str | None, fonte: str | None, hoje: date | None = None) -> dict[str, str | None]:
    """Data do 1º aporte e a nota (tempo de carteira ou a razão de não ter data)."""
    if fonte == ABERTURA:
        return {"texto": f"antes de {INICIO_EXTRATO_B3}", "nota": "posição de abertura"}
    if not iso:
        return {"texto": None, "nota": None}
    try:
        d = date.fromisoformat(iso[:10])
    except ValueError:
        return {"texto": None, "nota": None}
    hoje = hoje or date.today()
    meses = (hoje.year - d.year) * 12 + (hoje.month - d.month) - (hoje.day < d.day)
    if meses >= 12:
        anos = meses // 12
        tempo = f"há {anos} ano{'s' if anos > 1 else ''}"
    elif meses >= 1:
        tempo = f"há {meses} {'mês' if meses == 1 else 'meses'}"
    else:
        tempo = "este mês"
    prefixo = "até " if fonte == "foto" else ""
    nota = "1ª foto de posição" if fonte == "foto" else tempo
    return {"texto": f"{prefixo}{d.strftime('%d/%m/%Y')}", "nota": nota}


def cor_grupo(nome: str) -> str:
    return COR_GRUPO.get(nome, COR_OUTROS)


def icone_grupo(nome: str) -> str:
    return ICONE_GRUPO.get(nome, ICONE_OUTROS)


def rotulo_ativos(n: int) -> str:
    return f"{n} {'ativo' if n == 1 else 'ativos'}"


def tag_ativo(ln: dict, grupo: str) -> str | None:
    """Classe do título de renda fixa; senão a moeda quando não é real."""
    if ln.get("classe") and grupo == GRUPO_RENDA_FIXA:
        return ln["classe"]
    if ln.get("moeda") and ln["moeda"] != "BRL":
        return ln["moeda"]
    return None


def nome_visivel(ln: dict) -> str | None:
    nome = ln.get("nome") or ""
    return nome if nome and nome.upper() != str(ln["ticker"]).upper() else None


def largura_peso(v: float, escala: float) -> float:
    """Largura (%) da barra de peso, relativa ao maior peso; mínimo 2 quando há peso."""
    return max(2.0, min(100.0, v / escala * 100)) if escala > 0 and v > 0 else 0


def maior_peso(tabela: dict) -> float:
    return max((ln["pct_patrimonio"] for g in tabela.get("grupos") or [] for ln in g["linhas"]),
               default=0.0)


def aviso_ausentes(ausentes: list[str] | None) -> str | None:
    nomes = [a for a in (ausentes or []) if a]
    return ", ".join(nomes) if nomes else None


def _linha(ln: dict, grupo: str, escala: float, hoje: date | None) -> dict[str, Any]:
    ap = aporte(ln.get("primeiro_aporte"), ln.get("aporte_fonte"), hoje)
    pm_orig = ln.get("preco_medio_moeda_original")
    return {
        "ticker": ln["ticker"],
        "tag": tag_ativo(ln, grupo),
        "nome": nome_visivel(ln),
        "total_investido": ln["total_investido"],
        "quantidade_texto": fmt_quantidade(ln["quantidade"]),
        "dividendos_12m": ln["dividendos_12m"] or None,
        "preco_medio": ln.get("preco_medio") or None,
        "preco_medio_usd": float(pm_orig) if pm_orig and ln.get("moeda") == "USD" and ln.get("preco_medio") else None,
        "valor_mercado": ln["valor_mercado"],
        "rentab_pct": ln.get("rentab_pct"),
        "pct_patrimonio": ln["pct_patrimonio"],
        "largura_peso": largura_peso(ln["pct_patrimonio"], escala),
        "pct_setor": ln.get("pct_setor"),
        "setor": ln.get("setor") or "—",
        "aporte_texto": ap["texto"],
        "aporte_nota": ap["nota"],
        "corretoras": list(ln.get("corretoras") or []),
    }


def montar_tela_tabela(tabela: dict, fontes_ausentes: list[str] | None,
                       hoje: date | None = None) -> dict[str, Any] | None:
    """Payload da tabela para a web; None quando não há grupos."""
    grupos = tabela.get("grupos") or []
    if not grupos:
        return None
    tot = tabela.get("total") or {}
    escala = maior_peso(tabela)
    n_cls = len(grupos)
    return {
        "titulo": TITULO,
        "n_ativos": tot.get("n", 0),
        "n_tipos": n_cls,
        "rotulo_tipos": "tipo" if n_cls == 1 else "tipos",
        "colunas": [{"rotulo": r, "alinhamento": a, "dica": d} for r, a, d in COLUNAS],
        "grupos": [{
            "grupo": g["grupo"],
            "cor": cor_grupo(g["grupo"]),
            "icone": icone_grupo(g["grupo"]),
            "rotulo_n": rotulo_ativos(g["n"]),
            "total_investido": g["total_investido"],
            "dividendos_12m": g["dividendos_12m"] or None,
            "valor_mercado": g["valor_mercado"],
            "pct_patrimonio": g["pct_patrimonio"],
            "linhas": [_linha(ln, g["grupo"], escala, hoje) for ln in g["linhas"]],
        } for g in grupos],
        "total": {
            "n": tot.get("n", 0),
            "total_investido": tot.get("total_investido"),
            "dividendos_12m": tot.get("dividendos_12m") or None,
            "valor_mercado": tot.get("valor_mercado"),
            "pct_patrimonio": tot.get("pct_patrimonio"),
        },
        "rodape": [list(p) for p in RODAPE],
        "aviso_ausentes": aviso_ausentes(fontes_ausentes),
    }
```

Nota para o implementador: o teste `[neg for neg, _ in tela["rodape"]]` funciona com listas de 2 itens. `None` em `dividendos_12m`/`preco_medio` é o "—" do Streamlit (`_cel_div` e `_cel_preco_medio` mostram "—" quando o valor é falso).

- [ ] **Step 5: `design/tabela_posicoes.py` delega ao núcleo**

Trocar as definições locais pelas do núcleo, mantendo o HTML:
- `_COR_GRUPO`, `_COR_OUTROS`, `_ICONE_GRUPO`, `_COLUNAS` → removidos; usar `pt.cor_grupo`, `pt.icone_grupo`, `pt.COLUNAS`, `pt.TITULO`.
- `_num_br = pt.num_br`; `fmt_quantidade = pt.fmt_quantidade` (o nome público continua importável de `design.tabela_posicoes`).
- `fmt_data_aporte(iso, fonte, hoje=None)`: continua no design e continua chamando `date.today()` do PRÓPRIO módulo (o golden faz monkeypatch em `tp.date`):

```python
def fmt_data_aporte(iso: str | None, fonte: str | None, hoje: date | None = None) -> str:
    """Célula do 1º aporte: data + tempo de carteira, ou a razão de não ter data."""
    a = pt.aporte(iso, fonte, hoje or date.today())
    if a["texto"] is None:
        return '<span class="tp-nil">—</span>'
    return f'{a["texto"]}<span class="tp-sm">{_e(a["nota"])}</span>'
```

  Atenção: no caso ABERTURA o original NÃO escapa a nota ("posição de abertura" não tem caractere especial, então `_e` não muda nada) — o golden confirma.
- `_cel_ativo(ln)`: `tag = pt.tag_ativo(ln, ln.get("_grupo"))`, `nome = pt.nome_visivel(ln)`; HTML igual.
- `_cel_peso(v, escala)`: `largura = pt.largura_peso(v, escala)`; mesmo `f"{largura:.1f}%"`.
- `render_tabela_posicoes`: `maior_peso = pt.maior_peso(tabela)`; contagem de ativos do grupo com `pt.rotulo_ativos(g["n"])`; rodapé montado com `"".join(f"<b>{neg}</b>{txt}" for neg, txt in pt.RODAPE)` mais o aviso: `a = pt.aviso_ausentes(fontes_ausentes)` → `f' <b>Indisponível agora:</b> {_e(a)} — as células que dependem disso ficam "—".'` quando `a`.

Run: `… -m pytest tests/test_investimentos_posicoes_tela.py tests/test_carteira_tabela.py -q` → PASS (golden idêntico).

- [ ] **Step 6: Gêmeos e commit**

`grep -rn "_COR_GRUPO\|_ICONE_GRUPO\|fmt_data_aporte\|fmt_quantidade" --include=*.py .` — todo uso restante aponta para o design (que delega) ou para o núcleo. Rodar `py -3.12 -m ruff check core/investimentos_posicoes_tela.py design/tabela_posicoes.py tests/test_investimentos_posicoes_tela.py` e `… -m pytest tests/test_categorias.py tests/test_lacunas_guarda.py -q`.

```bash
git add core/investimentos_posicoes_tela.py design/tabela_posicoes.py tests/test_investimentos_posicoes_tela.py
git commit -m "Posicoes: regras da tabela num nucleo sem Streamlit; design delega com HTML identico"
```

---

### Task 2: Núcleo dos cards por classe + golden do HTML

**Files:**
- Create: `tests/fixtures/cards_posicoes_golden.json` (gerado no Step 1, antes da mudança)
- Create: `tests/test_investimentos_cards_tela.py`
- Create: `core/investimentos_cards_tela.py`
- Modify: `views/investimentos.py` (`_get_logos`, `_header_classe`, `_card_ativo` delegam; `_cards_por_classe` continua lá, com a mesma chamada)
- Modify: `tests/test_carteira_tesouro_pela_curva.py` (só a linha que faz `inspect.getsource(inv._card_ativo)`; ver Global Constraints)

**Interfaces:**
- Consumes: `core.utils.fmt_moeda`.
- Produces (usado na Task 3):
  - `url_logo(ticker: str) -> str`, `logos(tickers) -> dict[str, str]`
  - `cabecalho_classe(cls_info: dict, renda: float) -> dict` → `{"nome", "cor", "n", "rotulo_n", "valor_mercado", "valor_mercado_texto", "pct_carteira", "pct_texto", "retorno_pct", "retorno_texto", "seta", "tom"}`
  - `card_ativo(pos: dict, renda: float) -> dict` → `{"ticker", "nome_curto", "iniciais", "classe", "cor", "metricas": [{"rotulo", "valor", "tom"}], "cotacao": {"icone", "rotulo", "ponto_tom"}}`
  - `classes_com_cards(posicoes, por_classe, renda_por_ticker) -> list[dict]` → `[{"cabecalho": <cabecalho_classe>, "cards": [<card_ativo> + {"logo": url}]}]`
  - Tons possíveis: `"positivo"`, `"negativo"`, `"neutro"`, `"alerta"`, `"invest"` (roxo do YoC), `"sem_base"`, `"suave"` (var(--app-subtle)), `"muted"` (var(--app-muted)).

- [ ] **Step 1: Golden ANTES da mudança**

Escrever `tests/test_investimentos_cards_tela.py` com posições sintéticas que cubram: `custo_fonte` em `snapshot`, `mercado_fallback`, `informado_pelo_usuario`, `preco_medio_estimado`, `cambio_atual_estimado` (moeda USD, com `total_investido_moeda_original` e `preco_medio_moeda_original`); `cotacao_fonte` em `live`, `stale`, `curva_tesouro`, `curva_tesouro_antiga`, `snapshot`; uma com `sem_marcacao=True`; uma com `rentab_pct=None`; quantidades inteira (100) e fracionária (0.123456 e 1234.5); `renda` 0 e > 0; um nome com mais de 22 caracteres. Tickers só sintéticos (AAAA3, BBBB4, CCCC11, ZZZZ34, TIPCA2029, AAAA3F para o caso do sufixo F nos logos).

```python
from __future__ import annotations

import json
from pathlib import Path

import views.investimentos as inv

GOLDEN = Path(__file__).parent / "fixtures" / "cards_posicoes_golden.json"


def _base(**kw):
    p = {"ticker": "AAAA3", "nome": "Empresa A", "classe": "Ações", "setor": "Bancos",
         "moeda": "BRL", "cor": "#4C9BE8", "quantidade": 100, "preco_medio": 10.0,
         "preco_atual": 12.0, "total_investido": 1000.0, "valor_mercado": 1200.0,
         "rentab_pct": 20.0, "rentab_moeda": "BRL", "pct_carteira": 25.0,
         "custo_fonte": "snapshot", "cotacao_fonte": "live"}
    p.update(kw)
    return p


CASOS = {
    "snapshot_live": (_base(), 50.0),
    "fallback_stale": (_base(custo_fonte="mercado_fallback", cotacao_fonte="stale", quantidade=0.123456), 0.0),
    "usuario_curva": (_base(ticker="TIPCA2029", nome="Tesouro IPCA+ 2029 com nome longo", classe="Tesouro Direto",
                            custo_fonte="informado_pelo_usuario", cotacao_fonte="curva_tesouro"), 0.0),
    "estimado_curva_antiga": (_base(custo_fonte="preco_medio_estimado", cotacao_fonte="curva_tesouro_antiga",
                                    valor_mercado=800.0, preco_atual=8.0, rentab_pct=-20.0), 10.0),
    "cambio_snapshot": (_base(ticker="ZZZZ34", moeda="USD", custo_fonte="cambio_atual_estimado",
                              cotacao_fonte="snapshot", total_investido_moeda_original=200.0,
                              preco_medio_moeda_original=2.0, quantidade=1234.5), 5.0),
    "sem_marcacao": (_base(ticker="CCCC11", sem_marcacao=True, rentab_pct=None), 0.0),
    "sem_rentab": (_base(ticker="BBBB4", rentab_pct=None, diferenca_reais=-50.0), 0.0),
}
CLASSE = {"nome": "Ações", "cor": "#4C9BE8", "num_ativos": 2, "valor_mercado": 2000.0,
          "total_investido": 1800.0, "pct_carteira": 40.0}


def _capturar() -> dict:
    """HTML do Streamlit de hoje: cards, cabeçalhos (via st.markdown) e logos."""
    saida = {"cards": {k: inv._card_ativo(p, r, "https://x/AAAA.png") for k, (p, r) in CASOS.items()},
             "cards_sem_logo": {k: inv._card_ativo(p, r) for k, (p, r) in CASOS.items()},
             "logos": inv._get_logos(("AAAA3", "AAAA3F", "CCCC11.SA", ""))}
    cabecalhos = []
    import streamlit as st
    original = st.markdown
    try:
        st.markdown = lambda html, **kw: cabecalhos.append(html)
        inv._header_classe(CLASSE, 100.0)
        inv._header_classe({**CLASSE, "num_ativos": 1, "valor_mercado": 1000.0}, 0.0)
        inv._header_classe({**CLASSE, "total_investido": 0.0}, 0.0)
    finally:
        st.markdown = original
    saida["cabecalhos"] = cabecalhos
    return saida


def test_html_igual_ao_golden():
    assert _capturar() == json.loads(GOLDEN.read_text(encoding="utf-8"))
```

Se `_header_classe` chamar `st.markdown` por outro caminho (ex.: `from streamlit import markdown`), trocar por `monkeypatch.setattr(inv.st, "markdown", …)` — conferir o import da view antes. Gerar o golden uma vez:

```bash
cd /c/dev/dfu-app4-web-inv-analise3 && PYTHONIOENCODING=utf-8 py -3.12 - <<'EOF'
import json, pathlib, sys
sys.path.insert(0, "tests")
import test_investimentos_cards_tela as t
pathlib.Path("tests/fixtures/cards_posicoes_golden.json").write_text(
    json.dumps(t._capturar(), ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
EOF
```

Run: `… -m pytest tests/test_investimentos_cards_tela.py -q` → PASS. Commit do teste + golden: `git commit -m "Posicoes: golden do HTML dos cards antes da extracao"`.

- [ ] **Step 2: Testes do núcleo (falham)**

```python
import core.investimentos_cards_tela as ct


def test_logos():
    assert ct.url_logo("AAAA3") == "https://raw.githubusercontent.com/thefintz/icones-b3/main/icones/AAAA3.png"
    assert ct.url_logo("AAAA3F").endswith("/AAAA3.png")
    assert ct.url_logo("CCCC11.SA").endswith("/CCCC11.png")
    assert ct.logos(["AAAA3", ""]) == {"AAAA3": ct.url_logo("AAAA3")}


def test_cabecalho():
    c = ct.cabecalho_classe(CLASSE, 100.0)
    assert c["rotulo_n"] == "2 ativos" and c["tom"] == "positivo" and c["seta"] == "▲"
    assert c["retorno_texto"] == "16,67%".replace(",", ".")  # f"{abs(rsc):.2f}%": (2000+100-1800)/1800
    assert ct.cabecalho_classe({**CLASSE, "total_investido": 0.0}, 0.0)["retorno_pct"] == 0.0


def test_card_metricas_e_tons():
    c = ct.card_ativo(*CASOS["snapshot_live"])
    rot = [m["rotulo"] for m in c["metricas"]]
    assert len(rot) == 11 and rot[0] == "Peso na carteira"
    assert c["cotacao"] == {"icone": "🟢", "rotulo": "🟢 Cotação (mercado atual)", "ponto_tom": "positivo"}
    assert c["iniciais"] == "AAAA3" and c["nome_curto"] == "Empresa A"
    u = ct.card_ativo(*CASOS["usuario_curva"])
    assert u["nome_curto"] == "Tesouro IPCA+ 2029 com"
    assert any(m["rotulo"] == "Custo informado por você" for m in u["metricas"])
    f = ct.card_ativo(*CASOS["fallback_stale"])
    assert next(m for m in f["metricas"] if m["rotulo"] == "Custo investido")["valor"] == "Não informado"
    assert next(m for m in f["metricas"] if m["rotulo"] == "Quantidade")["valor"] == "0.123456"
    s = ct.card_ativo(*CASOS["sem_marcacao"])
    assert any(m["valor"] == "Sem marcação" and m["tom"] == "suave" for m in s["metricas"])
    a = ct.card_ativo(*CASOS["estimado_curva_antiga"])
    assert a["cotacao"]["rotulo"] == "🟠 Cotação (curva do Tesouro desatualizada)"


def test_classes_com_cards():
    pos = [dict(CASOS["snapshot_live"][0], classe_key="acoes")]
    por_classe = [{"key": "acoes", **CLASSE}, {"key": "fiis", **CLASSE, "nome": "FIIs"}]
    out = ct.classes_com_cards(pos, por_classe, {"AAAA3": 50.0})
    assert len(out) == 1 and out[0]["cabecalho"]["nome"] == "Ações"
    assert out[0]["cards"][0]["logo"] == ct.url_logo("AAAA3")
```

O implementador DEVE ler `views/investimentos.py::_cards_por_classe` antes de escrever `test_classes_com_cards` e ajustar as chaves (`classe_key`/`key` acima são suposição): o agrupamento tem de reproduzir exatamente a seleção e a ordem do `_cards_por_classe` de hoje. O texto esperado em `test_cabecalho` é o de `f"{abs(rsc):.2f}%"` com ponto decimal (o Streamlit usa ponto aqui; manter): `"16.67%"`.

- [ ] **Step 3: Escrever `core/investimentos_cards_tela.py`**

Mover para cá, linha a linha, a lógica de `_card_ativo` (views/investimentos.py, ~1961–2085) e de `_header_classe` (~1938–1958), devolvendo dados em vez de HTML:
- Cada cor literal vira um tom: `_COR_POSITIVO`→`"positivo"`, `_COR_NEGATIVO`→`"negativo"`, `_COR_NEUTRO`→`"neutro"`, `_COR_ALERTA`→`"alerta"`, `_COR_ROXO`→`"invest"`, `_COR_SEM_BASE`→`"sem_base"`, `"var(--app-subtle)"`→`"suave"`, `"var(--app-muted)"`→`"muted"`.
- `cotacao`: o mapa de `cotacao_fonte` vira a constante `FONTES_COTACAO = {"live": ("🟢", "mercado atual"), "stale": ("🟠", "mercado desatualizado"), "curva_tesouro": ("🟢", "curva do Tesouro"), "curva_tesouro_antiga": ("🟠", "curva do Tesouro desatualizada")}` com padrão `("🟡", "snapshot")`. `rotulo = f"{icone} Cotação ({label})"` (SEM o ponto: a view acrescenta `" " + dot`). `ponto_tom` = positivo se `preco_atual >= preco_medio`.
- `metricas`: as mesmas 11 linhas, na mesma ordem, com os mesmos textos (inclusive `fmt_moeda`, o `f"{x:.2f}%"`, o `US$ {x:,.2f}` e a esquisitice da Quantidade, copiada idêntica). A linha da cotação tem `rotulo` = `cotacao["rotulo"]` e a view acrescenta o ponto.
- `iniciais = ticker[:5]`; `nome_curto = nome[:22] if len(nome) > 22 else nome`.
- `cabecalho_classe`: `rotulo_n = f'{n} ativo{"s" if n != 1 else ""}'`, `valor_mercado_texto = fmt_moeda(vm)`, `pct_texto = f"{pct:.1f}%"`, `retorno_texto = f"{abs(rsc):.2f}%"`, `seta`, `tom`; `cor = cls_info.get("cor")` (None quando ausente: a view mantém o padrão `"var(--app-subtle)"`).
- `url_logo`/`logos`: mesma regra de `_get_logos` (`removesuffix(".SA")`; tira o "F" final quando `len > 4`), com `ICONES_B3_CDN = "https://raw.githubusercontent.com/thefintz/icones-b3/main/icones"`.
- `classes_com_cards`: a mesma seleção/ordem de `_cards_por_classe` (renda por classe, posições por classe, só classes com posições), sem `st.*`.

Run: `… -m pytest tests/test_investimentos_cards_tela.py -q` → os testes do núcleo passam; o golden continua passando (a view ainda não mudou).

- [ ] **Step 4: A view delega**

Em `views/investimentos.py`:
- `_get_logos(tickers)` → `return ct.logos(tickers)` (mantém a assinatura e o `@st.cache_data`, se houver).
- `_header_classe(cls_info, renda_cls)` → pega `h = ct.cabecalho_classe(cls_info, renda_cls)` e monta o MESMO `st.markdown` com `cor = h["cor"] or "var(--app-subtle)"`, `cor_rsc = _COR_TOM_CARD[h["tom"]]`.
- `_card_ativo(pos, renda, logo_url="")` → `c = ct.card_ativo(pos, renda)`; o HTML (dot, rows, avatar, badge) fica na view, com `_COR_TOM_CARD = {"positivo": _COR_POSITIVO, "negativo": _COR_NEGATIVO, "neutro": _COR_NEUTRO, "alerta": _COR_ALERTA, "invest": _COR_ROXO, "sem_base": _COR_SEM_BASE, "suave": "var(--app-subtle)", "muted": "var(--app-muted)"}`. A linha da cotação: `f'{c["cotacao"]["rotulo"]} {dot}'`, `dot` com a cor `_COR_TOM_CARD[c["cotacao"]["ponto_tom"]]`.
- `_cards_por_classe` pode usar `ct.classes_com_cards` para os dados e seguir com `st.columns(4, gap="small")`, `<br>` entre blocos e `_card_ativo(pos, renda, logo)` — o teste `tests/test_investimentos_analise_ui.py` procura `"_cards_por_classe("` e o toggle `analise_vg_cards` não muda.
- `_f_logo` (fundos) NÃO muda nesta etapa (outro HTML, outra tela).

Em `tests/test_carteira_tesouro_pela_curva.py`, na função `test_tela_diz_que_a_curva_esta_desatualizada`, trocar só a primeira asserção:

```python
    import core.investimentos_cards_tela as _cards
    assert "curva do Tesouro desatualizada" in inspect.getsource(_cards)
```

Run: `… -m pytest tests/test_investimentos_cards_tela.py tests/test_carteira_tesouro_pela_curva.py tests/test_preco_medio_informado.py tests/test_investimentos_analise_ui.py tests/test_portfolio_global_view.py -q` → PASS (golden idêntico).

- [ ] **Step 5: Gêmeos, ruff e commit**

`grep -rn "icones-b3\|_get_logos\|_card_ativo\|_header_classe" --include=*.py .` — as constantes do CDN em `views/carteira20_b3.py`, `views/empresas_b3.py`, `views/fiis.py` e `_f_logo` ficam (outras telas; o PR registra o motivo). `ruff check` nos arquivos tocados; `pytest tests/test_categorias.py tests/test_lacunas_guarda.py -q`.

```bash
git add core/investimentos_cards_tela.py views/investimentos.py tests/test_investimentos_cards_tela.py tests/test_carteira_tesouro_pela_curva.py
git commit -m "Posicoes: regras dos cards por classe num nucleo; view delega com HTML identico"
```

---

### Task 3: Rota `GET /api/investimentos/analise/posicoes` + nota pendente

**Files:**
- Modify: `api/investimentos_payload.py` (nova `montar_analise_posicoes`; texto novo de `NOTA_PENDENTE_VG`)
- Modify: `api/telas/investimentos.py` (rota)
- Modify: `tests/test_api_investimentos_payload_analise.py` (teste da linha ~122 com o texto novo; testes novos)
- Modify: `web/src/telas/investimentos/` fixture de teste que repete `nota_pendente` (procurar com `grep -rn "nota_pendente" web/src`)

**Interfaces:**
- Consumes: `_carteira()`, `_proventos(avisos)`, `ler_fonte`, `get_extras_tabela`, `montar_tabela` (`core.carteira_tabela`), `pt.montar_tela_tabela`, `ct.classes_com_cards`.
- Produces: `montar_analise_posicoes() -> dict` com `{"tem_posicoes": bool, "tabela": <montar_tela_tabela> | None, "classes": <classes_com_cards>, "avisos": list[str], "detalhes": list[str]}`; rota `GET /api/investimentos/analise/posicoes`.

- [ ] **Step 1: Testes (falham)**

No arquivo de testes da análise, seguir o padrão dos testes de `montar_analise_desempenho` (mesmo monkeypatch de `_carteira`/`_proventos`/`get_extras_tabela` pelo módulo `ip`):

```python
def test_posicoes_monta_tabela_e_cards(monkeypatch):
    posicoes = [<2 posições sintéticas, AAAA3 e CCCC11, com os campos de _base() da Task 2>]
    monkeypatch.setattr(ip, "_carteira", lambda: {"posicoes": posicoes, "por_classe": [<classes sintéticas>], "data_source": "real"})
    monkeypatch.setattr(ip, "_proventos", lambda avisos: {"por_ativo_12m": [{"ticker": "AAAA3", "total": 50.0}]})
    monkeypatch.setattr(ip, "get_extras_tabela", lambda: {"primeiro_aporte": {}, "corretoras": {}, "fontes_ausentes": ["corretoras"]})
    out = ip.montar_analise_posicoes()
    assert out["tem_posicoes"] is True
    assert out["tabela"]["n_ativos"] == 2 and out["tabela"]["aviso_ausentes"] == "corretoras"
    assert out["classes"][0]["cards"][0]["ticker"] in {"AAAA3", "CCCC11"}


def test_posicoes_sem_posicoes(monkeypatch):
    monkeypatch.setattr(ip, "_carteira", lambda: {"posicoes": [], "por_classe": [], "data_source": "real"})
    monkeypatch.setattr(ip, "_proventos", lambda avisos: None)
    out = ip.montar_analise_posicoes()
    assert out == {"tem_posicoes": False, "tabela": None, "classes": [], "avisos": [], "detalhes": []}


def test_posicoes_extras_falha_vira_aviso(monkeypatch):
    <como o primeiro, com get_extras_tabela levantando RuntimeError>
    out = ip.montar_analise_posicoes()
    assert any("Fonte indisponível: extras da tabela" in a for a in out["avisos"])
    assert out["tabela"] is not None


def test_posicoes_nao_escreve_lacuna(monkeypatch):
    <patch dos 4 escritores: design.lacunas.aviso_lacuna, design.lacunas.registrar_lacuna,
     core.lacunas.registrar_lacuna, core.lacunas.registro.registrar_lacuna — cada um levanta AssertionError>
    ip.montar_analise_posicoes()  # com extras falhando e proventos None
```

Nos testes de rota (o arquivo que já testa `/api/investimentos/analise/desempenho` com `TestClient`): acrescentar `/api/investimentos/analise/posicoes` à parametrização do 503 (`TelaIndisponivel` de `_carteira`) e um teste de que `POST` na rota devolve 405. Atualizar o teste que fixa `ip.NOTA_PENDENTE_VG` para o texto novo:

`"Os valuations da carteira e o editor de preço médio ainda estão no Streamlit."`

Run → FAIL.

- [ ] **Step 2: Implementar**

```python
NOTA_PENDENTE_VG = "Os valuations da carteira e o editor de preço médio ainda estão no Streamlit."


def montar_analise_posicoes() -> dict[str, Any]:
    """Tabela "Posições por tipo de ativo" e cards por classe (Análise → Visão Geral)."""
    carteira = _carteira()
    posicoes = carteira.get("posicoes") or []
    avisos: list[str] = []
    if not posicoes:
        return {"tem_posicoes": False, "tabela": None, "classes": [], "avisos": avisos, "detalhes": []}
    proventos = _proventos(avisos) or {}
    renda_por_ticker = {a["ticker"]: a["total"] for a in proventos.get("por_ativo_12m", [])}
    extras = ler_fonte("extras da tabela", get_extras_tabela, {}, avisos)
    tabela = pt.montar_tela_tabela(montar_tabela(posicoes, renda_por_ticker, extras),
                                   extras.get("fontes_ausentes"))
    classes = ct.classes_com_cards(posicoes, carteira.get("por_classe") or [], renda_por_ticker)
    return {"tem_posicoes": True, "tabela": _json_seguro(tabela), "classes": _json_seguro(classes),
            "avisos": avisos, "detalhes": []}
```

`_json_seguro`: usar o conversor de numpy/pandas que o módulo já tem (a função ao redor da linha ~660 que faz `v.item()`; usar o nome real dela). `get_extras_tabela` é buscado pelo módulo `ip` (já importado lá) para o monkeypatch funcionar; importar `montar_tabela` de `core.carteira_tabela` e os núcleos como `import core.investimentos_posicoes_tela as pt` e `import core.investimentos_cards_tela as ct`. Sem cache novo.

Rota em `api/telas/investimentos.py`, junto das outras de análise:

```python
@router.get("/investimentos/analise/posicoes")
def analise_posicoes() -> dict:
    return montar_analise_posicoes()
```

Atualizar a fixture web que repete o texto antigo de `nota_pendente` (`grep -rn "nota_pendente" web/src`).

Run: `… -m pytest tests/test_api_investimentos_payload_analise.py tests/test_api_*investimentos*.py -q` → PASS. `ruff check` nos tocados.

- [ ] **Step 3: Commit**

```bash
git add api/investimentos_payload.py api/telas/investimentos.py tests/test_api_investimentos_payload_analise.py <arquivo de teste de rota> <fixture web>
git commit -m "Posicoes: rota GET da tabela e dos cards por classe"
```

---

### Task 4: Front `AnalisePosicoes.tsx`

**Files:**
- Modify: `web/src/telas/investimentos/tipos.ts` (tipos `PosicoesInvest`, `TabelaPosicoes`, `GrupoPosicoes`, `LinhaPosicao`, `ClasseCards`, `CardAtivo`, `MetricaCard`, `TomCard`)
- Modify: `web/src/telas/investimentos/api.ts` (`buscarAnalisePosicoes()` → `buscarJson<PosicoesInvest>(\`${RAIZ}/analise/posicoes\`)`)
- Create: `web/src/telas/investimentos/AnalisePosicoes.tsx`
- Create: `web/src/telas/investimentos/AnalisePosicoes.test.tsx`
- Modify: `web/src/telas/investimentos/AnaliseVisaoGeral.tsx` (renderiza `<AnalisePosicoes />` logo depois de `<AnaliseDesempenho />`, dentro do mesmo `v.tem_posicoes &&`)

**Interfaces:**
- Consumes: payload da Task 3 (nomes exatos das chaves acima); kit: `CarregaDados`, `Secao`, `Avisos`, `useFiltroUrl`; `corDoTom` de `@/lib/tons`; `moeda`, `casasFixas`, `valido` de `@/lib/format`.
- Produces: componente `AnalisePosicoes` (export nomeado).

Desenho (mudanças de layout em relação ao Streamlit, todas listadas no PR):
1. Tabela própria (`<table>`), cabeçalho fixo (sticky) e primeira coluna fixa; linha de grupo com faixa da cor do grupo; barra de peso com `width: ${largura_peso}%`.
2. Chips de legenda com a cor do grupo e `casasFixas(pct, 1)%`.
3. Rodapé: cada par de `rodape` vira `<b>{neg}</b>{texto}`; `aviso_ausentes` vira `<b>Indisponível agora:</b> {aviso} — as células que dependem disso ficam "—".`
4. Card: logo em `<img src={logo} alt="">` sobre as iniciais, com `onError` que esconde a imagem.
5. Toggle "Ver posições em cards, por classe" é um botão (`aria-pressed`) ligado a `useFiltroUrl("cards", "", ["", "1"])`; grade responsiva `grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4`.

Formatação (só `format.ts`): valores em R$ com `moeda(v)`; `null` vira "—"; percentuais com `${casasFixas(v, 2)}%` (% patrimônio) e `${casasFixas(v, 1)}%` (% do setor, rentab com ▲/▼ pelo sinal, que a API manda cru — o sinal só escolhe a seta e a classe de cor, como o Streamlit); preço médio em US$: `US$ ${casasFixas(v, 2)}`. `quantidade_texto`, `aporte_texto`, `aporte_nota` e todos os textos do card vêm prontos da API. Cor dos tons do card: `positivo|negativo|neutro|alerta|invest` → `corDoTom`; `suave|sem_base` → `var(--texto-suave)`; `muted` → `var(--texto)`.

Título da seção: "🗂️ Posições da Carteira" (o `_secao_titulo_orig` do Streamlit). Sem posições (`tem_posicoes` falso): o componente não desenha nada (a Visão Geral já mostra `info_sem_posicoes`).

- [ ] **Step 1: Testes (falham)** — `AnalisePosicoes.test.tsx`, com `mockarApi` (chave `posicoes`) e fixture sintética (AAAA3, CCCC11, ZZZZ34, TIPCA2029):
  - desenha o título, a legenda com 1 chip por grupo e a linha de total `Total · 4 ativos`;
  - mostra "—" para `dividendos_12m: null` e `preco_medio: null`;
  - mostra `US$ 480,00` no ZZZZ34 e a tag `USD`;
  - mostra o rodapé com "Indisponível agora:" quando `aviso_ausentes` vem;
  - o botão "Ver posições em cards, por classe" começa com `aria-pressed="false"`; ao clicar, aparecem o cabeçalho da classe e 11 linhas de métrica no card do AAAA3, e a URL ganha `cards=1`;
  - `tem_posicoes: false` não desenha a seção;
  - `AnaliseVisaoGeral` com `tem_posicoes: true` desenha `AnalisePosicoes` (atualizar `Analise.test.tsx`: o `mockarApi` ganha a chave `posicoes`).

Run: `cd /c/dev/dfu-app4-web-inv-analise3/web && npx vitest run src/telas/investimentos` → FAIL.

- [ ] **Step 2: Implementar** os tipos, `buscarAnalisePosicoes`, `AnalisePosicoes.tsx` (usar `CarregaDados` como em `AnaliseDesempenho.tsx`) e a inclusão em `AnaliseVisaoGeral.tsx`.

- [ ] **Step 3: Verificar** — `npx vitest run`, `npm run lint`, `npx tsc -b`, `npm run build` (no `web/`). Todos verdes, salvo os flakes conhecidos.

- [ ] **Step 4: Commit**

```bash
git add web/src/telas/investimentos/tipos.ts web/src/telas/investimentos/api.ts web/src/telas/investimentos/AnalisePosicoes.tsx web/src/telas/investimentos/AnalisePosicoes.test.tsx web/src/telas/investimentos/AnaliseVisaoGeral.tsx web/src/telas/investimentos/Analise.test.tsx
git commit -m "Posicoes: tabela e cards por classe na web"
```
