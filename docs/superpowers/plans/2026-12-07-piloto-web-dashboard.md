# Piloto "web": Dashboard Geral em React + API — Plano de Implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Entregar a tela Dashboard Geral em React (gráficos animados, tema claro/escuro) lendo uma API local fina, para medir se vale migrar o app4 do Streamlit.

**Architecture:** `core/dashboard_geral_calc.py` (novo, sem Streamlit) guarda as contas que hoje moram dentro da view; a view e a API chamam a mesma função (regra "gêmeos"). `api/` (FastAPI, só `127.0.0.1`) monta um JSON único chamando as mesmas funções de `core/` que `views/dashboard_geral.py::render` chama. `web/` (Vite + React + Tailwind + shadcn + Recharts) só desenha: nenhuma regra financeira no TypeScript.

**Tech Stack:** Python 3.12, FastAPI 0.133, uvicorn 0.41, pytest; Node 24, npm 11, Vite, React 19 + TypeScript, Tailwind v4, shadcn/ui, Recharts, Vitest + Testing Library.

## Global Constraints

Copiadas do spec `docs/superpowers/specs/2026-12-07-piloto-web-dashboard-design.md` e do `CLAUDE.md`:

- A API escuta só `127.0.0.1`; CORS libera só a origem do Vite local.
- O repositório é público: nenhum dado real em código, fixture, teste ou PR. Testes usam dados sintéticos (ou `MOCK_MODE`).
- Nenhuma escrita no banco. Nenhuma credencial nova.
- `core/` não muda de comportamento. Nenhum arquivo existente de `views/` é removido.
- `web/` só desenha. Sem regra financeira no TypeScript.
- Número vem formatado só no front; a API manda valor bruto.
- Fonte que falha vem nomeada em `avisos`, nunca some.
- Branch nova, separada de `fix/ipca-pessoal-ajustes`. Pastas novas: `api/`, `web/`.
- Gêmeos: onde a view faz conta própria, a conta sobe para um módulo sem Streamlit e as duas telas chamam a mesma função.
- Configurações (Mapa do App, Documentação, Grau de Confiança): o piloto não entra no menu do Streamlit, então as três abas não mudam. Dizer isso no PR.
- Rodar pytest com o Python 3.12: `py -3.12 -m pytest ...` (não o `python` do PATH).
- Commits: terminar a mensagem com `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`. Nada de push nem PR sem o usuário pedir.

## Estrutura de arquivos

| Arquivo | Responsabilidade |
|---|---|
| `core/dashboard_geral_calc.py` (novo) | Contas puras do Dashboard Geral, sem Streamlit: período, Brasil×exterior, N efetivo, rótulos, tons dos KPIs, textos de leitura |
| `views/dashboard_geral.py` (muda) | Passa a importar essas contas em vez de defini-las |
| `api/__init__.py`, `api/dashboard_payload.py` (novos) | `montar_dashboard()`: lê o `core/` e devolve o dict do JSON |
| `api/main.py` (novo) | App FastAPI, rota `GET /api/dashboard`, CORS local |
| `requirements-web.txt` (novo) | `fastapi`, `uvicorn`, `httpx` — fora do `requirements.txt` do Cloud |
| `tests/test_dashboard_geral_calc.py` (novo) | Contas compartilhadas + guarda de gêmeos |
| `tests/test_api_dashboard_payload.py` (novo) | Montagem do JSON com dados sintéticos |
| `tests/test_api_dashboard_http.py` (novo) | Rota, CORS, falha da fonte base |
| `web/` (novo) | App React (ver Tasks 6–9) |
| `scripts/bench_piloto_web.py`, `docs/piloto_web_medicao.md` (novos) | Medição lado a lado |

## Contrato do JSON (referência para todas as tasks)

```jsonc
{
  "meta": {
    "periodo": "Dez 2026",
    "data_source": "real",            // real | mock | mock_fallback
    "fonte_rotulo": "Dados reais",
    "fonte_tom": "positivo",          // positivo | alerta | negativo | info
    "parcial_ate": "2026-12-07",      // ISO ou null
    "tem_caixa": true, "tem_carteira": true
  },
  "kpis": {
    "patrimonio_investido": {"valor": 1000.0, "num_ativos": 3},   // valor pode ser null
    "saldo_mes": {"valor": 4000.0, "status": "superavit", "rotulo_status": "positivo", "tom": "positivo"},
    "taxa_poupanca": {"valor": 55.0, "meta": 30.0, "sobra": 4000.0, "aportes": 1500.0,
                      "no_teto": false, "rotulo_status": "atingida", "tom": "positivo"},
    "rentabilidade": {"valor": 8.5, "tom": "positivo"},
    "proventos": {"mes": 12.5, "ano": 300.0}                      // null = fonte indisponível
  },
  "leitura_mes": "As despesas ficaram abaixo ...",                 // null sem caixa
  "historico_6m": [{"rotulo": "Jul/26", "ano": 2026, "mes": 7, "receitas": 0, "despesas": 0, "investimentos": 0}],
  "categorias_ano": {"ano": 2026, "itens": [{"nome": "Moradia", "gasto": 100.0, "pct": 50.0}]},
  "ano_a_ano": [{"ano": 2026, "receitas": 0, "despesas": 0, "investimentos": 0}],
  "raio_x": {
    "metricas": {"rentabilidade": 8.5, "pct_exterior": 20.0, "valor_exterior": 200.0, "n_efetivo": 2.3,
                 "top5_pct": 100.0, "maior_posicao": {"rotulo": "AAA3", "pct": 60.0}},
    "classes": [{"nome": "Ações", "valor": 600.0, "pct": 60.0, "cor": "#4C9BE8"}],
    "br_ext": {"brasil": 800.0, "exterior": 200.0},
    "top_posicoes": [{"rotulo": "AAA3", "ticker": "AAA3", "classe": "Ações", "valor": 600.0, "pct": 60.0, "cor": "#4C9BE8"}],
    "evolucao": [{"rotulo": "Jan/26", "mercado": 900.0, "investido": 800.0}]
  },
  "avisos": ["..."]
}
```

---

### Task 1: Worktree, branch e esqueleto

**Files:**
- Create: `api/__init__.py`, `requirements-web.txt`
- Copy into worktree: `docs/superpowers/specs/2026-12-07-piloto-web-dashboard-design.md`, `docs/superpowers/plans/2026-12-07-piloto-web-dashboard.md`
- Modify: `requirements-dev.txt` (adicionar `fastapi` e `httpx`)

**Interfaces:**
- Produces: worktree em `C:\dev\dfu-piloto-web` na branch `feat/piloto-web-dashboard`, saída de `origin/main`. Todas as tasks seguintes rodam dentro dela.

Por que worktree: o checkout atual tem alterações soltas em `fix/ipca-pessoal-ajustes`, e a pasta está no OneDrive (o `node_modules` sincronizaria milhares de arquivos). O worktree fica fora do OneDrive.

- [ ] **Step 1: Criar o worktree**

```powershell
git fetch origin main
git worktree add C:\dev\dfu-piloto-web -b feat/piloto-web-dashboard origin/main
```

Expected: `Preparing worktree (new branch 'feat/piloto-web-dashboard')`.

- [ ] **Step 2: Copiar spec e plano (ainda não estão no git) para o worktree**

```powershell
$src = "C:\Users\Tiago Barros\OneDrive\Área de Trabalho\Meus Arquivos\Projetos\Dashboard-Financeiro-Unificado"
New-Item -ItemType Directory -Force C:\dev\dfu-piloto-web\docs\superpowers\specs, C:\dev\dfu-piloto-web\docs\superpowers\plans | Out-Null
Copy-Item "$src\docs\superpowers\specs\2026-12-07-piloto-web-dashboard-design.md" C:\dev\dfu-piloto-web\docs\superpowers\specs\
Copy-Item "$src\docs\superpowers\plans\2026-12-07-piloto-web-dashboard.md" C:\dev\dfu-piloto-web\docs\superpowers\plans\
```

- [ ] **Step 3: Conferir dependências e criar os arquivos**

Dentro de `C:\dev\dfu-piloto-web`:

```powershell
py -3.12 -c "import fastapi, uvicorn, httpx; print(fastapi.__version__, uvicorn.__version__, httpx.__version__)"
```

Expected: três versões. Se `httpx` faltar, `py -3.12 -m pip install httpx` (o `TestClient` do FastAPI precisa dele).

Criar `api/__init__.py` (vazio) e `requirements-web.txt`:

```text
# Dependências do piloto web (api/). Fora do requirements.txt de propósito:
# o Streamlit Cloud não precisa delas.
fastapi>=0.133
uvicorn>=0.41
httpx>=0.27
```

Abrir `requirements-dev.txt` e acrescentar no fim as linhas `fastapi>=0.133` e `httpx>=0.27`, para o CI rodar os testes da API em vez de pulá-los.

- [ ] **Step 4: Confirmar que o `.env` não vai para o git**

```powershell
git check-ignore .env
```

Expected: imprime `.env`. (Para a Task 10, o usuário copia o `.env` dele para o worktree à mão. Nunca commitar.)

- [ ] **Step 5: Commit**

```powershell
git add api/__init__.py requirements-web.txt requirements-dev.txt docs/superpowers
git commit -m "Piloto web: spec, plano e esqueleto da API" -m "Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

---

### Task 2: Contas do Dashboard Geral num módulo sem Streamlit (gêmeos)

**Files:**
- Create: `core/dashboard_geral_calc.py`
- Create: `tests/test_dashboard_geral_calc.py`
- Modify: `views/dashboard_geral.py` (importar em vez de definir)

**Interfaces:**
- Produces (todas em `core.dashboard_geral_calc`):
  - `MESES_PT: dict[int, str]`, `ROTULO_STATUS_CAIXA: dict[str, str]`
  - `rotulo_do_periodo(tem_mes_corrente: bool, visao: dict, hoje: date) -> str`
  - `mes_parcial_ate(tem_mes_corrente: bool, hoje: date) -> date | None`
  - `is_exterior_position(pos: dict) -> bool`, `split_br_ext(posicoes: list) -> tuple[float, float]`
  - `n_efetivo(posicoes: list) -> float`, `top5_pct(posicoes: list) -> float`, `maior_posicao(posicoes: list) -> dict | None`
  - `maiores_posicoes(posicoes: list, n: int = 10) -> list[dict]` (ordem decrescente de `valor_mercado`)
  - `label_tesouro_codigo(ticker: str) -> str | None`, `is_rf_ou_tesouro(classe: str) -> bool`, `short_asset_label(label: str, max_len: int = 30) -> str`, `portfolio_position_label(pos: dict) -> str`
  - `tom_saldo(status: str) -> str`, `tom_taxa(taxa: float, de_caixa_anterior: bool) -> str`, `rotulo_taxa(taxa: float, de_caixa_anterior: bool) -> str`, `tom_rentabilidade(rentab: float) -> str`
  - `rotulo_fonte(fonte: str) -> tuple[str, str]` (rótulo, tom)
  - `leitura_do_mes(status: str) -> str`
  - Tons possíveis: `"positivo" | "alerta" | "negativo" | "info"`.

- [ ] **Step 1: Escrever os testes que falham**

`tests/test_dashboard_geral_calc.py`:

```python
from datetime import date

import core.dashboard_geral_calc as calc
import views.dashboard_geral as view

POSICOES = [
    {"ticker": "AAA3", "nome": "Empresa A", "classe": "Ações", "moeda": "BRL",
     "valor_mercado": 600.0, "pct_carteira": 60.0},
    {"ticker": "BBB11", "nome": "Fundo B", "classe": "FIIs", "moeda": "BRL",
     "valor_mercado": 200.0, "pct_carteira": 20.0},
    {"ticker": "VOO", "nome": "ETF C", "classe": "ETF Exterior", "moeda": "USD",
     "pais": "US", "valor_mercado": 200.0, "pct_carteira": 20.0},
]


def test_split_br_ext_separa_pelo_pais_ou_pela_moeda():
    assert calc.split_br_ext(POSICOES) == (800.0, 200.0)


def test_n_efetivo_e_o_inverso_do_hhi():
    # HHI = 0,36 + 0,04 + 0,04 = 0,44 -> 1/0,44 = 2,27 -> 2,3
    assert calc.n_efetivo(POSICOES) == 2.3
    assert calc.n_efetivo([]) == 0.0


def test_top5_e_maior_posicao_vem_do_pct_da_carteira():
    assert calc.top5_pct(POSICOES) == 100.0
    assert calc.maior_posicao(POSICOES)["ticker"] == "AAA3"
    assert calc.maior_posicao([]) is None


def test_maiores_posicoes_ordena_por_valor_e_corta():
    topo = calc.maiores_posicoes(POSICOES, n=2)
    assert [p["ticker"] for p in topo] == ["AAA3", "BBB11"]


def test_rotulo_do_periodo_segue_a_origem_dos_kpis():
    hoje = date(2026, 9, 1)
    assert calc.rotulo_do_periodo(True, {"mes_referencia": "Ago 2026"}, hoje) == "Set 2026"
    assert calc.rotulo_do_periodo(False, {"mes_referencia": "Ago 2026"}, hoje) == "Ago 2026"
    assert calc.rotulo_do_periodo(False, {}, hoje) == "Set 2026"


def test_mes_parcial_ate():
    hoje = date(2026, 12, 7)
    assert calc.mes_parcial_ate(True, hoje) == hoje
    assert calc.mes_parcial_ate(False, hoje) is None


def test_rotulos_de_ativo():
    assert calc.label_tesouro_codigo("TSELIC2029") == "Tesouro Selic 2029"
    assert calc.label_tesouro_codigo("XYZ") is None
    assert calc.portfolio_position_label({"ticker": "TIPCA2035", "classe": "Tesouro IPCA+"}) == "Tesouro IPCA+ 2035"
    assert calc.portfolio_position_label({"ticker": "AAA3", "nome": "Empresa A", "classe": "Ações"}) == "AAA3"
    assert calc.short_asset_label("x" * 40, 10) == "x" * 9 + "…"


def test_tons_dos_kpis():
    assert calc.tom_saldo("deficit") == "negativo"
    assert calc.tom_saldo("aportes_excedem_sobra") == "info"
    assert calc.tom_saldo("superavit") == "positivo"
    assert calc.tom_taxa(40.0, False) == "positivo"
    assert calc.tom_taxa(20.0, False) == "alerta"
    assert calc.tom_taxa(5.0, False) == "negativo"
    assert calc.tom_taxa(40.0, True) == "alerta"
    assert calc.rotulo_taxa(40.0, True) == "déficit no mês · aporte veio de caixa anterior"
    assert calc.rotulo_taxa(40.0, False) == "atingida"
    assert calc.rotulo_taxa(10.0, False) == "em acompanhamento"
    assert calc.tom_rentabilidade(0.0) == "positivo"
    assert calc.tom_rentabilidade(-0.1) == "negativo"


def test_rotulo_fonte():
    assert calc.rotulo_fonte("real") == ("Dados reais", "positivo")
    assert calc.rotulo_fonte("mock_fallback") == ("Fallback demonstrativo", "negativo")
    assert calc.rotulo_fonte("mock") == ("Dados de demonstração", "alerta")


def test_leitura_do_mes():
    assert "déficit" in calc.leitura_do_mes("deficit")
    assert "aporte" in calc.leitura_do_mes("aportes_excedem_sobra")
    assert "se anularam" in calc.leitura_do_mes("equilibrio")
    assert "sobrou caixa" in calc.leitura_do_mes("superavit")


def test_a_view_usa_as_mesmas_funcoes_do_modulo_compartilhado():
    """Guarda de gêmeos: a view não pode voltar a ter cópia própria da conta."""
    assert view._split_br_ext is calc.split_br_ext
    assert view._n_efetivo is calc.n_efetivo
    assert view._rotulo_do_periodo is calc.rotulo_do_periodo
    assert view.mes_parcial_ate is calc.mes_parcial_ate
    assert view._portfolio_position_label is calc.portfolio_position_label
    assert view._short_asset_label is calc.short_asset_label
    assert view._is_exterior_position is calc.is_exterior_position
    assert view._MESES_PT is calc.MESES_PT
    assert view._ROTULO_STATUS_CAIXA is calc.ROTULO_STATUS_CAIXA
```

- [ ] **Step 2: Rodar e ver falhar**

```powershell
py -3.12 -m pytest tests/test_dashboard_geral_calc.py -v
```

Expected: FAIL com `ModuleNotFoundError: No module named 'core.dashboard_geral_calc'`.

- [ ] **Step 3: Criar o módulo**

`core/dashboard_geral_calc.py`:

```python
"""Contas do Dashboard Geral que não dependem de Streamlit.

A tela do Streamlit (``views/dashboard_geral.py``) e a API do piloto web
(``api/dashboard_payload.py``) chamam estas mesmas funções. Corrigir uma conta
aqui corrige as duas telas (regra "gêmeos" do CLAUDE.md).
"""
from __future__ import annotations

from datetime import date

MESES_PT = {
    1: "Jan", 2: "Fev", 3: "Mar", 4: "Abr",
    5: "Mai", 6: "Jun", 7: "Jul", 8: "Ago",
    9: "Set", 10: "Out", 11: "Nov", 12: "Dez",
}

#: Rótulo curto do estado do caixa, para o detalhe dos KPIs.
ROTULO_STATUS_CAIXA = {
    "deficit": "déficit de caixa",
    "aportes_excedem_sobra": "positivo · aportes acima da sobra",
    "equilibrio": "em equilíbrio",
    "superavit": "positivo",
}

_LEITURA_POR_STATUS = {
    "deficit": "As despesas superaram as receitas no período: houve déficit de caixa.",
    "aportes_excedem_sobra": (
        "As despesas ficaram abaixo das receitas; o que passou da renda foi "
        "aporte em investimentos, não consumo."
    ),
    "equilibrio": "Receitas e despesas se anularam no período.",
}
_LEITURA_PADRAO = "As despesas ficaram abaixo das receitas: sobrou caixa no mês."


def rotulo_do_periodo(tem_mes_corrente: bool, visao: dict, hoje: date) -> str:
    """Rótulo "Período" do cabeçalho, casado com a origem dos KPIs.

    Sem lançamento no mês corrente, receitas e despesas vêm de `fluxo_mes`, que
    é o último mês com dado. O rótulo era sempre o de hoje: em 1º de setembro a
    tela dizia "Set" sobre os números de agosto.
    """
    atual = f"{MESES_PT[hoje.month]} {hoje.year}"
    if tem_mes_corrente:
        return atual
    return visao.get("mes_referencia") or atual


def mes_parcial_ate(tem_mes_corrente: bool, hoje: date) -> date | None:
    """Dia de corte quando os KPIs são do mês corrente (sempre parcial: o dia
    de hoje ainda não fechou); None quando vêm do último mês fechado."""
    return hoje if tem_mes_corrente else None


def is_exterior_position(pos: dict) -> bool:
    pais = str(pos.get("pais") or pos.get("country") or "BR").upper()
    moeda = str(pos.get("moeda") or "BRL").upper()
    return pais not in ("", "BR") or moeda != "BRL"


def split_br_ext(posicoes: list) -> tuple[float, float]:
    br = sum(float(p.get("valor_mercado") or 0) for p in posicoes if not is_exterior_position(p))
    ext = sum(float(p.get("valor_mercado") or 0) for p in posicoes if is_exterior_position(p))
    return round(br, 2), round(ext, 2)


def n_efetivo(posicoes: list) -> float:
    if not posicoes:
        return 0.0
    hhi = sum((float(p.get("pct_carteira") or 0) / 100) ** 2 for p in posicoes)
    return round(1 / hhi, 1) if hhi > 0 else 0.0


def top5_pct(posicoes: list) -> float:
    ordenadas = sorted(posicoes, key=lambda p: float(p.get("pct_carteira") or 0), reverse=True)
    return sum(float(p.get("pct_carteira") or 0) for p in ordenadas[:5])


def maior_posicao(posicoes: list) -> dict | None:
    if not posicoes:
        return None
    return max(posicoes, key=lambda p: float(p.get("pct_carteira") or 0))


def maiores_posicoes(posicoes: list, n: int = 10) -> list[dict]:
    """As `n` maiores por valor de mercado, da maior para a menor."""
    return sorted(posicoes, key=lambda p: float(p.get("valor_mercado") or 0), reverse=True)[:n]


def label_tesouro_codigo(ticker: str) -> str | None:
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


def is_rf_ou_tesouro(classe: str) -> bool:
    nome_lower = (classe or "").lower()
    return any(k in nome_lower for k in ("tesouro", "renda fixa", "fundo rf", "fundo renda fixa"))


def short_asset_label(label: str, max_len: int = 30) -> str:
    texto = " ".join(str(label or "").split())
    if len(texto) <= max_len:
        return texto
    return texto[:max_len - 1].rstrip() + "…"


def portfolio_position_label(pos: dict) -> str:
    ticker = str(pos.get("ticker") or "").upper().strip()
    nome = str(pos.get("nome") or "").strip()
    classe = str(pos.get("classe") or "")

    if "tesouro" in classe.lower():
        return label_tesouro_codigo(ticker) or nome or ticker

    if is_rf_ou_tesouro(classe):
        if nome and nome.upper() != ticker:
            return nome
        if ticker and not ticker[:1].isalpha():
            return f"{classe} {ticker}".strip()

    return ticker or nome


# ── Tons dos KPIs ─────────────────────────────────────────────────────────────
# O tom é uma palavra; cada tela escolhe a cor (Streamlit: hex da paleta;
# web: variável CSS). A decisão "isto é bom, atenção ou ruim" fica aqui.

def tom_saldo(status: str) -> str:
    """Mesma regra da tela de Controle Financeiro: vermelho só em déficit de
    consumo; azul quando despesas + aportes passam da renda (alocação, não
    gasto); verde no restante."""
    if status == "deficit":
        return "negativo"
    if status == "aportes_excedem_sobra":
        return "info"
    return "positivo"


def tom_taxa(taxa: float, de_caixa_anterior: bool) -> str:
    if de_caixa_anterior:
        return "alerta"
    if taxa >= 30:
        return "positivo"
    if taxa >= 15:
        return "alerta"
    return "negativo"


def rotulo_taxa(taxa: float, de_caixa_anterior: bool) -> str:
    if de_caixa_anterior:
        return "déficit no mês · aporte veio de caixa anterior"
    return "atingida" if taxa >= 30 else "em acompanhamento"


def tom_rentabilidade(rentab: float) -> str:
    return "positivo" if rentab >= 0 else "negativo"


def rotulo_fonte(fonte: str) -> tuple[str, str]:
    """(rótulo, tom) da origem dos dados do painel."""
    if fonte == "real":
        return "Dados reais", "positivo"
    if fonte == "mock_fallback":
        return "Fallback demonstrativo", "negativo"
    return "Dados de demonstração", "alerta"


def leitura_do_mes(status: str) -> str:
    return _LEITURA_POR_STATUS.get(status, _LEITURA_PADRAO)
```

- [ ] **Step 4: Ligar a view ao módulo**

Em `views/dashboard_geral.py`:

1. Junto dos outros `from core...` (perto da linha 33), acrescentar:

```python
from core.dashboard_geral_calc import (
    MESES_PT as _MESES_PT,
)
from core.dashboard_geral_calc import (
    ROTULO_STATUS_CAIXA as _ROTULO_STATUS_CAIXA,
)
from core.dashboard_geral_calc import (
    is_exterior_position as _is_exterior_position,
)
from core.dashboard_geral_calc import (
    is_rf_ou_tesouro as _is_rf_ou_tesouro,
)
from core.dashboard_geral_calc import (
    label_tesouro_codigo as _label_tesouro_codigo,
)
from core.dashboard_geral_calc import (
    leitura_do_mes,
    maior_posicao,
    maiores_posicoes,
    mes_parcial_ate,
    rotulo_fonte,
    rotulo_taxa,
    top5_pct,
    tom_rentabilidade,
    tom_saldo,
    tom_taxa,
)
from core.dashboard_geral_calc import (
    n_efetivo as _n_efetivo,
)
from core.dashboard_geral_calc import (
    portfolio_position_label as _portfolio_position_label,
)
from core.dashboard_geral_calc import (
    rotulo_do_periodo as _rotulo_do_periodo,
)
from core.dashboard_geral_calc import (
    short_asset_label as _short_asset_label,
)
from core.dashboard_geral_calc import (
    split_br_ext as _split_br_ext,
)
```

(Se o `ruff`/isort do projeto preferir um bloco só, juntar; o que importa é o nome.)

2. **Apagar** as definições locais (agora importadas): `_ROTULO_STATUS_CAIXA` (dict + comentário, ~linhas 130–136), `_MESES_PT` (~linhas 153–157), `_is_exterior_position`, `_split_br_ext`, `_n_efetivo`, `_label_tesouro_codigo`, `_is_rf_ou_tesouro`, `_short_asset_label`, `_portfolio_position_label` (~linhas 695–760), `_rotulo_do_periodo` e `mes_parcial_ate` (~linhas 1887–1903).

3. Logo abaixo da paleta (`_COR_NEUTRO`), acrescentar o mapa tom → cor:

```python
#: Tom (core.dashboard_geral_calc) -> cor desta tela.
_COR_POR_TOM = {
    "positivo": _COR_FLUXO,
    "alerta": _COR_ALERTA,
    "negativo": _COR_NEGATIVO,
    "info": _COR_PATRIMONIO,
}
```

4. Trocar o corpo de `_cor_saldo_caixa` (mantendo a assinatura, porque testes a usam):

```python
def _cor_saldo_caixa(status: str) -> str:
    return _COR_POR_TOM[tom_saldo(status)]
```

5. Em `_render_kpi_grid`, trocar as contas inline:

```python
    taxa_cor = _COR_POR_TOM[tom_taxa(taxa, de_caixa_anterior)]
    taxa_status = rotulo_taxa(taxa, de_caixa_anterior)
    rentab_cor = _COR_POR_TOM[tom_rentabilidade(rentab)]
```

6. Em `render()`:
   - badge: `badge_label, _tom_fonte = rotulo_fonte(fonte)` e `badge_cor = _COR_POR_TOM[_tom_fonte]` (apaga o `if/else` de 3 ramos);
   - leitura: `leitura = leitura_do_mes(_ind_leitura["status"])` (apaga o dict de 3 chaves).

7. Em `_secao_raio_x_portfolio`, trocar `top1`/`top5` por:

```python
    top1 = maior_posicao(posicoes)
    top5 = top5_pct(posicoes)
```

8. Em `_fig_top_posicoes`, a primeira linha vira `top = maiores_posicoes(posicoes, 10)`.

- [ ] **Step 5: Rodar os testes novos e os antigos da view**

```powershell
py -3.12 -m pytest tests/test_dashboard_geral_calc.py tests/test_dashboard_geral_modernization.py tests/test_auditoria_pendencias_pequenas.py tests/test_controle_reserva_kpis_fatura.py tests/test_controle_indicadores.py tests/test_b3_score_sem_par.py -q
```

Expected: tudo PASS. Se algum teste antigo falhar por nome removido, o nome com `_` já está importado por alias; conferir o alias, não editar o teste.

- [ ] **Step 6: Lint e commit**

```powershell
py -3.12 -m ruff check core/dashboard_geral_calc.py views/dashboard_geral.py tests/test_dashboard_geral_calc.py
git add core/dashboard_geral_calc.py views/dashboard_geral.py tests/test_dashboard_geral_calc.py
git commit -m "Dashboard Geral: contas sobem para core/dashboard_geral_calc (sem Streamlit)" -m "Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

---

### Task 3: Montagem do JSON (`montar_dashboard`)

**Files:**
- Create: `api/dashboard_payload.py`
- Create: `tests/test_api_dashboard_payload.py`

**Interfaces:**
- Consumes: tudo de `core.dashboard_geral_calc` (Task 2); de `core`: `get_visao_geral`, `patrimonio_investido_confiavel` (`core.financeiro`); `get_carteira`, `get_cashflow_mensal`, `get_evolucao_patrimonial` (`core.investimentos`); `get_gastos_categoria_anual`, `get_historico_anual` (`core.controle`); `indicadores_caixa` (`core.controle_indicadores`); `visiveis_da_sessao` (`core.secoes_app`).
- Produces: `class DashboardIndisponivel(RuntimeError)` e `montar_dashboard(hoje: date | None = None, areas: frozenset[str] | None = None) -> dict` com o formato do "Contrato do JSON" acima. `areas=None` → todas as seções que `visiveis_da_sessao()` devolve.

- [ ] **Step 1: Escrever os testes que falham**

`tests/test_api_dashboard_payload.py`:

```python
import json
from datetime import date

import pytest

import api.dashboard_payload as dp
from core.controle_indicadores import indicadores_caixa
from core.financeiro import patrimonio_investido_confiavel

HOJE = date(2026, 12, 7)
AREAS = frozenset({"controle_financeiro", "investimentos"})

VISAO = {
    "mes_referencia": "Dez 2026",
    "data_source": "real",
    "patrimonio": {"total": 5000.0, "investido": 1000.0, "saldo_bancario": 4000.0,
                   "fora_do_total": ["Conta X (sem câmbio)"]},
    "fluxo_mes": {"receitas": 10000.0, "despesas": 6000.0},
    "portfolio": {"dividendos_mes": 12.5, "dividendos_ano": 300.0},
    "classes_ativo": [
        {"nome": "Ações", "valor": 600.0, "pct_carteira": 60.0, "cor": "#4C9BE8"},
        {"nome": "FIIs", "valor": 200.0, "pct_carteira": 20.0, "cor": "#E84C9B"},
        {"nome": "ETF Exterior", "valor": 200.0, "pct_carteira": 20.0, "cor": "#F5A623"},
    ],
}
CARTEIRA = {
    "total_mercado": 1000.0, "total_investido": 900.0, "rentabilidade_total_pct": 8.5,
    "num_ativos": 3, "cotacoes_disponiveis": 3,
    "posicoes": [
        {"ticker": "AAA3", "nome": "Empresa A", "classe": "Ações", "moeda": "BRL",
         "valor_mercado": 600.0, "pct_carteira": 60.0, "cor": "#4C9BE8"},
        {"ticker": "BBB11", "nome": "Fundo B", "classe": "FIIs", "moeda": "BRL",
         "valor_mercado": 200.0, "pct_carteira": 20.0, "cor": "#E84C9B"},
        {"ticker": "VOO", "nome": "ETF C", "classe": "ETF Exterior", "moeda": "USD", "pais": "US",
         "valor_mercado": 200.0, "pct_carteira": 20.0, "cor": "#F5A623"},
    ],
}
CASHFLOW = [
    {"label": f"{m:02d}", "ano": 2026, "mes": m, "receitas": 1000.0 * m,
     "despesas": 400.0 * m, "saldo": 600.0 * m, "investimentos": 100.0 * m}
    for m in range(6, 13)          # jun..dez = 7 meses; a tela mostra só os 6 últimos
]
CASHFLOW[-1].update(receitas=10000.0, despesas=6000.0, investimentos=1500.0)   # dezembro
HIST_ANUAL = {
    "anos": [2025, 2026],
    "por_ano": {
        2025: {"receitas": 90000.0, "despesas": 50000.0, "investimentos": 10000.0, "saldo": 40000.0},
        2026: {"receitas": 100000.0, "despesas": 60000.0, "investimentos": 12000.0, "saldo": 40000.0},
    },
}
EVOLUCAO = {"snapshots": [
    {"label": "Jan/26", "valor_mercado": 900.0, "valor_investido": 800.0},
    {"label": "Fev/26", "valor_mercado": 950.0, "valor_investido": 850.0},
]}
CATS = [{"nome": "Moradia", "gasto": 300.0}, {"nome": "Mercado", "gasto": 100.0}]


@pytest.fixture
def fontes(monkeypatch):
    monkeypatch.setattr(dp, "get_visao_geral", lambda: VISAO)
    monkeypatch.setattr(dp, "get_carteira", lambda: CARTEIRA)
    monkeypatch.setattr(dp, "get_cashflow_mensal", lambda: CASHFLOW)
    monkeypatch.setattr(dp, "get_historico_anual", lambda: HIST_ANUAL)
    monkeypatch.setattr(dp, "get_evolucao_patrimonial", lambda: EVOLUCAO)
    monkeypatch.setattr(dp, "get_gastos_categoria_anual", lambda ano: CATS)


def test_o_json_e_serializavel_e_tem_as_chaves_do_contrato(fontes):
    out = dp.montar_dashboard(HOJE, AREAS)
    json.dumps(out)
    assert set(out) == {"meta", "kpis", "leitura_mes", "historico_6m", "categorias_ano",
                        "ano_a_ano", "raio_x", "avisos"}


def test_meta_traz_periodo_fonte_e_parcial(fontes):
    meta = dp.montar_dashboard(HOJE, AREAS)["meta"]
    assert meta["periodo"] == "Dez 2026"
    assert meta["data_source"] == "real"
    assert (meta["fonte_rotulo"], meta["fonte_tom"]) == ("Dados reais", "positivo")
    assert meta["parcial_ate"] == "2026-12-07"
    assert meta["tem_caixa"] is True and meta["tem_carteira"] is True


def test_kpis_batem_com_as_funcoes_do_core(fontes):
    k = dp.montar_dashboard(HOJE, AREAS)["kpis"]
    ind = indicadores_caixa(10000.0, 6000.0, 1500.0)
    assert k["saldo_mes"]["valor"] == ind["saldo"] == 4000.0
    assert k["saldo_mes"]["status"] == ind["status"]
    assert k["taxa_poupanca"]["valor"] == (ind["poupanca_alocada_pct"] or 0.0)
    assert k["taxa_poupanca"]["aportes"] == 1500.0
    assert k["patrimonio_investido"]["valor"] == patrimonio_investido_confiavel(CARTEIRA, VISAO["patrimonio"])
    assert k["patrimonio_investido"]["num_ativos"] == 3
    assert k["rentabilidade"] == {"valor": 8.5, "tom": "positivo"}
    assert k["proventos"] == {"mes": 12.5, "ano": 300.0}


def test_proventos_indisponiveis_viram_null_nao_zero(fontes, monkeypatch):
    visao = {**VISAO, "portfolio": {"dividendos_mes": None, "dividendos_ano": None}}
    monkeypatch.setattr(dp, "get_visao_geral", lambda: visao)
    assert dp.montar_dashboard(HOJE, AREAS)["kpis"]["proventos"] == {"mes": None, "ano": None}


def test_historico_pega_os_6_ultimos_meses_em_ordem(fontes):
    h = dp.montar_dashboard(HOJE, AREAS)["historico_6m"]
    assert [x["mes"] for x in h] == [7, 8, 9, 10, 11, 12]
    assert h[0]["rotulo"] == "Jul/26"
    assert h[-1] == {"rotulo": "Dez/26", "ano": 2026, "mes": 12,
                     "receitas": 10000.0, "despesas": 6000.0, "investimentos": 1500.0}


def test_categorias_trazem_percentual_do_total(fontes):
    c = dp.montar_dashboard(HOJE, AREAS)["categorias_ano"]
    assert c["ano"] == 2026
    assert c["itens"][0] == {"nome": "Moradia", "gasto": 300.0, "pct": 75.0}


def test_ano_a_ano_segue_a_ordem_dos_anos(fontes):
    a = dp.montar_dashboard(HOJE, AREAS)["ano_a_ano"]
    assert [x["ano"] for x in a] == [2025, 2026]
    assert a[1]["investimentos"] == 12000.0


def test_raio_x_usa_as_contas_compartilhadas(fontes):
    r = dp.montar_dashboard(HOJE, AREAS)["raio_x"]
    assert r["br_ext"] == {"brasil": 800.0, "exterior": 200.0}
    m = r["metricas"]
    assert (m["pct_exterior"], m["valor_exterior"], m["n_efetivo"], m["top5_pct"]) == (20.0, 200.0, 2.3, 100.0)
    assert m["maior_posicao"] == {"rotulo": "AAA3", "pct": 60.0}
    assert [p["rotulo"] for p in r["top_posicoes"]] == ["AAA3", "BBB11", "VOO"]
    assert r["classes"][0] == {"nome": "Ações", "valor": 600.0, "pct": 60.0, "cor": "#4C9BE8"}
    assert r["evolucao"][0] == {"rotulo": "Jan/26", "mercado": 900.0, "investido": 800.0}


def test_fora_do_total_vira_aviso(fontes):
    avisos = dp.montar_dashboard(HOJE, AREAS)["avisos"]
    assert any("Conta X (sem câmbio)" in a and "falta de câmbio" in a for a in avisos)


def test_fonte_que_falha_e_nomeada_em_avisos_e_a_tela_segue(fontes, monkeypatch):
    def quebra(_ano):
        raise RuntimeError("banco fora")
    monkeypatch.setattr(dp, "get_gastos_categoria_anual", quebra)
    out = dp.montar_dashboard(HOJE, AREAS)
    assert out["categorias_ano"]["itens"] == []
    assert any("categorias de despesa" in a for a in out["avisos"])
    assert out["kpis"]["saldo_mes"]["valor"] == 4000.0


def test_evolucao_sem_snapshots_gera_aviso(fontes, monkeypatch):
    monkeypatch.setattr(dp, "get_evolucao_patrimonial", lambda: {"snapshots": []})
    out = dp.montar_dashboard(HOJE, AREAS)
    assert out["raio_x"]["evolucao"] == []
    assert any("Evolução patrimonial" in a for a in out["avisos"])


def test_sem_lancamento_no_mes_corrente_usa_o_ultimo_mes_fechado(fontes, monkeypatch):
    monkeypatch.setattr(dp, "get_cashflow_mensal", lambda: [c for c in CASHFLOW if c["mes"] != 12])
    out = dp.montar_dashboard(HOJE, AREAS)
    assert out["meta"]["parcial_ate"] is None
    assert out["meta"]["periodo"] == "Dez 2026"          # vem de VISAO["mes_referencia"]
    assert out["kpis"]["saldo_mes"]["valor"] == 4000.0    # vem de fluxo_mes


def test_sem_carteira_no_menu_nao_le_nem_mostra_a_carteira(fontes, monkeypatch):
    def nao_deveria(*a, **k):
        raise AssertionError("carteira lida sem estar no menu")
    monkeypatch.setattr(dp, "get_carteira", nao_deveria)
    out = dp.montar_dashboard(HOJE, frozenset({"controle_financeiro"}))
    assert out["meta"]["tem_carteira"] is False
    assert out["raio_x"]["top_posicoes"] == []
    assert out["kpis"]["patrimonio_investido"]["valor"] is None


def test_visao_geral_fora_do_ar_levanta_dashboard_indisponivel(monkeypatch):
    def quebra():
        raise NotImplementedError("sem banco")
    monkeypatch.setattr(dp, "get_visao_geral", quebra)
    with pytest.raises(dp.DashboardIndisponivel):
        dp.montar_dashboard(HOJE, AREAS)


def test_mock_mode_monta_sem_erro(monkeypatch):
    """Com MOCK_MODE as funções reais do core devolvem dado sintético."""
    from core.config import settings
    monkeypatch.setattr(settings, "MOCK_MODE", True, raising=False)
    out = dp.montar_dashboard(HOJE, AREAS)
    json.dumps(out)
    assert out["meta"]["data_source"] in {"mock", "mock_fallback", "real"}
```

- [ ] **Step 2: Rodar e ver falhar**

```powershell
py -3.12 -m pytest tests/test_api_dashboard_payload.py -q
```

Expected: FAIL (`ModuleNotFoundError: No module named 'api.dashboard_payload'`).

- [ ] **Step 3: Implementar**

`api/dashboard_payload.py`:

```python
"""Monta o JSON do Dashboard Geral para o piloto web.

Chama as mesmas funções de ``core/`` que ``views/dashboard_geral.py::render``
chama, e as mesmas contas de ``core.dashboard_geral_calc``. Nada aqui lê ou
escreve em banco por conta própria. Números vão crus; o formato é do front.
"""
from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime
from typing import Any
from zoneinfo import ZoneInfo

from core.controle import get_gastos_categoria_anual, get_historico_anual
from core.controle_indicadores import indicadores_caixa
from core.dashboard_geral_calc import (
    MESES_PT,
    ROTULO_STATUS_CAIXA,
    leitura_do_mes,
    maior_posicao,
    maiores_posicoes,
    mes_parcial_ate,
    n_efetivo,
    portfolio_position_label,
    rotulo_do_periodo,
    rotulo_fonte,
    rotulo_taxa,
    short_asset_label,
    split_br_ext,
    tom_rentabilidade,
    tom_saldo,
    tom_taxa,
    top5_pct,
)
from core.financeiro import get_visao_geral, patrimonio_investido_confiavel
from core.investimentos import (
    get_carteira,
    get_cashflow_mensal,
    get_evolucao_patrimonial,
)
from core.secoes_app import visiveis_da_sessao

_CAIXA = "controle_financeiro"
_CARTEIRA = "investimentos"
_META_POUPANCA = 30.0
# Mesmo fuso da tela do Streamlit (views/dashboard_geral.py::render).
_FUSO = "America/Cayenne"


class DashboardIndisponivel(RuntimeError):
    """A fonte base (visão geral) não respondeu: sem ela não há painel."""


def _ler(nome: str, leitor: Callable[[], Any], padrao: Any, avisos: list[str]) -> Any:
    """Lê uma fonte. Se falhar, devolve o padrão e NOMEIA a falha em `avisos`."""
    try:
        return leitor()
    except Exception as exc:  # noqa: BLE001 - fonte nomeada, nunca some
        avisos.append(f"Fonte indisponível: {nome} ({type(exc).__name__}).")
        return padrao


def _f(valor: Any) -> float:
    return float(valor or 0.0)


def _rotulo_mes(h: dict) -> str:
    return f"{MESES_PT[h['mes']]}/{str(h['ano'])[2:]}"


def montar_dashboard(hoje: date | None = None, areas: frozenset[str] | None = None) -> dict:
    hoje = hoje or datetime.now(ZoneInfo(_FUSO)).date()
    areas = visiveis_da_sessao() if areas is None else areas
    tem_caixa = _CAIXA in areas
    tem_carteira = _CARTEIRA in areas
    avisos: list[str] = []

    try:
        d = get_visao_geral()
    except Exception as exc:  # noqa: BLE001
        raise DashboardIndisponivel(f"Visão geral indisponível ({type(exc).__name__}).") from exc

    hist_cashflow = _ler("fluxo de caixa mensal", get_cashflow_mensal, [], avisos) if tem_caixa else []
    hist_anual = (
        _ler("histórico anual", get_historico_anual, {}, avisos) if tem_caixa or tem_carteira else {}
    )
    carteira = _ler("carteira", get_carteira, {}, avisos) if tem_carteira else {}
    evolucao = _ler("evolução patrimonial", get_evolucao_patrimonial, {}, avisos) if tem_carteira else {}
    cats = (
        _ler("categorias de despesa", lambda: get_gastos_categoria_anual(hoje.year), [], avisos)
        if tem_caixa else []
    )

    cur = next((h for h in hist_cashflow if h["ano"] == hoje.year and h["mes"] == hoje.month), None)
    receitas = cur["receitas"] if cur else d["fluxo_mes"]["receitas"]
    despesas = cur["despesas"] if cur else d["fluxo_mes"]["despesas"]
    aportes = cur.get("investimentos", 0.0) if cur else 0.0
    mes_corrente = cur is not None or not tem_caixa

    pat = d["patrimonio"]
    ind = indicadores_caixa(receitas, despesas, aportes)
    taxa = ind["poupanca_alocada_pct"] or 0.0
    de_caixa_anterior = bool(ind["poupanca_de_caixa_anterior"])
    rentab = _f(carteira.get("rentabilidade_total_pct"))
    portfolio = d.get("portfolio") or {}
    prov_mes, prov_ano = portfolio.get("dividendos_mes"), portfolio.get("dividendos_ano")
    indisponivel = prov_mes is None or prov_ano is None
    fonte_rotulo, fonte_tom = rotulo_fonte(d.get("data_source", "mock"))

    patrimonio_investido = patrimonio_investido_confiavel(carteira, pat) if tem_carteira else None
    parcial = mes_parcial_ate(mes_corrente, hoje)

    fora_do_total = (pat.get("fora_do_total") or []) if tem_carteira else []
    if fora_do_total:
        avisos.append("Fora do patrimônio por falta de câmbio válido: " + ", ".join(fora_do_total) + ".")

    hist6 = sorted(hist_cashflow, key=lambda h: (h["ano"], h["mes"]))[-6:]
    total_cats = sum(_f(c["gasto"]) for c in cats)
    anos = hist_anual.get("anos", []) if hist_anual else []
    por_ano = hist_anual.get("por_ano", {}) if hist_anual else {}

    posicoes = carteira.get("posicoes", []) if carteira else []
    total_mercado = _f(carteira.get("total_mercado")) if carteira else 0.0
    br, ext = split_br_ext(posicoes)
    maior = maior_posicao(posicoes)
    snapshots = evolucao.get("snapshots", []) if isinstance(evolucao, dict) else []
    if tem_carteira and posicoes and not snapshots:
        avisos.append("Evolução patrimonial sem snapshots suficientes.")

    return {
        "meta": {
            "periodo": rotulo_do_periodo(mes_corrente, d, hoje),
            "data_source": d.get("data_source", "mock"),
            "fonte_rotulo": fonte_rotulo,
            "fonte_tom": fonte_tom,
            "parcial_ate": parcial.isoformat() if parcial else None,
            "tem_caixa": tem_caixa,
            "tem_carteira": tem_carteira,
        },
        "kpis": {
            "patrimonio_investido": {
                "valor": patrimonio_investido,
                "num_ativos": int(carteira.get("num_ativos") or 0) if carteira else 0,
            },
            "saldo_mes": {
                "valor": ind["saldo"],
                "status": ind["status"],
                "rotulo_status": ROTULO_STATUS_CAIXA[ind["status"]],
                "tom": tom_saldo(ind["status"]),
            },
            "taxa_poupanca": {
                "valor": taxa,
                "meta": _META_POUPANCA,
                "sobra": ind["saldo"],
                "aportes": aportes,
                "no_teto": bool(ind["poupanca_no_teto"]),
                "rotulo_status": rotulo_taxa(taxa, de_caixa_anterior),
                "tom": tom_taxa(taxa, de_caixa_anterior),
            },
            "rentabilidade": {"valor": rentab, "tom": tom_rentabilidade(rentab)},
            "proventos": {
                "mes": None if indisponivel else float(prov_mes),
                "ano": None if indisponivel else float(prov_ano),
            },
        },
        "leitura_mes": leitura_do_mes(ind["status"]) if tem_caixa else None,
        "historico_6m": [
            {
                "rotulo": _rotulo_mes(h), "ano": h["ano"], "mes": h["mes"],
                "receitas": _f(h["receitas"]), "despesas": _f(h["despesas"]),
                "investimentos": _f(h.get("investimentos")),
            }
            for h in hist6
        ],
        "categorias_ano": {
            "ano": hoje.year,
            "itens": [
                {
                    "nome": str(c["nome"]), "gasto": _f(c["gasto"]),
                    "pct": _f(c["gasto"]) / total_cats * 100 if total_cats else 0.0,
                }
                for c in cats
            ],
        },
        "ano_a_ano": [
            {
                "ano": a, "receitas": _f(por_ano[a]["receitas"]),
                "despesas": _f(por_ano[a]["despesas"]),
                "investimentos": _f(por_ano[a].get("investimentos")),
            }
            for a in anos
        ],
        "raio_x": {
            "metricas": {
                "rentabilidade": rentab,
                "pct_exterior": (ext / total_mercado * 100) if total_mercado else 0.0,
                "valor_exterior": ext,
                "n_efetivo": n_efetivo(posicoes),
                "top5_pct": top5_pct(posicoes),
                "maior_posicao": (
                    {
                        "rotulo": short_asset_label(portfolio_position_label(maior), 24),
                        "pct": _f(maior.get("pct_carteira")),
                    }
                    if maior else None
                ),
            },
            "classes": [
                {
                    "nome": c["nome"], "valor": _f(c["valor"]),
                    "pct": _f(c.get("pct_carteira")), "cor": c.get("cor"),
                }
                for c in (d.get("classes_ativo") or [])
            ] if tem_carteira else [],
            "br_ext": {"brasil": br, "exterior": ext},
            "top_posicoes": [
                {
                    "rotulo": short_asset_label(portfolio_position_label(p)),
                    "ticker": str(p.get("ticker") or ""),
                    "classe": str(p.get("classe") or ""),
                    "valor": _f(p.get("valor_mercado")),
                    "pct": _f(p.get("pct_carteira")),
                    "cor": p.get("cor"),
                }
                for p in maiores_posicoes(posicoes, 10)
            ],
            "evolucao": [
                {
                    "rotulo": s.get("label"),
                    "mercado": _f(s.get("valor_mercado")),
                    "investido": s.get("valor_investido"),
                }
                for s in snapshots
            ],
        },
        "avisos": avisos,
    }
```

Nota de fidelidade: `investido` da evolução fica `null` quando a fonte não traz (a tela do Streamlit só desenha a linha "Custo histórico" se algum valor for > 0; o front repete essa checagem sobre os dados recebidos, sem regra nova).

- [ ] **Step 4: Rodar e ver passar**

```powershell
py -3.12 -m pytest tests/test_api_dashboard_payload.py -q
```

Expected: tudo PASS. Se `test_mock_mode_monta_sem_erro` falhar porque `settings.MOCK_MODE` não aceita `setattr`, trocar por `monkeypatch.setenv("MOCK_MODE", "true")` antes do import, como já fazem os testes de `tests/test_dashboard_geral_modernization.py::test_mock_mode_does_not_load_persisted_decision_models` (copiar o padrão de lá).

- [ ] **Step 5: Lint e commit**

```powershell
py -3.12 -m ruff check api tests/test_api_dashboard_payload.py
git add api/dashboard_payload.py tests/test_api_dashboard_payload.py
git commit -m "Piloto web: montar_dashboard() monta o JSON a partir do core" -m "Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

---

### Task 4: API FastAPI local

**Files:**
- Create: `api/main.py`
- Create: `tests/test_api_dashboard_http.py`

**Interfaces:**
- Consumes: `api.dashboard_payload.montar_dashboard`, `DashboardIndisponivel` (Task 3).
- Produces: `api.main.app` (FastAPI). `GET /api/dashboard` → 200 com o JSON; 503 com `{"detail": "..."}` se `DashboardIndisponivel`. `GET /api/saude` → `{"ok": true}`. Constantes `HOST = "127.0.0.1"`, `PORT = 8000`, `ORIGENS_LOCAIS = ["http://127.0.0.1:5173", "http://localhost:5173"]`. Comando de execução: `py -3.12 -m api.main`.

- [ ] **Step 1: Escrever os testes que falham**

`tests/test_api_dashboard_http.py`:

```python
import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

import api.main as main  # noqa: E402
from api.dashboard_payload import DashboardIndisponivel  # noqa: E402

cliente = TestClient(main.app)


def test_rota_devolve_o_que_montar_dashboard_monta(monkeypatch):
    monkeypatch.setattr(main, "montar_dashboard", lambda: {"meta": {"periodo": "Dez 2026"}, "avisos": []})
    r = cliente.get("/api/dashboard")
    assert r.status_code == 200
    assert r.json()["meta"]["periodo"] == "Dez 2026"


def test_fonte_base_fora_do_ar_vira_503_com_mensagem(monkeypatch):
    def quebra():
        raise DashboardIndisponivel("Visão geral indisponível (X).")
    monkeypatch.setattr(main, "montar_dashboard", quebra)
    r = cliente.get("/api/dashboard")
    assert r.status_code == 503
    assert "Visão geral indisponível" in r.json()["detail"]


def test_saude():
    assert cliente.get("/api/saude").json() == {"ok": True}


def test_cors_libera_so_a_origem_local_do_vite(monkeypatch):
    monkeypatch.setattr(main, "montar_dashboard", lambda: {})
    ok = cliente.get("/api/dashboard", headers={"Origin": "http://127.0.0.1:5173"})
    assert ok.headers.get("access-control-allow-origin") == "http://127.0.0.1:5173"
    fora = cliente.get("/api/dashboard", headers={"Origin": "https://site-qualquer.example"})
    assert "access-control-allow-origin" not in fora.headers


def test_so_escuta_em_localhost():
    assert main.HOST == "127.0.0.1"


def test_a_api_nao_expoe_metodos_de_escrita():
    r = cliente.post("/api/dashboard", json={})
    assert r.status_code == 405
```

- [ ] **Step 2: Rodar e ver falhar**

```powershell
py -3.12 -m pytest tests/test_api_dashboard_http.py -q
```

Expected: FAIL (`No module named 'api.main'`).

- [ ] **Step 3: Implementar**

`api/main.py`:

```python
"""API local do piloto web. Só leitura, só `127.0.0.1`.

Rodar:  py -3.12 -m api.main
"""
from __future__ import annotations

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from api.dashboard_payload import DashboardIndisponivel, montar_dashboard

HOST = "127.0.0.1"
PORT = 8000
ORIGENS_LOCAIS = ["http://127.0.0.1:5173", "http://localhost:5173"]

app = FastAPI(title="Piloto web — Dashboard Geral", docs_url=None, redoc_url=None)
app.add_middleware(
    CORSMiddleware,
    allow_origins=ORIGENS_LOCAIS,
    allow_methods=["GET"],
    allow_headers=[],
)


@app.get("/api/saude")
def saude() -> dict:
    return {"ok": True}


@app.get("/api/dashboard")
def dashboard() -> dict:
    try:
        return montar_dashboard()
    except DashboardIndisponivel as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host=HOST, port=PORT)
```

- [ ] **Step 4: Rodar e ver passar**

```powershell
py -3.12 -m pytest tests/test_api_dashboard_http.py tests/test_api_dashboard_payload.py -q
```

Expected: PASS.

- [ ] **Step 5: Subir de verdade em MOCK_MODE e olhar a resposta**

```powershell
$env:MOCK_MODE = "true"
Start-Process -NoNewWindow py -ArgumentList "-3.12","-m","api.main"
Start-Sleep 6
Invoke-RestMethod http://127.0.0.1:8000/api/saude
(Invoke-RestMethod http://127.0.0.1:8000/api/dashboard).meta
```

Expected: `ok: True` e o `meta` com `periodo`, `data_source`, `fonte_rotulo`. Depois encerrar o processo (`Get-Process python | Where-Object { $_.CommandLine -like "*api.main*" } | Stop-Process`; se não achar pelo CommandLine, fechar a janela/terminal que o iniciou).

- [ ] **Step 6: Commit**

```powershell
git add api/main.py tests/test_api_dashboard_http.py
git commit -m "Piloto web: API FastAPI local (GET /api/dashboard)" -m "Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

---

### Task 5: Teste de equivalência API × tela

**Files:**
- Create: `tests/test_api_equivalencia_streamlit.py`

**Interfaces:**
- Consumes: `api.dashboard_payload.montar_dashboard`; `views.dashboard_geral` (`_render_kpi_grid`, `_cor_saldo_caixa`, `_COR_POR_TOM`), `core.dashboard_geral_calc`.

O objetivo é provar que a API e a tela do Streamlit chegam aos mesmos números **com a mesma entrada**. A tela escreve HTML; o teste captura o HTML dos KPIs com um `st.markdown` falso (padrão já usado em `tests/test_dashboard_geral_modernization.py::test_kpi_grid_uses_deterministic_financial_inputs`; abrir esse teste e copiar o jeito de interceptar `st.markdown`).

- [ ] **Step 1: Escrever o teste**

```python
"""Equivalência: para a mesma entrada, o JSON da API e a tela mostram os mesmos números."""
from datetime import date

import api.dashboard_payload as dp
import views.dashboard_geral as view
from core.utils import fmt_moeda, fmt_percentual
from tests.test_api_dashboard_payload import (  # dados sintéticos compartilhados
    AREAS, CARTEIRA, HOJE, VISAO, fontes,  # noqa: F401  (fixture)
)


class _Capturador:
    def __init__(self):
        self.html: list[str] = []

    def markdown(self, corpo, *a, **k):
        self.html.append(str(corpo))


def _html_dos_kpis(monkeypatch) -> str:
    cap = _Capturador()
    monkeypatch.setattr(view.st, "markdown", cap.markdown)
    view._render_kpi_grid(
        VISAO["patrimonio"], 10000.0, 6000.0, 1500.0, CARTEIRA, VISAO["portfolio"],
        HOJE, areas=AREAS,
    )
    return "".join(cap.html)


def test_kpis_da_api_aparecem_formatados_no_html_da_tela(fontes, monkeypatch):
    k = dp.montar_dashboard(HOJE, AREAS)["kpis"]
    html = _html_dos_kpis(monkeypatch)
    assert fmt_moeda(k["patrimonio_investido"]["valor"]) in html
    assert fmt_moeda(k["saldo_mes"]["valor"]) in html
    assert fmt_percentual(k["taxa_poupanca"]["valor"], sinal=False) in html
    assert f'{k["rentabilidade"]["valor"]:+.2f}%' in html
    assert fmt_moeda(k["proventos"]["mes"]) in html
    assert fmt_moeda(k["proventos"]["ano"]) in html
    assert k["saldo_mes"]["rotulo_status"] in html
    assert k["taxa_poupanca"]["rotulo_status"] in html


def test_a_cor_de_cada_kpi_vem_do_mesmo_tom(fontes, monkeypatch):
    k = dp.montar_dashboard(HOJE, AREAS)["kpis"]
    assert view._cor_saldo_caixa(k["saldo_mes"]["status"]) == view._COR_POR_TOM[k["saldo_mes"]["tom"]]


def test_raio_x_da_api_e_o_da_tela():
    from core import dashboard_geral_calc as calc
    r = dp.montar_dashboard.__globals__  # noqa: F841 — só para deixar claro que usa o mesmo módulo
    assert dp.split_br_ext is calc.split_br_ext
    assert dp.n_efetivo is calc.n_efetivo
    assert dp.rotulo_do_periodo is calc.rotulo_do_periodo
    assert view._split_br_ext is dp.split_br_ext


def test_o_tom_de_cada_kpi_na_api_e_o_que_a_tela_pinta(fontes):
    k = dp.montar_dashboard(HOJE, AREAS)["kpis"]
    assert k["rentabilidade"]["tom"] == "positivo"
    assert view._COR_POR_TOM[k["rentabilidade"]["tom"]] == view._COR_FLUXO
```

Se `from tests.test_api_dashboard_payload import ...` não resolver (pytest sem `tests/__init__.py`), mover os dados sintéticos para `tests/_dados_dashboard_sinteticos.py` e importar de lá nos dois arquivos (`fontes` vira fixture em `tests/conftest.py` ou é redefinida).

- [ ] **Step 2: Rodar**

```powershell
py -3.12 -m pytest tests/test_api_equivalencia_streamlit.py -v
```

Expected: PASS. Falha em `fmt_moeda(...) in html` indica número diferente entre API e tela: investigar a conta, não afrouxar o teste.

- [ ] **Step 3: Rodar a suíte inteira dos testes tocados e o teste de Configurações**

```powershell
py -3.12 -m pytest tests/test_configuracoes_sincronizadas.py tests/test_dashboard_geral_calc.py tests/test_dashboard_geral_modernization.py tests/test_api_dashboard_payload.py tests/test_api_dashboard_http.py tests/test_api_equivalencia_streamlit.py -q
```

Expected: PASS. `test_configuracoes_sincronizadas.py` confirma que as três abas de Configurações seguem coerentes (o piloto não mexe no menu).

- [ ] **Step 4: Commit**

```powershell
git add tests/
git commit -m "Piloto web: teste de equivalencia API x tela do Streamlit" -m "Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

---

### Task 6: Esqueleto do front (Vite + React + Tailwind + shadcn + Recharts) e cliente da API

**Files:**
- Create: `web/` (via Vite), `web/src/types.ts`, `web/src/lib/api.ts`, `web/src/lib/format.ts`, `web/src/lib/format.test.ts`, `web/README.md`
- Modify: `web/vite.config.ts`, `web/tsconfig.json`, `web/tsconfig.app.json`, `web/src/index.css`, `web/package.json` (script `test`)

**Interfaces:**
- Produces:
  - `web/src/types.ts`: tipos `Dashboard`, `Kpis`, `Tom` (`"positivo" | "alerta" | "negativo" | "info"`) espelhando o "Contrato do JSON".
  - `web/src/lib/api.ts`: `buscarDashboard(): Promise<Dashboard>` (lança `Error` com a mensagem do `detail` em 503).
  - `web/src/lib/format.ts`: `moeda(v: number | null): string`, `moedaCompacta(v: number): string`, `percentual(v: number, sinal?: boolean): string`, `dataCurta(iso: string): string`.

- [ ] **Step 1: Criar o projeto Vite (não interativo) e instalar**

Dentro de `C:\dev\dfu-piloto-web`:

```powershell
npm create vite@latest web -- --template react-ts
cd web
npm install
npm install tailwindcss @tailwindcss/vite recharts
npm install -D @types/node vitest jsdom @testing-library/react @testing-library/jest-dom
```

Expected: `web/package.json` com `react`, `vite`, `recharts`, `tailwindcss`.

- [ ] **Step 2: Configurar Vite, alias `@` e Vitest**

`web/vite.config.ts`:

```ts
import path from "path"
import tailwindcss from "@tailwindcss/vite"
import react from "@vitejs/plugin-react"
import { defineConfig } from "vitest/config"

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: { alias: { "@": path.resolve(__dirname, "./src") } },
  server: { host: "127.0.0.1", port: 5173, strictPort: true },
  test: { environment: "jsdom", globals: true, setupFiles: ["./src/test/setup.ts"] },
})
```

`web/src/test/setup.ts`:

```ts
import "@testing-library/jest-dom/vitest"
```

Em `web/tsconfig.json` acrescentar em `compilerOptions`: `"baseUrl": "."` e `"paths": { "@/*": ["./src/*"] }`; repetir as duas chaves em `web/tsconfig.app.json`. Em `web/package.json`, em `scripts`, acrescentar `"test": "vitest run"`.

`web/src/index.css` (substituir o conteúdo): `@import "tailwindcss";`

- [ ] **Step 3: Inicializar o shadcn e adicionar `card` e `badge`**

```powershell
npx shadcn@latest init -d
npx shadcn@latest add card badge
```

Expected: `components.json`, `src/lib/utils.ts`, `src/components/ui/card.tsx`, `badge.tsx`. Se o CLI perguntar algo, escolher o estilo padrão e a cor base "Neutral".

- [ ] **Step 4: Escrever o teste de formatação que falha**

`web/src/lib/format.test.ts`:

```ts
import { describe, expect, it } from "vitest"
import { dataCurta, moeda, moedaCompacta, percentual } from "./format"

const n = (s: string) => s.replace(/\u00a0/g, " ")

describe("format pt-BR", () => {
  it("moeda", () => {
    expect(n(moeda(1234.5))).toBe("R$ 1.234,50")
    expect(moeda(null)).toBe("N/D")
  })
  it("moedaCompacta", () => {
    expect(n(moedaCompacta(1_500_000))).toMatch(/R\$ 1,5\s?mi/i)
    expect(n(moedaCompacta(950))).toBe("R$ 950")
  })
  it("percentual", () => {
    expect(percentual(8.5)).toBe("8,5%")
    expect(percentual(8.5, true)).toBe("+8,5%")
    expect(percentual(-2.25, true)).toBe("-2,3%")
  })
  it("dataCurta", () => {
    expect(dataCurta("2026-12-07")).toBe("07/12")
  })
})
```

- [ ] **Step 5: Rodar e ver falhar**

```powershell
npm test
```

Expected: FAIL (`Cannot find module './format'`).

- [ ] **Step 6: Implementar `format.ts`, `types.ts`, `api.ts`**

`web/src/lib/format.ts`:

```ts
const BRL = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" })
const BRL_INT = new Intl.NumberFormat("pt-BR", {
  style: "currency", currency: "BRL", maximumFractionDigits: 0,
})
const BRL_COMPACTO = new Intl.NumberFormat("pt-BR", {
  style: "currency", currency: "BRL", notation: "compact", maximumFractionDigits: 1,
})
const PCT = new Intl.NumberFormat("pt-BR", { minimumFractionDigits: 1, maximumFractionDigits: 1 })

export function moeda(v: number | null | undefined): string {
  return v === null || v === undefined ? "N/D" : BRL.format(v)
}

export function moedaCompacta(v: number): string {
  return Math.abs(v) >= 1000 ? BRL_COMPACTO.format(v) : BRL_INT.format(v)
}

export function percentual(v: number, sinal = false): string {
  const texto = `${PCT.format(v)}%`
  return sinal && v > 0 ? `+${texto}` : texto
}

export function dataCurta(iso: string): string {
  const [, mes, dia] = iso.split("-")
  return `${dia}/${mes}`
}
```

`web/src/types.ts`:

```ts
export type Tom = "positivo" | "alerta" | "negativo" | "info"

export interface Kpis {
  patrimonio_investido: { valor: number | null; num_ativos: number }
  saldo_mes: { valor: number; status: string; rotulo_status: string; tom: Tom }
  taxa_poupanca: {
    valor: number; meta: number; sobra: number; aportes: number
    no_teto: boolean; rotulo_status: string; tom: Tom
  }
  rentabilidade: { valor: number; tom: Tom }
  proventos: { mes: number | null; ano: number | null }
}

export interface PontoHistorico {
  rotulo: string; ano: number; mes: number
  receitas: number; despesas: number; investimentos: number
}
export interface Categoria { nome: string; gasto: number; pct: number }
export interface AnoAno { ano: number; receitas: number; despesas: number; investimentos: number }
export interface Classe { nome: string; valor: number; pct: number; cor: string | null }
export interface Posicao {
  rotulo: string; ticker: string; classe: string; valor: number; pct: number; cor: string | null
}
export interface PontoEvolucao { rotulo: string | null; mercado: number; investido: number | null }

export interface RaioX {
  metricas: {
    rentabilidade: number; pct_exterior: number; valor_exterior: number
    n_efetivo: number; top5_pct: number
    maior_posicao: { rotulo: string; pct: number } | null
  }
  classes: Classe[]
  br_ext: { brasil: number; exterior: number }
  top_posicoes: Posicao[]
  evolucao: PontoEvolucao[]
}

export interface Dashboard {
  meta: {
    periodo: string; data_source: string; fonte_rotulo: string; fonte_tom: Tom
    parcial_ate: string | null; tem_caixa: boolean; tem_carteira: boolean
  }
  kpis: Kpis
  leitura_mes: string | null
  historico_6m: PontoHistorico[]
  categorias_ano: { ano: number; itens: Categoria[] }
  ano_a_ano: AnoAno[]
  raio_x: RaioX
  avisos: string[]
}
```

`web/src/lib/api.ts`:

```ts
import type { Dashboard } from "@/types"

const BASE = import.meta.env.VITE_API_URL ?? "http://127.0.0.1:8000"

export async function buscarDashboard(): Promise<Dashboard> {
  const resposta = await fetch(`${BASE}/api/dashboard`)
  if (!resposta.ok) {
    let detalhe = `A API respondeu ${resposta.status}.`
    try {
      detalhe = (await resposta.json()).detail ?? detalhe
    } catch { /* corpo sem JSON: fica a mensagem padrão */ }
    throw new Error(detalhe)
  }
  return (await resposta.json()) as Dashboard
}
```

- [ ] **Step 7: Rodar e ver passar; conferir build**

```powershell
npm test
npx tsc -b
```

Expected: 4 testes PASS; `tsc` sem erro. Se o teste `moedaCompacta` falhar só pelo texto exato do Intl no Node instalado (ex.: "R$ 1,5 mi" vs "R$ 1,5 Mi"), ajustar a expressão regular do teste, não a função.

- [ ] **Step 8: README do `web/` e `.gitignore`**

`web/README.md`:

```markdown
# Piloto web — Dashboard Geral

Só roda na sua máquina (`127.0.0.1`). O Streamlit continua sendo a referência.

## Rodar

1. API (na raiz do repositório):
   `py -3.12 -m api.main`
   Para dados de demonstração: `$env:MOCK_MODE = "true"` antes.
2. Front (em `web/`):
   `npm install` (primeira vez) e `npm run dev`
3. Abrir http://127.0.0.1:5173

## Testes

`npm test` (front) e `py -3.12 -m pytest tests/test_api_*.py` (API).
```

Conferir que `web/.gitignore` (criado pelo Vite) ignora `node_modules` e `dist`. Se não, acrescentar.

- [ ] **Step 9: Commit**

```powershell
cd ..
git add web
git commit -m "Piloto web: esqueleto React (Vite, Tailwind, shadcn, Recharts) e formatacao pt-BR" -m "Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

---

### Task 7: Tema, cabeçalho, KPIs e avisos

**Files:**
- Create: `web/src/test/fixture.ts`, `web/src/lib/tons.ts`, `web/src/hooks/useTema.ts`, `web/src/components/Cabecalho.tsx`, `web/src/components/KpiGrid.tsx`, `web/src/components/KpiGrid.test.tsx`, `web/src/components/Avisos.tsx`, `web/src/components/Secao.tsx`
- Modify: `web/src/index.css`, `web/src/App.tsx`, `web/src/main.tsx` (conferir que usa `App`)

**Interfaces:**
- Consumes: `Dashboard`, `Tom`, `Kpis` de `@/types`; `moeda`, `percentual`, `dataCurta` de `@/lib/format`; `buscarDashboard`.
- Produces:
  - `web/src/lib/tons.ts`: `corDoTom(t: Tom): string` (devolve `var(--cor-<tom>)`), `PALETA_CATEGORIAS: string[]` (as 10 cores de `_CORES_CAT` da tela).
  - `useTema(): { tema: "claro" | "escuro"; alternar: () => void }`.
  - `<Cabecalho meta={Dashboard["meta"]} tema alternar />`, `<KpiGrid kpis={Kpis} meta={...} />`, `<Avisos avisos={string[]} />`, `<Secao titulo subtitulo>{children}</Secao>`.
  - `web/src/test/fixture.ts`: `dashboardFixture: Dashboard` com os mesmos números sintéticos da Task 3.

- [ ] **Step 1: Fixture sintética (sem dado real)**

`web/src/test/fixture.ts`:

```ts
import type { Dashboard } from "@/types"

export const dashboardFixture: Dashboard = {
  meta: {
    periodo: "Dez 2026", data_source: "real", fonte_rotulo: "Dados reais", fonte_tom: "positivo",
    parcial_ate: "2026-12-07", tem_caixa: true, tem_carteira: true,
  },
  kpis: {
    patrimonio_investido: { valor: 1000, num_ativos: 3 },
    saldo_mes: { valor: 4000, status: "superavit", rotulo_status: "positivo", tom: "positivo" },
    taxa_poupanca: {
      valor: 55, meta: 30, sobra: 4000, aportes: 1500, no_teto: false,
      rotulo_status: "atingida", tom: "positivo",
    },
    rentabilidade: { valor: 8.5, tom: "positivo" },
    proventos: { mes: 12.5, ano: 300 },
  },
  leitura_mes: "As despesas ficaram abaixo das receitas: sobrou caixa no mês.",
  historico_6m: [7, 8, 9, 10, 11, 12].map((m) => ({
    rotulo: `${["Jul", "Ago", "Set", "Out", "Nov", "Dez"][m - 7]}/26`, ano: 2026, mes: m,
    receitas: 1000 * m, despesas: 400 * m, investimentos: 100 * m,
  })),
  categorias_ano: {
    ano: 2026,
    itens: [
      { nome: "Moradia", gasto: 300, pct: 75 },
      { nome: "Mercado", gasto: 100, pct: 25 },
    ],
  },
  ano_a_ano: [
    { ano: 2025, receitas: 90000, despesas: 50000, investimentos: 10000 },
    { ano: 2026, receitas: 100000, despesas: 60000, investimentos: 12000 },
  ],
  raio_x: {
    metricas: {
      rentabilidade: 8.5, pct_exterior: 20, valor_exterior: 200, n_efetivo: 2.3, top5_pct: 100,
      maior_posicao: { rotulo: "AAA3", pct: 60 },
    },
    classes: [
      { nome: "Ações", valor: 600, pct: 60, cor: "#4C9BE8" },
      { nome: "FIIs", valor: 200, pct: 20, cor: "#E84C9B" },
      { nome: "ETF Exterior", valor: 200, pct: 20, cor: "#F5A623" },
    ],
    br_ext: { brasil: 800, exterior: 200 },
    top_posicoes: [
      { rotulo: "AAA3", ticker: "AAA3", classe: "Ações", valor: 600, pct: 60, cor: "#4C9BE8" },
      { rotulo: "BBB11", ticker: "BBB11", classe: "FIIs", valor: 200, pct: 20, cor: "#E84C9B" },
      { rotulo: "VOO", ticker: "VOO", classe: "ETF Exterior", valor: 200, pct: 20, cor: "#F5A623" },
    ],
    evolucao: [
      { rotulo: "Jan/26", mercado: 900, investido: 800 },
      { rotulo: "Fev/26", mercado: 950, investido: 850 },
    ],
  },
  avisos: ["Fora do patrimônio por falta de câmbio válido: Conta X (sem câmbio)."],
}
```

- [ ] **Step 2: Teste do KpiGrid que falha**

`web/src/components/KpiGrid.test.tsx`:

```tsx
import { render, screen } from "@testing-library/react"
import { describe, expect, it } from "vitest"
import { dashboardFixture as d } from "@/test/fixture"
import { KpiGrid } from "./KpiGrid"

const n = (s: string | null) => (s ?? "").replace(/\u00a0/g, " ")

describe("KpiGrid", () => {
  it("mostra os cinco indicadores formatados em pt-BR", () => {
    render(<KpiGrid kpis={d.kpis} meta={d.meta} />)
    expect(screen.getByText("Patrimônio investido")).toBeInTheDocument()
    expect(n(screen.getByTestId("kpi-patrimonio").textContent)).toContain("R$ 1.000,00")
    expect(n(screen.getByTestId("kpi-saldo").textContent)).toContain("R$ 4.000,00")
    expect(screen.getByTestId("kpi-taxa").textContent).toContain("55,0%")
    expect(screen.getByTestId("kpi-rentabilidade").textContent).toContain("+8,5%")
    expect(n(screen.getByTestId("kpi-proventos").textContent)).toContain("R$ 12,50")
  })

  it("patrimônio sem valor confiável mostra N/D, nunca zero", () => {
    const kpis = { ...d.kpis, patrimonio_investido: { valor: null, num_ativos: 0 } }
    render(<KpiGrid kpis={kpis} meta={d.meta} />)
    expect(screen.getByTestId("kpi-patrimonio").textContent).toContain("N/D")
  })

  it("proventos indisponíveis mostram N/D", () => {
    const kpis = { ...d.kpis, proventos: { mes: null, ano: null } }
    render(<KpiGrid kpis={kpis} meta={d.meta} />)
    expect(screen.getByTestId("kpi-proventos").textContent).toContain("N/D")
  })

  it("sem caixa no menu, os KPIs de caixa saem", () => {
    render(<KpiGrid kpis={d.kpis} meta={{ ...d.meta, tem_caixa: false }} />)
    expect(screen.queryByTestId("kpi-saldo")).toBeNull()
    expect(screen.queryByTestId("kpi-taxa")).toBeNull()
  })
})
```

- [ ] **Step 3: Rodar e ver falhar**

```powershell
cd web; npm test
```

Expected: FAIL (`Cannot find module './KpiGrid'`).

- [ ] **Step 4: Tema, tons e CSS**

Acrescentar ao fim de `web/src/index.css` (depois do que o shadcn gerou):

```css
:root {
  --cor-positivo: #00c896;
  --cor-alerta: #f6c90e;
  --cor-negativo: #fc5c7d;
  --cor-info: #4a9eff;
  --cor-invest: #9b59b6;
  --fundo: #f6f7f9;
  --cartao: #ffffff;
  --borda: #e3e6ea;
  --texto: #14181f;
  --texto-suave: #5b6472;
}
.dark {
  --fundo: #0e1117;
  --cartao: #161b24;
  --borda: #262d3a;
  --texto: #e8ecf2;
  --texto-suave: #9aa4b2;
}
body { background: var(--fundo); color: var(--texto); font-family: Inter, system-ui, sans-serif; }
@keyframes entrada { from { opacity: 0; transform: translateY(8px); } to { opacity: 1; transform: none; } }
.entrada { animation: entrada 0.45s ease both; }
@media (prefers-reduced-motion: reduce) { .entrada { animation: none; } }
```

`web/src/lib/tons.ts`:

```ts
import type { Tom } from "@/types"

export const corDoTom = (t: Tom): string => `var(--cor-${t})`

// Mesmas 10 cores de views/dashboard_geral.py::_CORES_CAT.
export const PALETA_CATEGORIAS = [
  "#4C9BE8", "#E84C9B", "#F5A623", "#2ECC71", "#A855F7",
  "#7C3AED", "#63cab7", "#E8C94C", "#4CE8D8", "#E8714C",
]
```

`web/src/hooks/useTema.ts`:

```ts
import { useCallback, useEffect, useState } from "react"

type Tema = "claro" | "escuro"
const CHAVE = "piloto-web-tema"

function inicial(): Tema {
  const salvo = localStorage.getItem(CHAVE)
  if (salvo === "claro" || salvo === "escuro") return salvo
  return window.matchMedia("(prefers-color-scheme: dark)").matches ? "escuro" : "claro"
}

export function useTema() {
  const [tema, setTema] = useState<Tema>(inicial)
  useEffect(() => {
    document.documentElement.classList.toggle("dark", tema === "escuro")
    localStorage.setItem(CHAVE, tema)
  }, [tema])
  const alternar = useCallback(() => setTema((t) => (t === "claro" ? "escuro" : "claro")), [])
  return { tema, alternar }
}
```

- [ ] **Step 5: Componentes**

`web/src/components/Secao.tsx`:

```tsx
import type { ReactNode } from "react"

export function Secao({ titulo, subtitulo, children }: { titulo: string; subtitulo?: string; children: ReactNode }) {
  return (
    <section className="entrada mt-8">
      <h2 className="text-lg font-semibold">{titulo}</h2>
      {subtitulo && <p className="mb-3 text-sm" style={{ color: "var(--texto-suave)" }}>{subtitulo}</p>}
      {children}
    </section>
  )
}
```

`web/src/components/Avisos.tsx`:

```tsx
export function Avisos({ avisos }: { avisos: string[] }) {
  if (avisos.length === 0) return null
  return (
    <ul className="mt-4 space-y-1 text-sm" aria-label="Avisos" style={{ color: "var(--cor-alerta)" }}>
      {avisos.map((a) => <li key={a}>⚠️ {a}</li>)}
    </ul>
  )
}
```

`web/src/components/Cabecalho.tsx`:

```tsx
import { Badge } from "@/components/ui/badge"
import { dataCurta } from "@/lib/format"
import { corDoTom } from "@/lib/tons"
import type { Dashboard } from "@/types"

interface Props { meta: Dashboard["meta"]; tema: "claro" | "escuro"; alternar: () => void }

export function Cabecalho({ meta, tema, alternar }: Props) {
  return (
    <header className="flex flex-wrap items-center justify-between gap-3">
      <div>
        <h1 className="text-2xl font-bold">Dashboard Geral</h1>
        <div className="mt-2 flex flex-wrap gap-2">
          <Badge variant="outline" style={{ color: corDoTom(meta.fonte_tom), borderColor: corDoTom(meta.fonte_tom) }}>
            {meta.fonte_rotulo}
          </Badge>
          <Badge variant="outline">Período · {meta.periodo}</Badge>
          {meta.parcial_ate && <Badge variant="outline">Mês parcial · até {dataCurta(meta.parcial_ate)}</Badge>}
        </div>
      </div>
      <button
        type="button" onClick={alternar} data-testid="alternar-tema"
        className="rounded-md border px-3 py-1.5 text-sm"
        style={{ borderColor: "var(--borda)", background: "var(--cartao)" }}
      >
        {tema === "claro" ? "🌙 Escuro" : "☀️ Claro"}
      </button>
    </header>
  )
}
```

`web/src/components/KpiGrid.tsx`:

```tsx
import { Card } from "@/components/ui/card"
import { moeda, percentual } from "@/lib/format"
import { corDoTom } from "@/lib/tons"
import type { Dashboard, Kpis, Tom } from "@/types"

interface Cartao { id: string; titulo: string; valor: string; detalhe: string; tom: Tom }

function montar(kpis: Kpis, meta: Dashboard["meta"]): Cartao[] {
  const lista: Cartao[] = []
  if (meta.tem_carteira) {
    const p = kpis.patrimonio_investido
    lista.push({
      id: "patrimonio", titulo: "Patrimônio investido", valor: moeda(p.valor), tom: "info",
      detalhe: p.valor === null
        ? "Valor de mercado da carteira indisponível"
        : `Valor de mercado consolidado · ${p.num_ativos} ativos`,
    })
  }
  if (meta.tem_caixa) {
    const s = kpis.saldo_mes
    lista.push({
      id: "saldo", titulo: "Saldo líquido do mês", valor: moeda(s.valor), tom: s.tom,
      detalhe: `Receitas menos despesas (aportes não são despesa) · ${s.rotulo_status}`,
    })
    const t = kpis.taxa_poupanca
    lista.push({
      id: "taxa", titulo: "Taxa de poupança", valor: percentual(t.valor), tom: t.tom,
      detalhe: `Sobra ${moeda(t.sobra)} + aportes ${moeda(t.aportes)}${t.no_teto ? " · no teto da renda" : ""} · meta ${t.meta}% · ${t.rotulo_status}`,
    })
  }
  if (meta.tem_carteira) {
    const r = kpis.rentabilidade
    lista.push({
      id: "rentabilidade", titulo: "Rentabilidade da carteira", valor: percentual(r.valor, true), tom: r.tom,
      detalhe: `Sobre o custo consolidado · ${r.valor >= 0 ? "resultado positivo" : "resultado negativo"}`,
    })
    const v = kpis.proventos
    lista.push({
      id: "proventos", titulo: "Proventos recebidos", valor: moeda(v.mes), tom: "positivo",
      detalhe: v.mes === null || v.ano === null
        ? "Proventos da carteira indisponíveis"
        : `Pagos no mês · no ano: ${moeda(v.ano)}`,
    })
  }
  return lista
}

export function KpiGrid({ kpis, meta }: { kpis: Kpis; meta: Dashboard["meta"] }) {
  const cartoes = montar(kpis, meta)
  if (cartoes.length === 0) return null
  return (
    <div className="mt-6 grid gap-4" style={{ gridTemplateColumns: `repeat(auto-fit, minmax(210px, 1fr))` }}
         aria-label="Indicadores financeiros principais">
      {cartoes.map((c, i) => (
        <Card key={c.id} data-testid={`kpi-${c.id}`} className="entrada p-4 transition-transform hover:-translate-y-0.5"
              style={{ background: "var(--cartao)", borderColor: "var(--borda)", animationDelay: `${i * 60}ms` }}>
          <div className="text-xs uppercase tracking-wide" style={{ color: "var(--texto-suave)" }}>{c.titulo}</div>
          <div className="mt-1 whitespace-nowrap text-2xl font-bold" style={{ color: corDoTom(c.tom) }}>{c.valor}</div>
          <div className="mt-1 text-xs" style={{ color: "var(--texto-suave)" }}>{c.detalhe}</div>
        </Card>
      ))}
    </div>
  )
}
```

`web/src/App.tsx`:

```tsx
import { useEffect, useState } from "react"
import { Avisos } from "@/components/Avisos"
import { Cabecalho } from "@/components/Cabecalho"
import { KpiGrid } from "@/components/KpiGrid"
import { useTema } from "@/hooks/useTema"
import { buscarDashboard } from "@/lib/api"
import type { Dashboard } from "@/types"

export default function App() {
  const { tema, alternar } = useTema()
  const [dados, setDados] = useState<Dashboard | null>(null)
  const [erro, setErro] = useState<string | null>(null)

  useEffect(() => {
    buscarDashboard().then(setDados).catch((e: Error) => setErro(e.message))
  }, [])

  return (
    <main className="mx-auto max-w-6xl p-6">
      {erro && <p role="alert" style={{ color: "var(--cor-negativo)" }}>Não foi possível carregar: {erro}</p>}
      {!dados && !erro && <p style={{ color: "var(--texto-suave)" }}>Carregando…</p>}
      {dados && (
        <>
          <Cabecalho meta={dados.meta} tema={tema} alternar={alternar} />
          <KpiGrid kpis={dados.kpis} meta={dados.meta} />
          <Avisos avisos={dados.avisos} />
        </>
      )}
    </main>
  )
}
```

Conferir que `web/src/main.tsx` importa `./index.css` e renderiza `<App />`; apagar `App.css` e o logo de exemplo do Vite se sobrarem.

- [ ] **Step 6: Rodar e ver passar**

```powershell
npm test
npx tsc -b
```

Expected: PASS (testes de formato + 4 do KpiGrid); `tsc` limpo.

- [ ] **Step 7: Olhar no navegador com a API em MOCK_MODE**

Subir a API (Task 4, Step 5) e, em `web/`, `npm run dev`. Abrir http://127.0.0.1:5173 no painel de navegador, tirar um screenshot e conferir: cabeçalho com chips, cinco KPIs, botão de tema alterna claro/escuro, console sem erro. (Se usar `preview_start`, criar `.claude/launch.json` com duas entradas, `api` e `web`, e não commitar esse arquivo se já houver outro no repositório.)

- [ ] **Step 8: Commit**

```powershell
cd ..
git add web
git commit -m "Piloto web: cabecalho, KPIs, avisos e tema claro/escuro" -m "Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

---

### Task 8: Gráficos do caixa (histórico 6 meses, categorias, ano a ano)

**Files:**
- Create: `web/src/components/Cartao.tsx`, `web/src/components/GraficoHistorico.tsx`, `web/src/components/GraficoCategorias.tsx`, `web/src/components/GraficoAnoAno.tsx`, `web/src/components/TooltipMoeda.tsx`, `web/src/components/Graficos.test.tsx`
- Modify: `web/src/App.tsx`

**Interfaces:**
- Consumes: `PontoHistorico`, `Categoria`, `AnoAno` (`@/types`); `moeda`, `moedaCompacta`, `percentual`; `corDoTom`, `PALETA_CATEGORIAS`; `Secao`.
- Produces: `<GraficoHistorico dados={PontoHistorico[]} />` (barras de receitas e despesas + linha de investimentos), `<GraficoCategorias ano itens />` (rosca das 8 maiores + lista das 5 maiores e "+ N outras categorias"), `<GraficoAnoAno dados={AnoAno[]} />` (barras agrupadas + tabela). Todos mostram texto vazio (`"Sem histórico disponível."`, etc.) quando não há dado, igual à tela do Streamlit.

Recharts em jsdom não mede tamanho (o `ResponsiveContainer` fica com largura 0). Por isso o teste cobre o **estado vazio** e o **texto/tabela** dos componentes, que não dependem de medida; a conferência visual dos gráficos é no navegador (Step 6).

- [ ] **Step 1: Teste que falha**

`web/src/components/Graficos.test.tsx`:

```tsx
import { render, screen } from "@testing-library/react"
import { describe, expect, it } from "vitest"
import { dashboardFixture as d } from "@/test/fixture"
import { GraficoAnoAno } from "./GraficoAnoAno"
import { GraficoCategorias } from "./GraficoCategorias"
import { GraficoHistorico } from "./GraficoHistorico"

const n = (s: string | null) => (s ?? "").replace(/\u00a0/g, " ")

describe("gráficos do caixa", () => {
  it("histórico vazio diz que não há histórico", () => {
    render(<GraficoHistorico dados={[]} />)
    expect(screen.getByText("Sem histórico disponível.")).toBeInTheDocument()
  })

  it("categorias vazias dizem o ano sem despesas", () => {
    render(<GraficoCategorias ano={2026} itens={[]} />)
    expect(screen.getByText("Sem despesas registradas em 2026.")).toBeInTheDocument()
  })

  it("categorias listam nome, valor e percentual", () => {
    render(<GraficoCategorias ano={2026} itens={d.categorias_ano.itens} />)
    const linha = screen.getByTestId("categoria-Moradia")
    expect(n(linha.textContent)).toContain("R$ 300,00")
    expect(linha.textContent).toContain("75,0%")
  })

  it("categorias além das 5 primeiras viram '+ N outras'", () => {
    const itens = Array.from({ length: 7 }, (_, i) => ({ nome: `C${i}`, gasto: 10, pct: 100 / 7 }))
    render(<GraficoCategorias ano={2026} itens={itens} />)
    expect(screen.getByText(/\+ 2 outras categorias/)).toBeInTheDocument()
  })

  it("ano a ano traz a tabela com os valores formatados", () => {
    render(<GraficoAnoAno dados={d.ano_a_ano} />)
    expect(n(screen.getByTestId("ano-2026").textContent)).toContain("R$ 100.000,00")
  })

  it("ano a ano vazio diz que não há histórico anual", () => {
    render(<GraficoAnoAno dados={[]} />)
    expect(screen.getByText("Sem histórico anual disponível.")).toBeInTheDocument()
  })
})
```

- [ ] **Step 2: Rodar e ver falhar**

```powershell
cd web; npm test
```

Expected: FAIL (módulos não existem).

- [ ] **Step 3: Componentes base**

`web/src/components/Cartao.tsx`:

```tsx
import type { ReactNode } from "react"
import { Card } from "@/components/ui/card"

export function Cartao({ titulo, children }: { titulo?: string; children: ReactNode }) {
  return (
    <Card className="entrada p-4" style={{ background: "var(--cartao)", borderColor: "var(--borda)" }}>
      {titulo && <h3 className="mb-2 text-sm font-semibold">{titulo}</h3>}
      {children}
    </Card>
  )
}
```

`web/src/components/TooltipMoeda.tsx`:

```tsx
import { moeda } from "@/lib/format"

interface Item { name?: string; value?: number; color?: string }
interface Props { active?: boolean; payload?: Item[]; label?: string }

export function TooltipMoeda({ active, payload, label }: Props) {
  if (!active || !payload?.length) return null
  return (
    <div className="rounded-md border px-3 py-2 text-xs shadow-lg"
         style={{ background: "var(--cartao)", borderColor: "var(--borda)", color: "var(--texto)" }}>
      {label && <div className="mb-1 font-semibold">{label}</div>}
      {payload.map((p) => (
        <div key={p.name} style={{ color: p.color }}>{p.name}: {moeda(p.value ?? 0)}</div>
      ))}
    </div>
  )
}
```

- [ ] **Step 4: Os três gráficos**

`web/src/components/GraficoHistorico.tsx`:

```tsx
import { Bar, CartesianGrid, ComposedChart, Legend, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts"
import { moedaCompacta } from "@/lib/format"
import type { PontoHistorico } from "@/types"
import { TooltipMoeda } from "./TooltipMoeda"

export function GraficoHistorico({ dados }: { dados: PontoHistorico[] }) {
  if (dados.length === 0) return <p className="text-sm">Sem histórico disponível.</p>
  return (
    <div style={{ width: "100%", height: 320 }}>
      <ResponsiveContainer>
        <ComposedChart data={dados} margin={{ top: 10, right: 8, bottom: 0, left: 0 }}>
          <CartesianGrid stroke="var(--borda)" vertical={false} />
          <XAxis dataKey="rotulo" stroke="var(--texto-suave)" fontSize={12} />
          <YAxis stroke="var(--texto-suave)" fontSize={12} tickFormatter={moedaCompacta} width={70} />
          <Tooltip content={<TooltipMoeda />} cursor={{ fill: "rgba(128,128,128,0.08)" }} />
          <Legend />
          <Bar dataKey="receitas" name="Receitas" fill="var(--cor-positivo)" radius={[4, 4, 0, 0]} animationDuration={700} />
          <Bar dataKey="despesas" name="Despesas" fill="var(--cor-negativo)" radius={[4, 4, 0, 0]} animationDuration={700} />
          <Line dataKey="investimentos" name="Investimentos" type="monotone" stroke="var(--cor-invest)"
                strokeWidth={2.5} dot={{ r: 4 }} animationDuration={900} />
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  )
}
```

`web/src/components/GraficoCategorias.tsx`:

```tsx
import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from "recharts"
import { moeda, percentual } from "@/lib/format"
import { PALETA_CATEGORIAS } from "@/lib/tons"
import type { Categoria } from "@/types"
import { TooltipMoeda } from "./TooltipMoeda"

export function GraficoCategorias({ ano, itens }: { ano: number; itens: Categoria[] }) {
  if (itens.length === 0) return <p className="text-sm">Sem despesas registradas em {ano}.</p>
  const rosca = itens.slice(0, 8)
  const restante = itens.slice(5).reduce((soma, c) => soma + c.gasto, 0)
  return (
    <div>
      <div style={{ width: "100%", height: 240 }}>
        <ResponsiveContainer>
          <PieChart>
            <Pie data={rosca} dataKey="gasto" nameKey="nome" innerRadius="58%" outerRadius="90%"
                 paddingAngle={2} stroke="var(--cartao)" animationDuration={800}>
              {rosca.map((c, i) => <Cell key={c.nome} fill={PALETA_CATEGORIAS[i % PALETA_CATEGORIAS.length]} />)}
            </Pie>
            <Tooltip content={<TooltipMoeda />} />
          </PieChart>
        </ResponsiveContainer>
      </div>
      <ul className="mt-2">
        {itens.slice(0, 5).map((c) => (
          <li key={c.nome} data-testid={`categoria-${c.nome}`}
              className="flex justify-between border-b py-1 text-sm" style={{ borderColor: "var(--borda)" }}>
            <span style={{ color: "var(--texto-suave)" }}>{c.nome}</span>
            <span className="font-semibold">{moeda(c.gasto)} <span className="text-xs" style={{ color: "var(--texto-suave)" }}>{percentual(c.pct)}</span></span>
          </li>
        ))}
      </ul>
      {itens.length > 5 && (
        <p className="mt-1 text-xs" style={{ color: "var(--texto-suave)" }}>
          + {itens.length - 5} outras categorias · {moeda(restante)}
        </p>
      )}
    </div>
  )
}
```

`web/src/components/GraficoAnoAno.tsx`:

```tsx
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts"
import { moeda, moedaCompacta } from "@/lib/format"
import type { AnoAno } from "@/types"
import { TooltipMoeda } from "./TooltipMoeda"

export function GraficoAnoAno({ dados }: { dados: AnoAno[] }) {
  if (dados.length === 0) return <p className="text-sm">Sem histórico anual disponível.</p>
  const serie = dados.map((d) => ({ ...d, rotulo: String(d.ano) }))
  return (
    <div>
      <div style={{ width: "100%", height: 240 }}>
        <ResponsiveContainer>
          <BarChart data={serie} margin={{ top: 10, right: 8, bottom: 0, left: 0 }}>
            <CartesianGrid stroke="var(--borda)" vertical={false} />
            <XAxis dataKey="rotulo" stroke="var(--texto-suave)" fontSize={12} />
            <YAxis stroke="var(--texto-suave)" fontSize={12} tickFormatter={moedaCompacta} width={70} />
            <Tooltip content={<TooltipMoeda />} cursor={{ fill: "rgba(128,128,128,0.08)" }} />
            <Legend />
            <Bar dataKey="receitas" name="Receitas" fill="var(--cor-positivo)" radius={[4, 4, 0, 0]} animationDuration={700} />
            <Bar dataKey="investimentos" name="Investimentos" fill="var(--cor-invest)" radius={[4, 4, 0, 0]} animationDuration={700} />
            <Bar dataKey="despesas" name="Despesas" fill="var(--cor-negativo)" radius={[4, 4, 0, 0]} animationDuration={700} />
          </BarChart>
        </ResponsiveContainer>
      </div>
      <table className="mt-3 w-full text-sm">
        <thead><tr style={{ color: "var(--texto-suave)" }}>
          <th className="text-left">Ano</th><th className="text-right">Receitas</th>
          <th className="text-right">Investimentos</th><th className="text-right">Despesas</th>
        </tr></thead>
        <tbody>
          {dados.map((d) => (
            <tr key={d.ano} data-testid={`ano-${d.ano}`}>
              <td>{d.ano}</td><td className="text-right">{moeda(d.receitas)}</td>
              <td className="text-right">{moeda(d.investimentos)}</td><td className="text-right">{moeda(d.despesas)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
```

- [ ] **Step 5: Ligar no `App.tsx`**

Em `web/src/App.tsx`, importar `Cartao`, `Secao`, os três gráficos e, dentro do bloco `{dados && (...)}`, depois de `<KpiGrid .../>`:

```tsx
{dados.leitura_mes && (
  <p className="mt-4 rounded-md border p-3 text-sm" style={{ borderColor: "var(--borda)", background: "var(--cartao)" }}>
    <strong>Leitura do mês.</strong> {dados.leitura_mes} Os valores acima são fatos do período.
  </p>
)}
{dados.meta.tem_caixa && (
  <Secao titulo="Evolução financeira"
         subtitulo="Receitas, despesas e investimentos dos últimos 6 meses, as categorias que mais pesam no ano e o comparativo ano a ano.">
    <Cartao><GraficoHistorico dados={dados.historico_6m} /></Cartao>
    <div className="mt-4 grid gap-4 md:grid-cols-2">
      <Cartao titulo={`Despesas por categoria (${dados.categorias_ano.ano})`}>
        <GraficoCategorias ano={dados.categorias_ano.ano} itens={dados.categorias_ano.itens} />
      </Cartao>
      <Cartao titulo="Comparativo ano a ano"><GraficoAnoAno dados={dados.ano_a_ano} /></Cartao>
    </div>
  </Secao>
)}
```

Mover `<Avisos .../>` para o fim, depois das seções.

- [ ] **Step 6: Rodar testes e conferir no navegador**

```powershell
npm test
npx tsc -b
```

Expected: PASS. Com API (MOCK_MODE) e `npm run dev` ligados, abrir a página, tirar screenshot nos temas claro e escuro: as barras animam ao carregar, o tooltip aparece ao passar o mouse, a rosca mostra as categorias, e o console não tem erro.

- [ ] **Step 7: Commit**

```powershell
cd ..
git add web
git commit -m "Piloto web: graficos do caixa (historico 6m, categorias, ano a ano)" -m "Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

---

### Task 9: Raio-X da carteira

**Files:**
- Create: `web/src/components/RaioX.tsx`, `web/src/components/RaioX.test.tsx`
- Modify: `web/src/App.tsx`

**Interfaces:**
- Consumes: `RaioX` (`@/types`), `moeda`, `moedaCompacta`, `percentual`, `corDoTom`, `PALETA_CATEGORIAS`, `Cartao`, `Secao`, `TooltipMoeda`.
- Produces: `<RaioX dados={RaioX} />`: quatro mini-métricas (Rentabilidade, Exterior, N efetivo, Top 5 com maior posição), rosca de classes, barras Brasil × Exterior, barras horizontais das maiores posições, linha de evolução (mercado preenchido + "Custo histórico" pontilhada, só se algum `investido` for maior que 0). Sem posições: não renderiza nada. Sem evolução: texto "A evolução dos investimentos ainda não está disponível."

Cores das métricas, iguais às da tela do Streamlit: N efetivo `< 10` → alerta, senão positivo; Top 5 `> 50` → negativo, senão positivo. Essas duas comparações são **só de apresentação** e já existem na view (`_secao_raio_x_portfolio`); manter o mesmo limiar aqui e anotar no PR como candidato a subir para o módulo compartilhado na v2.

- [ ] **Step 1: Teste que falha**

`web/src/components/RaioX.test.tsx`:

```tsx
import { render, screen } from "@testing-library/react"
import { describe, expect, it } from "vitest"
import { dashboardFixture as d } from "@/test/fixture"
import { RaioX } from "./RaioX"

const n = (s: string | null) => (s ?? "").replace(/\u00a0/g, " ")

describe("RaioX", () => {
  it("mostra as quatro métricas vindas da API, sem recalcular", () => {
    render(<RaioX dados={d.raio_x} />)
    expect(screen.getByTestId("metrica-rentabilidade").textContent).toContain("+8,5%")
    expect(screen.getByTestId("metrica-exterior").textContent).toContain("20,0%")
    expect(n(screen.getByTestId("metrica-exterior").textContent)).toContain("R$ 200,00")
    expect(screen.getByTestId("metrica-n-efetivo").textContent).toContain("2,3")
    expect(screen.getByTestId("metrica-top5").textContent).toContain("100,0%")
    expect(screen.getByTestId("metrica-top5").textContent).toContain("AAA3")
  })

  it("sem posições não desenha o raio-x", () => {
    const { container } = render(<RaioX dados={{ ...d.raio_x, top_posicoes: [] }} />)
    expect(container).toBeEmptyDOMElement()
  })

  it("sem evolução avisa que ainda não está disponível", () => {
    render(<RaioX dados={{ ...d.raio_x, evolucao: [] }} />)
    expect(screen.getByText("A evolução dos investimentos ainda não está disponível.")).toBeInTheDocument()
  })
})
```

- [ ] **Step 2: Rodar e ver falhar**

```powershell
cd web; npm test
```

Expected: FAIL (`./RaioX` não existe).

- [ ] **Step 3: Implementar**

`web/src/components/RaioX.tsx`:

```tsx
import {
  Area, Bar, BarChart, CartesianGrid, Cell, ComposedChart, Line, Pie, PieChart,
  ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts"
import { moeda, moedaCompacta, percentual } from "@/lib/format"
import { PALETA_CATEGORIAS, corDoTom } from "@/lib/tons"
import type { RaioX as RaioXDados, Tom } from "@/types"
import { Cartao } from "./Cartao"
import { Secao } from "./Secao"
import { TooltipMoeda } from "./TooltipMoeda"

function Metrica({ id, titulo, valor, detalhe, tom }: { id: string; titulo: string; valor: string; detalhe: string; tom: Tom }) {
  return (
    <Cartao>
      <div data-testid={`metrica-${id}`}>
        <div className="text-xs uppercase tracking-wide" style={{ color: "var(--texto-suave)" }}>{titulo}</div>
        <div className="text-xl font-bold" style={{ color: corDoTom(tom) }}>{valor}</div>
        <div className="text-xs" style={{ color: "var(--texto-suave)" }}>{detalhe}</div>
      </div>
    </Cartao>
  )
}

export function RaioX({ dados }: { dados: RaioXDados }) {
  if (dados.top_posicoes.length === 0) return null
  const m = dados.metricas
  const brExt = [
    { nome: "Brasil", valor: dados.br_ext.brasil, cor: "var(--cor-positivo)" },
    { nome: "Exterior", valor: dados.br_ext.exterior, cor: "var(--cor-info)" },
  ]
  const topo = [...dados.top_posicoes].reverse()          // maior fica no alto do gráfico
  const mostraCusto = dados.evolucao.some((p) => (p.investido ?? 0) > 0)
  return (
    <Secao titulo="Raio X do portfólio investido"
           subtitulo="Alocação, diversificação, concentração e evolução do patrimônio — apurados sobre o que você tem de fato em carteira.">
      <div className="grid gap-4" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))" }}>
        <Metrica id="rentabilidade" titulo="Rentabilidade" valor={percentual(m.rentabilidade, true)}
                 detalhe="Sobre o custo consolidado" tom={m.rentabilidade >= 0 ? "positivo" : "negativo"} />
        <Metrica id="exterior" titulo="Exterior" valor={percentual(m.pct_exterior)}
                 detalhe={`${moeda(m.valor_exterior)} em ativos globais`} tom="info" />
        <Metrica id="n-efetivo" titulo="N efetivo" valor={m.n_efetivo.toFixed(1).replace(".", ",")}
                 detalhe="Ativos equivalentes por diversificação" tom={m.n_efetivo < 10 ? "alerta" : "positivo"} />
        <Metrica id="top5" titulo="Top 5" valor={percentual(m.top5_pct)}
                 detalhe={m.maior_posicao ? `Maior posição: ${m.maior_posicao.rotulo} (${percentual(m.maior_posicao.pct)})` : ""}
                 tom={m.top5_pct > 50 ? "negativo" : "positivo"} />
      </div>

      <div className="mt-4 grid gap-4 md:grid-cols-2">
        <Cartao titulo="Alocação por classe">
          <div style={{ width: "100%", height: 260 }}>
            <ResponsiveContainer>
              <PieChart>
                <Pie data={dados.classes} dataKey="valor" nameKey="nome" innerRadius="58%" outerRadius="90%"
                     paddingAngle={2} stroke="var(--cartao)" animationDuration={800}>
                  {dados.classes.map((c, i) => <Cell key={c.nome} fill={c.cor ?? PALETA_CATEGORIAS[i % PALETA_CATEGORIAS.length]} />)}
                </Pie>
                <Tooltip content={<TooltipMoeda />} />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </Cartao>
        <Cartao titulo="Brasil vs Exterior">
          <div style={{ width: "100%", height: 260 }}>
            <ResponsiveContainer>
              <BarChart data={brExt} margin={{ top: 20, right: 8, bottom: 0, left: 0 }}>
                <CartesianGrid stroke="var(--borda)" vertical={false} />
                <XAxis dataKey="nome" stroke="var(--texto-suave)" fontSize={12} />
                <YAxis stroke="var(--texto-suave)" fontSize={12} tickFormatter={moedaCompacta} width={70} />
                <Tooltip content={<TooltipMoeda />} cursor={{ fill: "rgba(128,128,128,0.08)" }} />
                <Bar dataKey="valor" name="Valor" radius={[6, 6, 0, 0]} animationDuration={700}>
                  {brExt.map((b) => <Cell key={b.nome} fill={b.cor} />)}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Cartao>
      </div>

      <div className="mt-4 grid gap-4 md:grid-cols-2">
        <Cartao titulo="Maiores posições">
          <div style={{ width: "100%", height: 320 }}>
            <ResponsiveContainer>
              <BarChart data={topo} layout="vertical" margin={{ top: 0, right: 24, bottom: 0, left: 0 }}>
                <CartesianGrid stroke="var(--borda)" horizontal={false} />
                <XAxis type="number" stroke="var(--texto-suave)" fontSize={12} tickFormatter={moedaCompacta} />
                <YAxis type="category" dataKey="rotulo" stroke="var(--texto-suave)" fontSize={12} width={110} />
                <Tooltip content={<TooltipMoeda />} cursor={{ fill: "rgba(128,128,128,0.08)" }} />
                <Bar dataKey="valor" name="Valor de mercado" radius={[0, 6, 6, 0]} animationDuration={700}>
                  {topo.map((p, i) => <Cell key={p.ticker} fill={p.cor ?? PALETA_CATEGORIAS[i % PALETA_CATEGORIAS.length]} />)}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Cartao>
        <Cartao titulo="Evolução dos investimentos">
          {dados.evolucao.length === 0 ? (
            <p className="text-sm">A evolução dos investimentos ainda não está disponível.</p>
          ) : (
            <div style={{ width: "100%", height: 320 }}>
              <ResponsiveContainer>
                <ComposedChart data={dados.evolucao} margin={{ top: 10, right: 8, bottom: 0, left: 0 }}>
                  <CartesianGrid stroke="var(--borda)" vertical={false} />
                  <XAxis dataKey="rotulo" stroke="var(--texto-suave)" fontSize={12} />
                  <YAxis stroke="var(--texto-suave)" fontSize={12} tickFormatter={moedaCompacta} width={70} />
                  <Tooltip content={<TooltipMoeda />} />
                  <Area dataKey="mercado" name="Valor de mercado" type="monotone" stroke="var(--cor-positivo)"
                        fill="var(--cor-positivo)" fillOpacity={0.12} strokeWidth={3} animationDuration={900} />
                  {mostraCusto && (
                    <Line dataKey="investido" name="Custo histórico" type="monotone" stroke="var(--cor-invest)"
                          strokeWidth={2} strokeDasharray="4 4" dot={{ r: 3 }} animationDuration={900} />
                  )}
                </ComposedChart>
              </ResponsiveContainer>
            </div>
          )}
        </Cartao>
      </div>
    </Secao>
  )
}
```

- [ ] **Step 4: Ligar no `App.tsx`**

Importar `RaioX` e, depois da seção "Evolução financeira" e antes de `<Avisos />`:

```tsx
{dados.meta.tem_carteira && <RaioX dados={dados.raio_x} />}
```

- [ ] **Step 5: Rodar e conferir**

```powershell
npm test
npx tsc -b
npm run build
```

Expected: testes PASS; `tsc` limpo; `vite build` conclui sem erro. No navegador (API em MOCK_MODE): rosca, barras Brasil × Exterior, maiores posições, evolução com área e linha pontilhada, nos dois temas.

- [ ] **Step 6: Commit**

```powershell
cd ..
git add web
git commit -m "Piloto web: raio-X da carteira (classes, Brasil x exterior, posicoes, evolucao)" -m "Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

---

### Task 10: Medição lado a lado e fechamento

**Files:**
- Create: `scripts/bench_piloto_web.py`, `docs/piloto_web_medicao.md`
- Modify: `web/README.md` (link para a medição)

**Interfaces:**
- Consumes: `api.dashboard_payload.montar_dashboard`; API rodando em `127.0.0.1:8000`; Streamlit rodando (`streamlit run app.py`, porta 8501 por padrão); front em `127.0.0.1:5173`.

Duas medidas, como no spec: **tempo até a tela útil** e **tempo de resposta a um clique**. O dado vem das mesmas funções do `core/` nos dois lados, então o script mede a parte do servidor e a medição no navegador mede o que muda de verdade (renderização e interação).

- [ ] **Step 1: Script do lado do servidor**

`scripts/bench_piloto_web.py`:

```python
"""Mede o tempo de montar o JSON do piloto web (lado servidor).

Uso:  py -3.12 scripts/bench_piloto_web.py [repeticoes]
Sem MOCK_MODE usa os bancos configurados no .env (copie o .env do checkout
principal para o worktree; ele nunca vai para o git).
"""
from __future__ import annotations

import statistics
import sys
import time

from api.dashboard_payload import montar_dashboard


def main(repeticoes: int = 5) -> None:
    tempos = []
    for i in range(repeticoes):
        t0 = time.perf_counter()
        montar_dashboard()
        tempos.append(time.perf_counter() - t0)
        print(f"  rodada {i + 1}: {tempos[-1] * 1000:.0f} ms")
    print(f"1ª (fria): {tempos[0] * 1000:.0f} ms")
    if len(tempos) > 1:
        print(f"demais (mediana): {statistics.median(tempos[1:]) * 1000:.0f} ms")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 5)
```

- [ ] **Step 2: Rodar o lado do servidor**

```powershell
py -3.12 scripts/bench_piloto_web.py 5
```

Expected: cinco tempos e a mediana. Anotar na tabela do Step 4. Com `MOCK_MODE=true` o número só prova que o script roda; a medição que vale usa os dados reais (o usuário copia o `.env`, ver Task 1 Step 4).

- [ ] **Step 3: Medição no navegador (mesmo gesto nos dois apps)**

Com os três processos no ar (API, `npm run dev`, `streamlit run app.py`), no painel de navegador, para **cada** app (web em `http://127.0.0.1:5173`, Streamlit em `http://localhost:8501`, tela Dashboard Geral):

a) **Tempo até a tela útil**: navegar para a URL e, logo em seguida, rodar no `javascript_tool`:

```js
(() => {
  const t0 = performance.timeOrigin;
  return new Promise((ok) => {
    const ve = () => document.body.innerText.includes("Patrimônio investido");
    const fim = () => ok(Math.round(performance.now()));
    if (ve()) return fim();
    new MutationObserver((_, o) => { if (ve()) { o.disconnect(); fim(); } })
      .observe(document.body, { childList: true, subtree: true, characterData: true });
  });
})()
```

O valor devolvido são os ms desde o início da navegação até o KPI aparecer. Repetir 5 vezes por app (recarregar a página entre as medidas) e anotar a mediana.

b) **Resposta ao clique**: o gesto comparável nos dois é **alternar o tema** (claro ↔ escuro). No web é o botão "Escuro/Claro" do cabeçalho; no Streamlit, o controle de tema que o app já tem. Para cada app, rodar antes do clique:

```js
window.__medirClique = (seletor) => new Promise((ok) => {
  const alvo = document.querySelector(seletor);
  const ini = performance.now();
  let ultimo = ini;
  const obs = new MutationObserver(() => { ultimo = performance.now(); });
  obs.observe(document.body, { childList: true, subtree: true, attributes: true, characterData: true });
  alvo.click();
  const espera = setInterval(() => {
    if (performance.now() - ultimo > 400) { clearInterval(espera); obs.disconnect(); ok(Math.round(ultimo - ini)); }
  }, 100);
});
```

e chamar `await window.__medirClique('<seletor do botão>')` (no web: `[data-testid="alternar-tema"]`; no Streamlit, descobrir o seletor com `find`/`read_page`). O valor é o tempo até o DOM parar de mudar. 5 repetições, mediana.

- [ ] **Step 4: Registrar o resultado**

`docs/piloto_web_medicao.md`:

```markdown
# Piloto web — medição lado a lado

Data: 2026-12-DD. Máquina: <a do usuário>. Dados: reais / MOCK_MODE (marcar).

| Medida | Streamlit | Web (React) |
|---|---|---|
| Montar os dados no servidor (mediana, ms) | _preencher_ | _preencher_ |
| Tempo até a tela útil (mediana de 5, ms) | _preencher_ | _preencher_ |
| Resposta ao clique de tema (mediana de 5, ms) | _preencher_ | _preencher_ |

## Leitura
- _Uma frase simples sobre o que a medição mostra._

## Revisão visual (do usuário)
- O visual é o que você queria? _sim / não / o que ajustar_
```

Preencher com os números medidos no Step 2 e no Step 3 (substituir `_preencher_`, `DD`, e a máquina). Não commitar o arquivo com `_preencher_` restante.

- [ ] **Step 5: Verificação final antes de entregar**

```powershell
py -3.12 -m ruff check api core/dashboard_geral_calc.py views/dashboard_geral.py tests/test_dashboard_geral_calc.py tests/test_api_dashboard_payload.py tests/test_api_dashboard_http.py tests/test_api_equivalencia_streamlit.py scripts/bench_piloto_web.py
py -3.12 -m pytest tests/test_dashboard_geral_calc.py tests/test_dashboard_geral_modernization.py tests/test_auditoria_pendencias_pequenas.py tests/test_controle_reserva_kpis_fatura.py tests/test_controle_indicadores.py tests/test_b3_score_sem_par.py tests/test_configuracoes_sincronizadas.py tests/test_api_dashboard_payload.py tests/test_api_dashboard_http.py tests/test_api_equivalencia_streamlit.py -q
cd web; npm test; npx tsc -b; npm run build; cd ..
git status --short
```

Expected: tudo verde; `git status` mostra só os arquivos desta task. Conferir também que nenhum dado real entrou: `git diff origin/main --stat` e uma olhada rápida em `docs/piloto_web_medicao.md` (só tempos, sem valores em R$ do usuário).

- [ ] **Step 6: Commit**

```powershell
git add scripts/bench_piloto_web.py docs/piloto_web_medicao.md web/README.md
git commit -m "Piloto web: script e registro da medicao lado a lado" -m "Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

- [ ] **Step 7: Nota para o PR (quando o usuário pedir o PR)**

Texto-base do PR, em português simples:

> **Piloto web do Dashboard Geral (só local).** Novo: `api/` (FastAPI, só `127.0.0.1`) e `web/` (React). As contas que a tela do Streamlit fazia sozinha subiram para `core/dashboard_geral_calc.py`, e as duas telas usam a mesma função. O Streamlit segue igual para o usuário.
> **Configurações (Mapa do App, Documentação, Grau de Confiança):** não mudam. O piloto não entra no menu do Streamlit, não adiciona tela e não muda tabela lida.
> **Gêmeos:** busquei as outras cópias dessas contas no repositório; as que sobraram estão listadas abaixo com o motivo.
> **Revisão do Codex:** esperar terminar no último commit antes do merge (regra do CLAUDE.md). Merge só quando o usuário pedir.

Antes de escrever o PR, rodar a busca de gêmeos e listar o resultado:

```powershell
git grep -n "_split_br_ext\|_n_efetivo\|def .*rotulo_do_periodo\|def mes_parcial_ate\|_is_exterior_position\|_MESES_PT = " -- "*.py"
```

Cada ocorrência fora de `core/dashboard_geral_calc.py` e dos aliases de `views/dashboard_geral.py` precisa de uma linha no PR dizendo por que ficou.

---

## Auto-revisão

**Cobertura do spec**

| Requisito do spec | Onde |
|---|---|
| API FastAPI só `127.0.0.1`, CORS só Vite local | Task 4 (testes de CORS, `HOST`, método de escrita) |
| Um endpoint `GET /api/dashboard` com `meta`, `kpis`, `historico_6m`, `categorias_ano`, `ano_a_ano`, `raio_x`, `avisos` | Tasks 3–4 (+ `leitura_mes`, extra do spec "leitura do mês" da tela) |
| Fonte que falha nomeada em `avisos` | Task 3 (`_ler`, testes) |
| Valor bruto na API; formato só no front | Task 3 (floats) e Task 6 (`format.ts`) |
| Contas da view sobem para módulo sem Streamlit; duas telas chamam a mesma função | Task 2 (+ guarda de gêmeos), Task 5 |
| Teste de equivalência API × Streamlit | Task 5 |
| Teste da API com dados sintéticos (`TestClient`) | Tasks 3–4 |
| Escopo: cabeçalho, KPIs, histórico 6m, categorias, ano a ano, raio-X, aviso de câmbio, tema claro/escuro | Tasks 7–9 |
| Fora: resumo por módulo, carteiras recomendadas, portão, ocultar seções | Não implementados (v2). `areas` já filtra caixa/carteira, igual à tela |
| Medição lado a lado + revisão visual do usuário | Task 10 |
| Sem escrita no banco, sem credencial nova, sem dado real no repo | Restrições globais; fixtures sintéticas; `.env` só copiado à mão |
| Configurações não mudam; dizer no PR | Task 10 Step 7 + `test_configuracoes_sincronizadas.py` rodado na Task 5 e 10 |
| Branch nova, sem remover arquivo de `views/` | Task 1 (worktree); Task 2 só troca definições por imports |

**Varredura de lacunas.** Sem "TBD"/"TODO". Dois pontos dependem de olhar o código no momento: o jeito de interceptar `st.markdown` (Task 5, copiar do teste existente citado) e o seletor do controle de tema do Streamlit (Task 10, descobrir com `find`). Ambos dizem onde olhar.

**Consistência de nomes.** `montar_dashboard`, `DashboardIndisponivel`, `rotulo_do_periodo`, `mes_parcial_ate`, `split_br_ext`, `n_efetivo`, `top5_pct`, `maior_posicao`, `maiores_posicoes`, `tom_saldo`, `tom_taxa`, `rotulo_taxa`, `tom_rentabilidade`, `rotulo_fonte`, `leitura_do_mes` aparecem com a mesma grafia nas Tasks 2, 3 e 5. Os tipos TypeScript (Task 6) batem com o "Contrato do JSON"; `investido` é `number | null` nos dois lados.

**Risco conhecido, declarado.** O limiar de cor de "N efetivo" (< 10) e "Top 5" (> 50) ainda vive nas duas telas (view e `RaioX.tsx`). É só apresentação, está dito na Task 9 e vai para o PR como candidato da v2. O fuso `America/Cayenne` também está em dois lugares (view e `api/dashboard_payload.py`), com comentário apontando a origem.
