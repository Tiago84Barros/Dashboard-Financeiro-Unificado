# App4 web, etapa 3e: Controle Financeiro, IPCA Pessoal v2 (leitura) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Mostrar a aba "🧺 IPCA Pessoal v2" do Controle Financeiro no app web, só leitura, com os mesmos números da aba "📊 Resultados" do Streamlit.

**Architecture:** As regras que a tela calcula hoje (texto do aviso β e da explicação, IPCA oficial acumulado, escolha da cesta mais recente, compatibilidade catálogo × cesta, leitura do catálogo) vão, sem mudar de conta, para `core/ipca_pessoal_v2/painel.py` (sem Streamlit); a view importa de lá. `api/controle_financeiro_payload.py` ganha `montar_ipca_pessoal_v2` (JSON cru; estado, mensagem e tom decididos em Python). O front React formata e desenha. A cesta do dono vem de `RepositorioSnapshotsIpca.listar` (só SELECT) com `settings.OWNER_USER_ID`.

**Tech Stack:** Python 3.12, FastAPI, pytest; React 19, Vite, Tailwind v4, Recharts, vitest.

Desenho: `docs/superpowers/specs/2026-12-12-app4-web-etapa3e-controle-financeiro-ipca-pessoal-v2-design.md` (vale como parte deste plano; onde este plano o refina, o plano governa: estado extra `sem_pontos`, campo `mensagem`, KPIs como `{valor, tom}`).
Modelo a copiar: etapa 3d (`api/controle_financeiro_payload.py::montar_cartao`, `web/src/telas/controle_financeiro/Cartao.tsx`, `docs/superpowers/plans/2026-12-11-app4-web-etapa3d-controle-financeiro-cartao.md`).

## Global Constraints

- Só leitura. Nenhuma rota de escrita; `allow_methods=["GET"]` não muda. Criar/atualizar a cesta fica no Streamlit (a tela web avisa). A API **nunca** chama `salvar`/`reconciliar` do repositório, só `listar`. Os pesos da cesta **não** vão no JSON (só `base`, `valid_from`, `criada_em`, `n_subitens`).
- API e Streamlit chamam as mesmas funções de `core/`. Nenhuma regra financeira no front; JSON leva número cru (frações: `0.046` = 4,6%) e data ISO; formatar pt-BR só em `web/src/lib/format.ts`.
- Dado ausente é `null` e a tela mostra "N/D", nunca zero.
- Catálogo publicado ausente/ilegível/sem competências → `TelaIndisponivel` (503, mensagem fixa `Não foi possível carregar o IPCA Pessoal v2.`, sem detalhe). Falha ao ler a cesta (banco fora, `OWNER_USER_ID` vazio) → estado `cesta_indisponivel`, **nunca** `sem_cesta`. Erro do motor → 503.
- `MOCK_MODE` (padrão) → estado `sem_cesta` sem tocar no banco; a resposta carrega `meta` com o selo da fonte (`_meta_fonte`) e a tela mostra o `SeloFonte`.
- Repositório PÚBLICO: dados sintéticos em testes, comentários, capturas de tela e PR. Nunca cesta, pesos ou snapshot reais.
- As três abas de Configurações (Mapa do App, Documentação, Grau de Confiança) NÃO mudam: o menu oficial segue o Streamlit. O PR diz isso.
- Gêmeos: ao mover uma regra, `grep -rn` por outras cópias e ajuste ou justifique. `tests/test_controle_ipca_pessoal_view.py` importa `_acumulado_oficial` e `_inicio_vigencia` da view (`views.controle_ipca_pessoal_v2`) e deve continuar passando.
- Python: `py -3.12 -m pytest`, `py -3.12 -m ruff check <caminhos>`. Front (em `web/`): `npx tsc -b`, `npm run lint` (3 avisos conhecidos: button.tsx, Filtros.tsx, badge.tsx), `npm test`, `npm run build`. Rode `npm ci` em `web/` antes se `node_modules` não existir.
- Commits com o rodapé `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`. Trabalhar só no worktree `C:\dev\dfu-app4-web-ipca` (branch `feat/app4-web-cf-ipca-v2`); nunca mexer no checkout principal. Nunca dar push.
- Texto da tela e comentários em português do Brasil, com acentos.

---

### Task 1: Regras da aba em `core/ipca_pessoal_v2/painel.py` e a view importando delas

**Files:**
- Create: `core/ipca_pessoal_v2/painel.py`
- Modify: `views/controle_ipca_pessoal_v2.py`
- Create: `tests/test_ipca_pessoal_v2_painel.py`

**Interfaces (Produces):** `core/ipca_pessoal_v2/painel.py`, sem importar `streamlit`:

```python
AVISO_BETA: str                 # texto idêntico ao _AVISO_BETA da view (markdown com **negrito**)
EXPLICACAO_3_DEGRAUS: str       # texto idêntico ao _EXPLICACAO_3_DEGRAUS da view
CAMINHO_CATALOGO: Path          # <raiz>/data/public/ipca_catalogo.json.gz
def catalogo_publicado_estrito() -> CatalogoIpca            # levanta se faltar/ilegível
def serie_oficial(catalogo, competencias) -> list[Fraction | None]
def acumulado_oficial(catalogo, competencias) -> Fraction | None
def serie_variacoes(catalogo) -> dict[tuple[date, str], Decimal]
def catalogo_do_calculo(catalogo, snapshot) -> CatalogoIpca | None
def cesta_mais_recente(cestas) -> SnapshotPessoal | None
def cestas_do_dono_estrito(user_id: str) -> list[SnapshotPessoal]   # só SELECT; levanta se falhar
```

- [ ] **Step 1: Escrever os testes (falham)**

Crie `tests/test_ipca_pessoal_v2_painel.py`. Dados sintéticos; para montar catálogos use `parse_sidra`, `linha` e `CABECALHO` de `tests/test_ipca_pessoal_v2_catalogo.py` (leia o arquivo: `linha(mes, codigo, nome, variavel, valor)`; variável `"63"` = variação, `"66"` = peso; o nome começa com o código do SIDRA, ex.: `"1001001. Café"` é folha).

```python
"""Regras da aba IPCA Pessoal v2 compartilhadas entre a view Streamlit e a API web."""
from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from fractions import Fraction

import pytest

from core.ipca_pessoal_v2 import painel
from core.ipca_pessoal_v2.catalogo import CatalogoIpca, ItemCatalogo, parse_sidra, serializar_catalogo
from core.ipca_pessoal_v2.snapshot import SnapshotPessoal
from tests.test_ipca_pessoal_v2_catalogo import CABECALHO, linha

M1, M2, M3 = date(2026, 1, 1), date(2026, 2, 1), date(2026, 3, 1)


def _geral(mes, v):
    return ((mes, "7169"), ItemCatalogo(
        codigo="7169", nome="Indice geral", pai=None, nivel="indice_geral",
        peso_pct=Decimal("100"), variacao_pct=v, competencia=mes))


def _cat_geral(**por_mes):
    return CatalogoIpca(itens=dict(_geral(m, v) for m, v in por_mes.items()))


def _linhas_mes(mes, geral, v104, v105):
    return [
        linha(mes, cod, nome, var, val)
        for cod, nome, peso, variacao in (
            ("100", "Índice geral", "100", geral),
            ("101", "1. Grupo", "100", geral),
            ("102", "10. Subgrupo", "100", geral),
            ("103", "1001. Item", "100", geral),
            ("104", "1001001. Café", "75", v104),
            ("105", "1001002. Pão", "25", v105),
        )
        for var, val in (("63", variacao), ("66", peso))
    ]


def _catalogo(*meses_e_variacoes):
    """`meses_e_variacoes`: tuplas (mes, geral, v104, v105) em texto SIDRA ('0,35')."""
    linhas = [CABECALHO]
    for mes, geral, v104, v105 in meses_e_variacoes:
        linhas += _linhas_mes(mes, geral, v104, v105)
    return parse_sidra(linhas)


def _snapshot(catalogo, base, valid_from):
    return SnapshotPessoal(
        base=base,
        created_at=datetime(2025, 12, 31, tzinfo=timezone.utc),
        valid_from=valid_from,
        catalogo_sha256=catalogo.sha256,
        pesos={"104": 3, "105": 1},
    )


def test_textos_sao_os_da_view():
    assert painel.AVISO_BETA.startswith("⚠️ **Validação da reconstrução do IPCA por subitens pendente.**")
    assert "377 folhas SIDRA" in painel.AVISO_BETA
    assert "**Regra de ouro:**" in painel.EXPLICACAO_3_DEGRAUS
    assert "**Limitações conhecidas**" in painel.EXPLICACAO_3_DEGRAUS


def test_serie_oficial_acumula_mes_a_mes():
    cat = _cat_geral(**{})  # vazio
    assert painel.serie_oficial(cat, []) == []
    cat = CatalogoIpca(itens=dict([_geral(M1, Decimal("1")), _geral(M2, Decimal("2"))]))
    s = painel.serie_oficial(cat, [M1, M2])
    assert s == [Fraction(1, 100), Fraction(101, 100) * Fraction(102, 100) - 1]


def test_serie_oficial_mes_faltando_zera_ele_e_os_seguintes():
    cat = CatalogoIpca(itens=dict([_geral(M1, Decimal("1")), _geral(M3, Decimal("1"))]))
    assert painel.serie_oficial(cat, [M1, M2, M3]) == [Fraction(1, 100), None, None]
    sem_valor = CatalogoIpca(itens=dict([_geral(M1, None)]))
    assert painel.serie_oficial(sem_valor, [M1]) == [None]


def test_acumulado_oficial_e_o_ultimo_da_serie_em_todo_prefixo():
    cat = CatalogoIpca(itens=dict([_geral(M1, Decimal("0.5")), _geral(M2, Decimal("-0.2")), _geral(M3, Decimal("1.1"))]))
    meses = [M1, M2, M3]
    serie = painel.serie_oficial(cat, meses)
    for i in range(1, 4):
        assert painel.acumulado_oficial(cat, meses[:i]) == serie[i - 1]
    assert painel.acumulado_oficial(cat, []) is None
    assert painel.acumulado_oficial(cat, [M1, date(2026, 4, 1)]) is None


def test_serie_variacoes_so_com_valor():
    cat = CatalogoIpca(itens=dict([_geral(M1, Decimal("1")), _geral(M2, None)]))
    assert painel.serie_variacoes(cat) == {(M1, "7169"): Decimal("1")}


def test_catalogo_do_calculo_igual_estendido_e_diferente():
    base = date(2021, 12, 1)
    jan = date(2022, 1, 1)
    antigo = _catalogo((base, "0,35", "0,10", "0,20"))
    novo = _catalogo((base, "0,35", "0,10", "0,20"), (jan, "0,50", "0,30", "0,40"))
    snap = _snapshot(antigo, base, jan)
    # mesmo catálogo: devolve o próprio
    assert painel.catalogo_do_calculo(antigo, snap) is antigo
    # o IBGE publicou mês novo: o passado até a base é idêntico, atesta o SHA da cesta
    estendido = painel.catalogo_do_calculo(novo, snap)
    assert estendido is not None and estendido.sha256 == snap.catalogo_sha256
    assert estendido.itens == novo.itens
    # passado alterado: incompatível
    alterado = _catalogo((base, "9,99", "0,10", "0,20"), (jan, "0,50", "0,30", "0,40"))
    assert painel.catalogo_do_calculo(alterado, snap) is None


def test_cesta_mais_recente_desempata_por_sha():
    cat = _catalogo((date(2021, 12, 1), "0,35", "0,10", "0,20"))

    def cesta(dia, sha):
        s = _snapshot(cat, date(2021, 12, 1), date(2022, 1, 1))
        object.__setattr__(s, "created_at", datetime(2025, 12, dia, tzinfo=timezone.utc))
        object.__setattr__(s, "sha256", sha)
        return s

    velha, nova = cesta(10, "a"), cesta(20, "b")
    assert painel.cesta_mais_recente([velha, nova]) is nova
    assert painel.cesta_mais_recente([]) is None


def test_catalogo_publicado_estrito(tmp_path, monkeypatch):
    monkeypatch.setattr(painel, "CAMINHO_CATALOGO", tmp_path / "nao_existe.json.gz")
    with pytest.raises(FileNotFoundError):
        painel.catalogo_publicado_estrito()
    cat = _catalogo((date(2021, 12, 1), "0,35", "0,10", "0,20"))
    arq = tmp_path / "ipca_catalogo.json.gz"
    arq.write_bytes(serializar_catalogo(cat))
    monkeypatch.setattr(painel, "CAMINHO_CATALOGO", arq)
    assert painel.catalogo_publicado_estrito().sha256 == cat.sha256
    arq.write_bytes(b"lixo")
    with pytest.raises(Exception):
        painel.catalogo_publicado_estrito()


class _RepoSoLeitura:
    """Falso repositório: só `listar` existe. Qualquer escrita levantaria AttributeError."""

    def __init__(self, cestas):
        self._cestas = cestas
        self.listou_para = None

    def listar(self, user_id):
        self.listou_para = user_id
        return self._cestas


def test_cestas_do_dono_estrito_so_lista(monkeypatch):
    repo = _RepoSoLeitura(["cesta"])
    monkeypatch.setattr(painel, "get_engine", lambda: object())
    monkeypatch.setattr(painel, "RepositorioSnapshotsSqlAlchemy", lambda engine: "remoto")
    monkeypatch.setattr(painel, "ArmazemLocalCriptografado", lambda: "local")
    monkeypatch.setattr(painel, "RepositorioSnapshotsIpca", lambda remoto, local: repo)
    assert painel.cestas_do_dono_estrito("00000000-0000-0000-0000-000000000001") == ["cesta"]
    assert repo.listou_para == "00000000-0000-0000-0000-000000000001"


def test_cestas_do_dono_estrito_sem_chave_local_segue_so_remoto(monkeypatch):
    vistos = {}

    def armazem():
        raise RuntimeError("sem chave Fernet")

    monkeypatch.setattr(painel, "get_engine", lambda: object())
    monkeypatch.setattr(painel, "RepositorioSnapshotsSqlAlchemy", lambda engine: "remoto")
    monkeypatch.setattr(painel, "ArmazemLocalCriptografado", armazem)

    def fabrica(remoto, local):
        vistos["args"] = (remoto, local)
        return _RepoSoLeitura([])

    monkeypatch.setattr(painel, "RepositorioSnapshotsIpca", fabrica)
    assert painel.cestas_do_dono_estrito("u") == []
    assert vistos["args"] == ("remoto", None)


def test_cestas_do_dono_estrito_levanta_sem_dono_ou_sem_banco(monkeypatch):
    with pytest.raises(ValueError):
        painel.cestas_do_dono_estrito("")
    monkeypatch.setattr(painel, "get_engine", lambda: None)
    with pytest.raises(RuntimeError):
        painel.cestas_do_dono_estrito("u")
```

Observações para o implementador: (a) em `test_serie_oficial_acumula_mes_a_mes` apague a linha `cat = _cat_geral(**{})` e use `CatalogoIpca(itens={})` para o caso vazio (o helper `_cat_geral` não é usado: remova-o se ficar sem uso, o `ruff` acusa); (b) se `SnapshotPessoal` for dataclass congelada, `object.__setattr__` funciona; se `sha256` for propriedade calculada, troque `cesta()` por criar dois snapshots com `pesos` diferentes e compare o resultado pelo critério real de `max(..., key=(created_at, sha256))`; (c) se `sha256_ate(base)` do catálogo novo não bater com o do antigo, leia `core/ipca_pessoal_v2/catalogo.py::_sha_dos_itens` e ajuste só a fixture do teste, nunca o motor.

- [ ] **Step 2: Rodar e ver falhar**

Run: `py -3.12 -m pytest tests/test_ipca_pessoal_v2_painel.py -q`
Expected: FAIL (`ModuleNotFoundError: core.ipca_pessoal_v2.painel`).

- [ ] **Step 3: Criar `core/ipca_pessoal_v2/painel.py`**

Copie `AVISO_BETA` e `EXPLICACAO_3_DEGRAUS` **por recorte e cola** de `views/controle_ipca_pessoal_v2.py` (linhas 34-56, `_AVISO_BETA` e `_EXPLICACAO_3_DEGRAUS`), sem retocar uma vírgula, renomeando só tirando o `_` inicial.

```python
"""Regras da aba "IPCA Pessoal v2" compartilhadas pela tela Streamlit e pela API web.

Sem Streamlit. A tela (``views/controle_ipca_pessoal_v2.py``) e a API
(``api/controle_financeiro_payload.py``) chamam estas mesmas funções, para que o
número seja um só nos dois lados. A leitura da cesta aqui é só SELECT: nunca
``salvar`` nem ``reconciliar``.
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import Iterable, Sequence

from core.database import get_engine
from core.ipca_pessoal_v2.catalogo import CatalogoIpca, desserializar_catalogo
from core.ipca_pessoal_v2.repositorio import (
    ArmazemLocalCriptografado,
    RepositorioSnapshotsIpca,
    RepositorioSnapshotsSqlAlchemy,
)
from core.ipca_pessoal_v2.snapshot import SnapshotPessoal

AVISO_BETA = (...)            # recortado da view, idêntico
EXPLICACAO_3_DEGRAUS = """...."""  # recortado da view, idêntico

CAMINHO_CATALOGO = Path(__file__).resolve().parents[2] / "data" / "public" / "ipca_catalogo.json.gz"


def catalogo_publicado_estrito() -> CatalogoIpca:
    """Catálogo publicado em ``data/public``. Falta de arquivo ou arquivo ilegível levanta erro."""
    return desserializar_catalogo(CAMINHO_CATALOGO.read_bytes())


def serie_oficial(catalogo: CatalogoIpca, competencias: Iterable[date]) -> list[Fraction | None]:
    """IPCA oficial acumulado até cada mês de ``competencias`` (índice geral do catálogo).

    Mês sem índice geral ou sem variação zera o acumulado dali em diante (``None``),
    como a regra antiga: o acumulado de uma janela com buraco não existe.
    """
    gerais: dict[date, object] = {}
    for (comp, _cod), item in catalogo.itens.items():
        if item.nivel == "indice_geral":
            gerais.setdefault(comp, item)
    nivel: Fraction | None = Fraction(1)
    saida: list[Fraction | None] = []
    for comp in competencias:
        geral = gerais.get(comp)
        if nivel is None or geral is None or geral.variacao_pct is None:
            nivel = None
        else:
            nivel = nivel * (1 + Fraction(geral.variacao_pct) / 100)
        saida.append(None if nivel is None else nivel - 1)
    return saida


def acumulado_oficial(catalogo: CatalogoIpca, competencias: Sequence[date]) -> Fraction | None:
    """IPCA oficial acumulado nos mesmos meses da cesta; ``None`` se faltar algum mês ou a lista for vazia."""
    serie = serie_oficial(catalogo, competencias)
    return serie[-1] if serie else None


def serie_variacoes(catalogo: CatalogoIpca) -> dict[tuple[date, str], Decimal]:
    """Variações oficiais do IBGE publicadas no próprio catálogo (só as que têm valor)."""
    return {chave: item.variacao_pct for chave, item in catalogo.itens.items() if item.variacao_pct is not None}


def catalogo_do_calculo(catalogo: CatalogoIpca, snapshot: SnapshotPessoal) -> CatalogoIpca | None:
    """Catálogo contra o qual a cesta pode ser calculada, ou ``None`` se ela refere outro catálogo.

    Se o IBGE publicou meses novos, o SHA do arquivo muda, mas o passado até a base da cesta
    continua idêntico: então vale o catálogo atual atestando o SHA da cesta.
    """
    calculo = catalogo
    if snapshot.catalogo_sha256 != catalogo.sha256 and catalogo.sha256_ate(snapshot.base) == snapshot.catalogo_sha256:
        calculo = catalogo.com_sha(snapshot.catalogo_sha256)
    return calculo if snapshot.catalogo_sha256 == calculo.sha256 else None


def cesta_mais_recente(cestas: Sequence[SnapshotPessoal]) -> SnapshotPessoal | None:
    """A última cesta guardada (desempate pelo SHA)."""
    return max(cestas, key=lambda c: (c.created_at, c.sha256)) if cestas else None


def cestas_do_dono_estrito(user_id: str) -> list[SnapshotPessoal]:
    """Cestas guardadas do dono. SÓ SELECT. Dono vazio, banco fora ou falha de leitura levantam erro
    (nunca devolvem lista vazia: "sem cesta" e "não consegui ler" são coisas diferentes)."""
    if not user_id:
        raise ValueError("Dono da cesta não configurado.")
    engine = get_engine()
    if engine is None:
        raise RuntimeError("Banco indisponível.")
    try:
        local = ArmazemLocalCriptografado()
    except RuntimeError:
        local = None  # chave Fernet ausente: só o remoto
    return RepositorioSnapshotsIpca(RepositorioSnapshotsSqlAlchemy(engine), local).listar(user_id)
```

(`gerais: dict[date, object]` pode ser tipado como `dict[date, ItemCatalogo]` importando `ItemCatalogo`.)

- [ ] **Step 4: Rodar e ver passar**

Run: `py -3.12 -m pytest tests/test_ipca_pessoal_v2_painel.py -q`
Expected: PASS.

- [ ] **Step 5: A view passa a importar de `painel` (corpo e nomes antigos preservados)**

Em `views/controle_ipca_pessoal_v2.py`:

1. Apague as definições `_AVISO_BETA`, `_EXPLICACAO_3_DEGRAUS`, `_acumulado_oficial` e o corpo de `_carregar_catalogo_publicado`, e importe:

```python
from core.ipca_pessoal_v2.painel import (
    AVISO_BETA as _AVISO_BETA,
    EXPLICACAO_3_DEGRAUS as _EXPLICACAO_3_DEGRAUS,
    acumulado_oficial as _acumulado_oficial,
    catalogo_do_calculo,
    catalogo_publicado_estrito,
    cesta_mais_recente,
    serie_variacoes,
)
```

2. `_carregar_catalogo_publicado()` fica como invólucro tolerante da função estrita:

```python
def _carregar_catalogo_publicado() -> CatalogoIpca | None:
    """Lê o catálogo publicado; ausente ou ilegível vira ``None`` (a tela mostra o erro)."""
    try:
        return catalogo_publicado_estrito()
    except Exception:
        return None
```

3. `_cesta_salva` usa `cesta_mais_recente(cestas)` no lugar do `max(...)`.
4. Em `render_ipca_pessoal_v2`, o bloco que decide `catalogo_calculo` e monta `serie_variacoes` passa a usar as funções:

```python
catalogo_calculo = catalogo_do_calculo(catalogo, snapshot)
if catalogo_calculo is None:
    st.error("Snapshot refere catálogo diferente. Crie uma nova cesta.")
else:
    serie_var = serie_variacoes(catalogo)
    ...  # o resto igual, passando serie_variacoes=serie_var
```

Não mude nenhum texto nem a ordem das mensagens. Remova imports que ficarem sem uso (`desserializar_catalogo`, `Path` se havia, etc.).

- [ ] **Step 6: Gêmeos e regressão**

Run: `grep -rn "_acumulado_oficial\|acumulado_oficial\|ipca_catalogo.json.gz\|_EXPLICACAO_3_DEGRAUS\|sha256_ate" --include=*.py . | grep -v "^./.superpowers\|^./tests/test_ipca_pessoal_v2_painel.py"`
Cada ocorrência fora de `painel.py` e da view tem de ser explicada (ou unificada). Anote no relatório.

Run: `py -3.12 -m pytest tests/test_ipca_pessoal_v2_painel.py tests/test_controle_ipca_pessoal_view.py tests/test_ipca_pessoal_v2_catalogo.py tests/test_ipca_pessoal_v2_motor.py -q` e `py -3.12 -m ruff check core views tests/test_ipca_pessoal_v2_painel.py`
Expected: tudo PASS, ruff limpo.

- [ ] **Step 7: Commit**

```bash
git add core/ipca_pessoal_v2/painel.py views/controle_ipca_pessoal_v2.py tests/test_ipca_pessoal_v2_painel.py
git commit -m "IPCA Pessoal v2 web: regras da aba em core/ (painel), view importa de la

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

---

### Task 2: API: `montar_ipca_pessoal_v2`, rota e seção disponível

**Files:**
- Modify: `api/controle_financeiro_payload.py`
- Modify: `api/telas/controle_financeiro.py`
- Create: `tests/test_api_controle_financeiro_ipca_payload.py`
- Create: `tests/test_api_controle_financeiro_ipca_http.py`
- Modify: testes existentes que afirmam `ipca_pessoal_v2` indisponível (`grep -rn "ipca_pessoal_v2\|\[True\] \* 4" tests`; ao menos `tests/test_api_controle_financeiro_cartao_http.py:124` e `tests/test_api_controle_financeiro_analises_payload.py:392`)

**Interfaces:**
- Consumes (Task 1): `painel.AVISO_BETA`, `EXPLICACAO_3_DEGRAUS`, `catalogo_publicado_estrito`, `serie_oficial`, `serie_variacoes`, `catalogo_do_calculo`, `cesta_mais_recente`, `cestas_do_dono_estrito`; `PREREGISTRO_IDENTIDADE` e `calcular_laspeyres` de `core.ipca_pessoal_v2`.
- Produces: `montar_ipca_pessoal_v2() -> dict` (sem parâmetros) e `GET /api/controle-financeiro/ipca-pessoal-v2`. Contrato:

```jsonc
{
  "meta": {"fonte_rotulo": "...", "fonte_tom": "..."},          // _meta_fonte("mock"|"real")
  "estado": "ok" | "sem_cesta" | "cesta_indisponivel" | "aguardando_ibge" | "catalogo_diferente" | "sem_pontos",
  "mensagem": {"texto": "...", "tom": "info"|"alerta"} | null,   // null só em "ok"
  "aviso_beta": "...", "explicacao": "...",                       // markdown simples, textos de painel.py
  "preregistro": {...},                                           // dict(PREREGISTRO_IDENTIDADE)
  "ultimo_ibge": "2026-10-01",                                    // última competência do catálogo
  "cesta": {"base": "2021-12-01", "valid_from": "2026-01-01", "criada_em": "2025-12-31T00:00:00+00:00", "n_subitens": 2} | null,
  "janela": {"inicio": "2021-12-01", "fim": "2026-03-01"} | null, // só em "ok": base e valid_to (ou último ponto)
  "kpis": {"pessoal": {"valor": 0.046|null, "tom": "info"}, "oficial": {...}, "diferenca": {"valor": ..., "tom": "alerta"|"positivo"|"info"}} | null,
  "serie": [{"competencia": "2026-01-01", "pessoal": 0.01|null, "oficial": 0.012|null}],
  "avisos": []
}
```

Frações em ponto flutuante (`float(Fraction)`). `diferenca.tom`: `alerta` se `valor > 0` (a cesta pessoal corre acima do IPCA oficial), `positivo` se `<= 0`, `info` se `null`.

- [ ] **Step 1: Escrever os testes do montador (falham)**

Crie `tests/test_api_controle_financeiro_ipca_payload.py`. Reaproveite os helpers sintéticos de `tests/test_ipca_pessoal_v2_painel.py` (`_catalogo`, `_snapshot`; importe-os de lá). Monte um catálogo com dezembro/2021 (base) + janeiro e fevereiro/2022; cesta com `base=2021-12-01`, `valid_from=2022-01-01`. Monkeypatche no módulo `api.controle_financeiro_payload` (`cf`): `catalogo_publicado_estrito`, `cestas_do_dono_estrito`, `cf.settings.MOCK_MODE` (`monkeypatch.setattr(cf.settings, "MOCK_MODE", False)`, como em `tests/test_api_controle_financeiro_cartao_payload.py`).

Casos (um teste cada):

1. `ok`: `estado == "ok"`, `mensagem is None`, `janela == {"inicio": "2021-12-01", "fim": "2022-02-01"}`, `len(serie) == 2`, `cesta == {"base": "2021-12-01", "valid_from": "2022-01-01", "criada_em": <iso>, "n_subitens": 2}`, sem a chave `pesos` em lugar nenhum (`"pesos" not in json.dumps(r)`).
2. **Equivalência com o núcleo:** calcule `esperado = calcular_laspeyres(catalogo_calculo, snapshot, serie_variacoes(catalogo), fim)` e `oficial = painel.acumulado_oficial(catalogo, [p.competencia for p in esperado.pontos])`; confira `r["serie"][i]["pessoal"] == pytest.approx(float(esperado.pontos[i].acumulado))`, `r["kpis"]["pessoal"]["valor"] == approx(float(esperado.pontos[-1].acumulado))`, `r["kpis"]["oficial"]["valor"] == approx(float(oficial))`, `r["kpis"]["diferenca"]["valor"] == approx(float(esperado.pontos[-1].acumulado - oficial))` e `r["serie"][-1]["oficial"] == approx(float(oficial))`.
3. Oficial à mão: com índice geral 1,0% em jan e 2,0% em fev, `kpis.oficial.valor == approx(0.0302)`.
4. Tom da diferença: pessoal > oficial → `alerta`; pessoal <= oficial → `positivo` (ajuste as variações do catálogo sintético ou use `monkeypatch` em `cf.calcular_laspeyres` devolvendo um `ResultadoLaspeyres` falso com `PontoLaspeyres` conhecidos se for mais simples).
5. `MOCK_MODE=True` → `estado == "sem_cesta"`, `meta` com o rótulo de demonstração, e `cestas_do_dono_estrito` **não é chamado** (espião que falha se chamado).
6. `cestas_do_dono_estrito` levanta → `estado == "cesta_indisponivel"`, `mensagem.tom == "alerta"`, `cesta is None`, `kpis is None`. E uma lista vazia → `sem_cesta` (os dois estados não se confundem).
7. Catálogo da cesta diferente (passado alterado) → `catalogo_diferente`, `cesta` preenchida, `kpis is None`.
8. Catálogo só até a base, cesta com `valid_from` posterior → `aguardando_ibge`, mensagem com `01/2022` e `12/2021` (valid_from e último mês do IBGE, formato `MM/AAAA`).
9. `calcular_laspeyres` levantando → `TelaIndisponivel` (mensagem fixa, sem o detalhe); resultado sem pontos → `sem_pontos` (monkeypatch em `cf.calcular_laspeyres`).
10. Catálogo ausente (`catalogo_publicado_estrito` levanta `FileNotFoundError`) → `TelaIndisponivel`; catálogo sem competências → `TelaIndisponivel`.
11. Os textos: `r["aviso_beta"] == painel.AVISO_BETA`, `r["explicacao"] == painel.EXPLICACAO_3_DEGRAUS`, `r["preregistro"]["mes_base"] == "2021-12"`, `r["ultimo_ibge"]` é a última competência.
12. A resposta é serializável (`json.dumps(r)` sem erro).

- [ ] **Step 2: Rodar e ver falhar**

Run: `py -3.12 -m pytest tests/test_api_controle_financeiro_ipca_payload.py -q`
Expected: FAIL (`montar_ipca_pessoal_v2` não existe).

- [ ] **Step 3: Implementar em `api/controle_financeiro_payload.py`**

Importes novos (junto dos existentes): `from core.ipca_pessoal_v2 import PREREGISTRO_IDENTIDADE, calcular_laspeyres` e `from core.ipca_pessoal_v2.painel import (AVISO_BETA, EXPLICACAO_3_DEGRAUS, catalogo_do_calculo, catalogo_publicado_estrito, cesta_mais_recente, cestas_do_dono_estrito, serie_oficial, serie_variacoes)`.

Em `SECOES`, troque a última entrada para `("ipca_pessoal_v2", "🧺 IPCA Pessoal v2", True)` e atualize o comentário acima (agora só "A pagar e receber" e o "IPCA Pessoal" v1 ficam de fora; Cartão e IPCA v2 existem).

Ao final do módulo (seção nova, no estilo das demais):

```python
# ─────────────────────────────────────────────────────────────────────────────
# /ipca-pessoal-v2
# ─────────────────────────────────────────────────────────────────────────────

IPCA_V2_INDISPONIVEL = "Não foi possível carregar o IPCA Pessoal v2."
MSG_IPCA_SEM_CESTA = (
    "Nenhuma cesta criada ainda. Crie a sua na aba 'Criar/Atualizar cesta' do IPCA Pessoal v2, no Streamlit."
)
MSG_IPCA_CESTA_INDISPONIVEL = "Não foi possível consultar a sua cesta salva agora. Tente de novo em instantes."
MSG_IPCA_CATALOGO_DIFERENTE = "Snapshot refere catálogo diferente. Crie uma nova cesta."
MSG_IPCA_SEM_PONTOS = "Nenhum ponto calculado."


def _frac(x: Any) -> float | None:
    return None if x is None else float(x)


def _tom_diferenca(valor: float | None) -> str:
    if valor is None:
        return "info"
    return "alerta" if valor > 0 else "positivo"


def montar_ipca_pessoal_v2() -> dict:
    """Aba IPCA Pessoal v2, só leitura: a cesta mais recente do dono contra o IPCA oficial.

    As contas são as de ``core.ipca_pessoal_v2`` (as mesmas da tela Streamlit). Falha do
    catálogo ou do motor vira ``TelaIndisponivel``; falha ao ler a cesta vira o estado
    ``cesta_indisponivel``, nunca "sem cesta".
    """
    try:
        catalogo = catalogo_publicado_estrito()
        competencias = catalogo.competencias()
    except Exception as exc:  # noqa: BLE001 - a mensagem ao usuário não leva o detalhe
        _log.warning("IPCA Pessoal v2: catálogo publicado indisponível", exc_info=True)
        raise TelaIndisponivel(IPCA_V2_INDISPONIVEL) from exc
    if not competencias:
        _log.warning("IPCA Pessoal v2: catálogo sem competências")
        raise TelaIndisponivel(IPCA_V2_INDISPONIVEL)
    fim = max(competencias)

    resposta: dict[str, Any] = {
        "meta": _meta_fonte("mock" if settings.MOCK_MODE else "real"),
        "estado": "sem_cesta",
        "mensagem": None,
        "aviso_beta": AVISO_BETA,
        "explicacao": EXPLICACAO_3_DEGRAUS,
        "preregistro": dict(PREREGISTRO_IDENTIDADE),
        "ultimo_ibge": _iso(fim),
        "cesta": None,
        "janela": None,
        "kpis": None,
        "serie": [],
        "avisos": [],
    }

    def encerra(estado: str, texto: str, tom: str) -> dict:
        resposta["estado"] = estado
        resposta["mensagem"] = {"texto": texto, "tom": tom}
        return resposta

    if settings.MOCK_MODE:
        return encerra("sem_cesta", MSG_IPCA_SEM_CESTA, "info")
    try:
        cesta = cesta_mais_recente(cestas_do_dono_estrito(settings.OWNER_USER_ID))
    except Exception:  # noqa: BLE001
        _log.warning("IPCA Pessoal v2: não foi possível ler a cesta do dono", exc_info=True)
        return encerra("cesta_indisponivel", MSG_IPCA_CESTA_INDISPONIVEL, "alerta")
    if cesta is None:
        return encerra("sem_cesta", MSG_IPCA_SEM_CESTA, "info")

    resposta["cesta"] = {
        "base": _iso(cesta.base),
        "valid_from": _iso(cesta.valid_from),
        "criada_em": cesta.created_at.isoformat(),
        "n_subitens": len(cesta.pesos),
    }
    catalogo_calculo = catalogo_do_calculo(catalogo, cesta)
    if catalogo_calculo is None:
        return encerra("catalogo_diferente", MSG_IPCA_CATALOGO_DIFERENTE, "alerta")
    if fim < cesta.valid_from:
        return encerra(
            "aguardando_ibge",
            f"Cesta criada. Ela vale a partir de {cesta.valid_from:%m/%Y}; o último mês publicado pelo IBGE "
            f"é {fim:%m/%Y}. O resultado aparece quando o IBGE publicar esse mês.",
            "info",
        )
    try:
        resultado = calcular_laspeyres(
            catalogo=catalogo_calculo, snapshot=cesta, serie_variacoes=serie_variacoes(catalogo), fim=fim)
    except Exception as exc:  # noqa: BLE001
        _log.warning("IPCA Pessoal v2: erro no cálculo", exc_info=True)
        raise TelaIndisponivel(IPCA_V2_INDISPONIVEL) from exc
    if not resultado.pontos:
        return encerra("sem_pontos", MSG_IPCA_SEM_PONTOS, "alerta")

    meses = [p.competencia for p in resultado.pontos]
    oficiais = serie_oficial(catalogo, meses)  # catálogo inteiro, como a tela
    ultimo = resultado.pontos[-1]
    pessoal = _frac(ultimo.acumulado)
    oficial = _frac(oficiais[-1])
    diferenca = (
        _frac(ultimo.acumulado - oficiais[-1])
        if ultimo.acumulado is not None and oficiais[-1] is not None else None
    )
    resposta["estado"] = "ok"
    resposta["janela"] = {"inicio": _iso(resultado.base), "fim": _iso(resultado.valid_to or meses[-1])}
    resposta["kpis"] = {
        "pessoal": {"valor": pessoal, "tom": "info"},
        "oficial": {"valor": oficial, "tom": "info"},
        "diferenca": {"valor": diferenca, "tom": _tom_diferenca(diferenca)},
    }
    resposta["serie"] = [
        {"competencia": _iso(p.competencia), "pessoal": _frac(p.acumulado), "oficial": _frac(o)}
        for p, o in zip(resultado.pontos, oficiais)
    ]
    return resposta
```

- [ ] **Step 4: Rodar o montador**

Run: `py -3.12 -m pytest tests/test_api_controle_financeiro_ipca_payload.py -q`
Expected: PASS. Se o caso de equivalência divergir, o defeito é do montador, não do teste.

- [ ] **Step 5: Testes da rota (falham) e rota**

Crie `tests/test_api_controle_financeiro_ipca_http.py` espelhando `tests/test_api_controle_financeiro_cartao_http.py` (mesmos `importorskip`, `TestClient(main.app, base_url="http://127.0.0.1")`):

- espião em `tela.montar_ipca_pessoal_v2` devolvendo `{"rota": "montar_ipca_pessoal_v2", "avisos": []}`; `GET /api/controle-financeiro/ipca-pessoal-v2` → 200 e chamada sem argumentos;
- `TelaIndisponivel("Não foi possível carregar o IPCA Pessoal v2.")` → 503 com `{"detail": <a mensagem>}`;
- `post/put/delete/patch` → 405;
- erro inesperado (`RuntimeError("senha=segredo")`) → 500 sem `segredo` no corpo;
- `/base` marca `ipca_pessoal_v2` como `True` (monkeypatch `cf.get_cashflow_mensal_estrito` → `[]`, como no teste do Cartão);
- ponta a ponta serializa em JSON: monkeypatch de `cf.catalogo_publicado_estrito`, `cf.cestas_do_dono_estrito`, `cf.settings.MOCK_MODE=False` com os dados sintéticos da Task 1 e `cliente.get(...).json()["estado"] == "ok"`.

Em `api/telas/controle_financeiro.py`: importe `montar_ipca_pessoal_v2`, atualize o docstring do módulo (abas Dashboard, Análises, Tabelas, Cartão e IPCA Pessoal v2) e acrescente:

```python
@router.get("/controle-financeiro/ipca-pessoal-v2")
def ipca_pessoal_v2() -> dict:
    return montar_ipca_pessoal_v2()
```

- [ ] **Step 6: Atualizar os testes que afirmavam a seção indisponível**

`tests/test_api_controle_financeiro_cartao_http.py`: `assert secoes["ipca_pessoal_v2"] is False` → `is True` (e ajuste o nome/comentário se disser "só o Cartão"). `tests/test_api_controle_financeiro_analises_payload.py::test_base_marca_analises_como_disponivel`: `[True] * 4 + [False]` → `[True] * 5`. Rode `grep -rn "disponivel" tests/test_api_controle_financeiro*.py` e corrija qualquer outro que dependa da contagem.

- [ ] **Step 7: Verificação da tarefa**

Run: `py -3.12 -m pytest tests/test_api_controle_financeiro_ipca_payload.py tests/test_api_controle_financeiro_ipca_http.py tests/test_api_controle_financeiro_cartao_http.py tests/test_api_controle_financeiro_analises_payload.py tests/test_api_controle_financeiro_payload.py -q` e `py -3.12 -m ruff check api tests/test_api_controle_financeiro_ipca_payload.py tests/test_api_controle_financeiro_ipca_http.py`
Expected: PASS, ruff limpo.

- [ ] **Step 8: Commit**

```bash
git add api tests
git commit -m "IPCA Pessoal v2 web: rota e montador da API, secao disponivel

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

---

### Task 3: Front: aba IPCA Pessoal v2

**Files:**
- Modify: `web/src/lib/format.ts` (acrescentar `mesAno`, `pontosPercentuais`) e `web/src/lib/format.test.ts` (testes)
- Create: `web/src/kit/TextoSimples.tsx`, `web/src/kit/TextoSimples.test.tsx`
- Modify: `web/src/telas/controle_financeiro/tipos.ts`, `api.ts`, `Tela.tsx`
- Create: `web/src/telas/controle_financeiro/IpcaPessoalV2.tsx`, `IpcaPessoalV2.test.tsx`
- Modify: `web/src/test/controle_financeiro.ts` (fixtures sintéticas `ipcaOkSintetica`, `ipcaSemCestaSintetica`; `baseFixture.secoes` com `ipca_pessoal_v2` disponível)
- Modify: testes que afirmam "Esta seção ainda está no Streamlit." para o IPCA (`grep -rn "ainda está no Streamlit" web/src`)

**Interfaces:**
- Consumes (Task 2): o contrato JSON de `GET /api/controle-financeiro/ipca-pessoal-v2`.
- Produces: `IpcaPessoalV2` (componente sem props), `buscarIpcaPessoalV2()`, tipos `IpcaPessoalV2` / `EstadoIpcaV2` em `tipos.ts`, `mesAno(iso)`, `pontosPercentuais(v)`, `TextoSimples({ texto })`.

- [ ] **Step 1: Formatadores e `TextoSimples` (testes primeiro)**

Em `web/src/lib/format.ts`, no estilo das funções vizinhas (`ND`, `valido`):

```ts
/** Data ISO (AAAA-MM-DD) como MM/AAAA. */
export function mesAno(iso: string | null | undefined): string {
  if (!iso) return ND
  const [ano, mes] = iso.split("-")
  return `${mes}/${ano}`
}

/** Fração (0,012 = 1,2%) como diferença em pontos percentuais: "+1,20 p.p.". */
export function pontosPercentuais(v: number | null | undefined): string {
  if (!valido(v)) return ND
  return `${new Intl.NumberFormat("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 2, signDisplay: "always" }).format(v * 100)} p.p.`
}
```

Testes em `format.test.ts`: `mesAno("2026-03-01") === "03/2026"`, `mesAno(null) === "N/D"`; `pontosPercentuais(0.012)` → `"+1,20 p.p."` (cuidado: o separador pode ser espaço comum ou NBSP em outros formatadores, mas aqui só há `p.p.` literal), `pontosPercentuais(-0.0034)` → `"-0,34 p.p."` (ou `"−0,34 p.p."` se o ICU emitir o sinal de menos U+2212: confira a saída real no teste e fixe o que o Node/ICU do projeto produz; documente no teste), `pontosPercentuais(null) === "N/D"`.

`web/src/kit/TextoSimples.tsx` (nunca usa `dangerouslySetInnerHTML`):

```tsx
import { Fragment } from "react"

type Bloco = { tipo: "p"; texto: string } | { tipo: "ol" | "ul"; itens: string[] }

/** Quebra o texto do servidor em parágrafos e listas ("1. " e "- "). Linhas em branco separam. */
export function blocosDoTexto(texto: string): Bloco[] {
  const blocos: Bloco[] = []
  for (const bruta of texto.split("\n")) {
    const linha = bruta.trim()
    if (!linha) continue
    const ol = /^\d+\.\s+(.*)$/.exec(linha)
    const ul = /^-\s+(.*)$/.exec(linha)
    const ultimo = blocos[blocos.length - 1]
    if (ol || ul) {
      const tipo = ol ? "ol" : "ul"
      const item = (ol ?? ul)![1]
      if (ultimo && ultimo.tipo === tipo) ultimo.itens.push(item)
      else blocos.push({ tipo, itens: [item] })
    } else {
      blocos.push({ tipo: "p", texto: linha })
    }
  }
  return blocos
}

function Inline({ texto }: { texto: string }) {
  return (
    <>
      {texto.split(/(\*\*[^*]+\*\*|\*[^*]+\*)/g).map((p, i) => {
        if (p.length > 4 && p.startsWith("**") && p.endsWith("**")) return <strong key={i}>{p.slice(2, -2)}</strong>
        if (p.length > 2 && p.startsWith("*") && p.endsWith("*")) return <em key={i}>{p.slice(1, -1)}</em>
        return <Fragment key={i}>{p}</Fragment>
      })}
    </>
  )
}

/** Texto simples (negrito, itálico, listas) como elementos React. Nunca injeta HTML. */
export function TextoSimples({ texto }: { texto: string }) {
  return (
    <div className="space-y-2 text-sm">
      {blocosDoTexto(texto).map((b, i) => {
        if (b.tipo === "p") return <p key={i}><Inline texto={b.texto} /></p>
        const Lista = b.tipo === "ol" ? "ol" : "ul"
        return (
          <Lista key={i} className={b.tipo === "ol" ? "list-decimal pl-5" : "list-disc pl-5"}>
            {b.itens.map((t, j) => <li key={j}><Inline texto={t} /></li>)}
          </Lista>
        )
      })}
    </div>
  )
}
```

`TextoSimples.test.tsx`: renderiza `"**Título**\n\n1. **A** — um\n2. B com *ênfase*\n\n- x\n- y"` e confere: `<strong>` com "Título", `ol` com 2 `li`, `em` com "ênfase", `ul` com 2 `li`; e que `"<b>não</b>"` aparece como texto literal (sem elemento `b`).

Run: `cd web && npx vitest run src/lib/format.test.ts src/kit/TextoSimples.test.tsx` → PASS.

- [ ] **Step 2: Tipos, cliente e fixtures**

`tipos.ts` (reaproveite o tipo de `meta` que `Cartao` já usa e `Tom` de `@/types`):

```ts
export type EstadoIpcaV2 = "ok" | "sem_cesta" | "cesta_indisponivel" | "aguardando_ibge" | "catalogo_diferente" | "sem_pontos"

export interface IpcaKpi { valor: number | null; tom: Tom }

export interface IpcaPessoalV2 {
  meta: Cartao["meta"]
  estado: EstadoIpcaV2
  mensagem: { texto: string; tom: Tom } | null
  aviso_beta: string
  explicacao: string
  preregistro: Record<string, unknown>
  ultimo_ibge: string
  cesta: { base: string; valid_from: string; criada_em: string; n_subitens: number } | null
  janela: { inicio: string; fim: string } | null
  kpis: { pessoal: IpcaKpi; oficial: IpcaKpi; diferenca: IpcaKpi } | null
  serie: { competencia: string; pessoal: number | null; oficial: number | null }[]
  avisos: string[]
}
```

`api.ts`: `export const buscarIpcaPessoalV2 = () => buscarJson<IpcaPessoalV2>(`${RAIZ}/ipca-pessoal-v2`)` (importe o tipo).

`web/src/test/controle_financeiro.ts`: marque `ipca_pessoal_v2` como `disponivel: true` em `baseFixture.secoes` e exporte fixtures **sintéticas**:

```ts
const preregistro = { mes_base: "2021-12", area: "Brasil", convencoes_candidatas: ["peso_mes_t", "peso_mes_t_1", "deriva"],
  janela_calibracao: ["2022-01", "2022-12"], janela_teste: ["2023-01", "2024-12"], tolerancia_pp: "0.01" }

export const ipcaOkSintetica: IpcaPessoalV2 = {
  meta: { fonte_rotulo: "Dados de demonstração", fonte_tom: "alerta" },
  estado: "ok", mensagem: null,
  aviso_beta: "⚠️ **Validação pendente.** Texto de teste do aviso.",
  explicacao: "**Como os números são calculados**\n\n1. **IPCA oficial** — índice geral.\n2. **Sua cesta** — pesos pessoais.\n\n**Limitações conhecidas**\n- **Viés** — tende a superestimar.",
  preregistro, ultimo_ibge: "2022-02-01",
  cesta: { base: "2021-12-01", valid_from: "2022-01-01", criada_em: "2021-12-31T00:00:00+00:00", n_subitens: 2 },
  janela: { inicio: "2021-12-01", fim: "2022-02-01" },
  kpis: { pessoal: { valor: 0.0462, tom: "info" }, oficial: { valor: 0.0302, tom: "info" }, diferenca: { valor: 0.016, tom: "alerta" } },
  serie: [{ competencia: "2022-01-01", pessoal: 0.02, oficial: 0.01 }, { competencia: "2022-02-01", pessoal: 0.0462, oficial: 0.0302 }],
  avisos: [],
}

export const ipcaSemCestaSintetica: IpcaPessoalV2 = {
  ...ipcaOkSintetica, estado: "sem_cesta", cesta: null, janela: null, kpis: null, serie: [],
  mensagem: { texto: "Nenhuma cesta criada ainda. Crie a sua na aba 'Criar/Atualizar cesta' do IPCA Pessoal v2, no Streamlit.", tom: "info" },
}
```

(Se `Cartao["meta"]` não for o nome real do tipo do selo, use o tipo de `meta` que `tipos.ts` já define.)

- [ ] **Step 3: Testes do componente (falham)**

`IpcaPessoalV2.test.tsx`, no estilo de `Cartao.test.tsx` (`mockarApi({ "ipca-pessoal-v2": dados })` — a chave é o último trecho do caminho; mock de `recharts` com `comContainerFixo`; `afterEach(() => vi.unstubAllGlobals())`). Casos:

1. `ok`: título "IPCA Pessoal v2" (heading), legenda "A inflação da sua cesta declarada de subitens, medida pelo método Laspeyres puro com variações oficiais do IBGE.", selo "Dados de demonstração", aviso β com `<strong>` "Validação pendente.", três KPIs com `4,62%`, `3,02%`, `+1,60 p.p.` (a tela nunca recalcula: o valor vem de `kpis`), texto "Janela: 12/2021 a 02/2022.", gráfico com `role="img"` e rótulo contendo "IPCA".
2. KPI com `valor: null` mostra "N/D" (nunca "0,00%").
3. `sem_cesta`: mostra a `mensagem.texto`, **não** mostra KPIs nem gráfico, ainda mostra o aviso β e o selo.
4. `cesta_indisponivel`, `aguardando_ibge`, `catalogo_diferente`, `sem_pontos`: cada um mostra seu `mensagem.texto` (use `{...ipcaSemCestaSintetica, estado, mensagem: {...}}`), e `alerta` usa `role="alert"` enquanto `info` usa `role="status"`.
5. "Limitações e metodologia completa" é um `<details>` fechado; ao abrir (`fireEvent.click` no `summary`), a lista da explicação aparece (item "IPCA oficial" em negrito). "Pré-registro da validação de identidade" idem, com `"mes_base": "2021-12"` no texto.
6. Aviso fixo: "Criar ou atualizar a cesta continua no Streamlit."
7. Erro da API (404 do `mockarApi` para rota sem corpo) → "Não foi possível carregar" + botão "Tentar de novo".
8. Avisos da API (`avisos: ["x"]`) aparecem via `Avisos`.

Run: `cd web && npx vitest run src/telas/controle_financeiro/IpcaPessoalV2.test.tsx` → FAIL (componente não existe).

- [ ] **Step 4: Implementar `IpcaPessoalV2.tsx` e ligar em `Tela.tsx`**

```tsx
import { Avisos } from "@/kit/Avisos"
import { CarregaDados } from "@/kit/CarregaDados"
import { GraficoLinha } from "@/kit/GraficoLinha"
import { KpiCard } from "@/kit/KpiCard"
import { Secao } from "@/kit/Secao"
import { SeloFonte } from "@/kit/SeloFonte"
import { TextoSimples } from "@/kit/TextoSimples"
import { mesAno, percentualDeFracao, pontosPercentuais } from "@/lib/format"
import { buscarIpcaPessoalV2 } from "./api"
import type { IpcaPessoalV2 as Dados } from "./tipos"

const mudo = { color: "var(--texto-suave)" } as const

function Mensagem({ m }: { m: NonNullable<Dados["mensagem"]> }) {
  const alerta = m.tom === "alerta" || m.tom === "negativo"
  return (
    <p role={alerta ? "alert" : "status"} className="mt-4 rounded-md border px-3 py-2 text-sm"
       style={{ borderColor: "var(--borda)", background: "var(--cartao)" }}>{m.texto}</p>
  )
}

function Resultado({ d, k }: { d: Dados; k: NonNullable<Dados["kpis"]> }) {
  const dados = d.serie.map((p) => ({ mes: mesAno(p.competencia), pessoal: p.pessoal, oficial: p.oficial }))
  return (
    <>
      <div role="group" aria-label="Indicadores do IPCA" className="mt-4 grid gap-4 sm:grid-cols-3">
        <KpiCard id="ipca-pessoal" titulo="IPCA Pessoal (acumulado)" valor={percentualDeFracao(k.pessoal.valor, 2)} tom={k.pessoal.tom} />
        <KpiCard id="ipca-oficial" titulo="IPCA Oficial (acumulado)" valor={percentualDeFracao(k.oficial.valor, 2)} tom={k.oficial.tom} />
        <KpiCard id="ipca-diferenca" titulo="Diferença" valor={pontosPercentuais(k.diferenca.valor)} tom={k.diferenca.tom} />
      </div>
      {d.janela && <p className="mt-2 text-xs" style={mudo}>Janela: {mesAno(d.janela.inicio)} a {mesAno(d.janela.fim)}.</p>}
      <Secao titulo="Série mensal" subtitulo="Acumulado desde o mês-base: sua cesta contra o IPCA oficial.">
        <GraficoLinha rotulo="Acumulado do IPCA Pessoal e do IPCA oficial" dados={dados} categoria="mes"
                      series={[{ chave: "pessoal", nome: "Sua cesta" }, { chave: "oficial", nome: "IPCA oficial" }]}
                      formatar={(v) => percentualDeFracao(v, 2)} formatarEixo={(v) => percentualDeFracao(v, 1)} />
      </Secao>
    </>
  )
}

function Corpo({ d }: { d: Dados }) {
  return (
    <>
      <p className="mb-3 flex flex-wrap items-center gap-2 text-sm"><SeloFonte rotulo={d.meta.fonte_rotulo} tom={d.meta.fonte_tom} /></p>
      <div role="note" className="rounded-md border px-3 py-2" style={{ borderColor: "var(--cor-alerta)", background: "var(--cartao)" }}>
        <TextoSimples texto={d.aviso_beta} />
      </div>
      {d.mensagem && <Mensagem m={d.mensagem} />}
      {d.kpis && <Resultado d={d} k={d.kpis} />}
      <details className="mt-6 text-sm">
        <summary className="cursor-pointer font-medium">Limitações e metodologia completa</summary>
        <div className="mt-2"><TextoSimples texto={d.explicacao} /></div>
      </details>
      <details className="mt-3 text-sm">
        <summary className="cursor-pointer font-medium">Pré-registro da validação de identidade</summary>
        <pre className="mt-2 overflow-x-auto rounded-md border p-3 text-xs" style={{ borderColor: "var(--borda)" }}>
          {JSON.stringify(d.preregistro, null, 2)}
        </pre>
      </details>
      <Avisos avisos={d.avisos} />
    </>
  )
}

/** Aba IPCA Pessoal v2: a cesta mais recente contra o IPCA oficial. Só leitura. */
export function IpcaPessoalV2() {
  return (
    <>
      <header className="mb-3">
        <h2 className="text-lg font-semibold">IPCA Pessoal v2</h2>
        <p className="text-xs" style={mudo}>A inflação da sua cesta declarada de subitens, medida pelo método Laspeyres puro com variações oficiais do IBGE.</p>
        <p className="mt-1 text-xs" style={mudo}>Criar ou atualizar a cesta continua no Streamlit.</p>
      </header>
      <CarregaDados buscar={buscarIpcaPessoalV2}>{(d) => <Corpo d={d} />}</CarregaDados>
    </>
  )
}
```

Confira nos componentes reais (`KpiCard`, `Avisos`, `Secao`) as props obrigatórias e ajuste (por ex., `detalhe` opcional?); confira os tokens CSS de cor de alerta usados no repositório (`grep -rn "cor-alerta\|--cor-" web/src/index.css`) e use o que existir. Se o `KpiCard` exigir `detalhe`, passe `detalhe=""` ou um texto curto fixo ("Acumulado desde o mês-base" / "Mesmos meses da cesta" / "Pessoal menos oficial").

`Tela.tsx::conteudoSecao`: acrescente `if (secao.disponivel && secao.id === "ipca_pessoal_v2") return <IpcaPessoalV2 />` e o import.

- [ ] **Step 5: Atualizar testes existentes e verificar**

`grep -rn "ainda está no Streamlit" web/src` e corrija os testes de `Tela.test.tsx` que usavam o IPCA como exemplo de seção indisponível (use outra seção ou ajuste a fixture); acrescente em `Tela.test.tsx` um caso: ao abrir `#/controle_financeiro?aba=ipca_pessoal_v2`, aparece o título "IPCA Pessoal v2" (com `mockarApi` para `base` e `ipca-pessoal-v2`).

Run em `web/`: `npx tsc -b`, `npm run lint` (só os 3 avisos conhecidos), `npm test`, `npm run build`.
Expected: tudo verde.

- [ ] **Step 6: Commit**

```bash
git add web
git commit -m "IPCA Pessoal v2 web: aba no front React

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

---

### Task 4: Conferência, spec e verificação completa

**Files:**
- Modify: `docs/app4_web_conferencia.md` (nova seção, mesmo formato da tabela do Cartão, a partir da linha ~199: "Tabela de conferência: Controle Financeiro, aba IPCA Pessoal v2 (etapa 3e, só leitura)")
- Modify: `docs/superpowers/specs/2026-12-12-app4-web-etapa3e-controle-financeiro-ipca-pessoal-v2-design.md` (alinhar o contrato com o que foi implementado: estado `sem_pontos`, campo `mensagem`, KPIs `{valor, tom}`, `diferenca.tom`)

- [ ] **Step 1: Tabela de conferência**

Leia a seção do Cartão em `docs/app4_web_conferencia.md` (preparo, colunas, linhas) e escreva a do IPCA Pessoal v2 no mesmo molde: preparo (Streamlit com `MOCK_MODE=false` e uma cesta de teste; API com `MOCK_MODE=false` e `OWNER_USER_ID` do mesmo dono), e linhas para: título/legenda, aviso β, KPIs (IPCA Pessoal, IPCA Oficial, Diferença), "Janela: MM/AAAA a MM/AAAA", gráfico (a linha "IPCA oficial" é nova no web; a "Sua cesta" deve bater ponto a ponto), os textos recolhidos (Limitações e metodologia, Pré-registro), estados (sem cesta, cesta indisponível, aguardando IBGE, catálogo diferente, sem pontos), catálogo ausente (erro do Streamlit × 503 no web). Linhas "Diferenças aceitas" (layout além do Streamlit): linha oficial no gráfico, recolhíveis `<details>`, tom `alerta` na diferença, selo da fonte, aviso de que criar/editar a cesta fica no Streamlit.

Use só valores sintéticos nos exemplos; nada de dado real.

- [ ] **Step 2: Alinhar o spec** ao contrato final (ver "Interfaces" da Task 2).

- [ ] **Step 3: Verificação completa**

Run (cada um, na ordem):
- `py -3.12 -m ruff check core views api tests`
- `py -3.12 -m pytest tests -q` (≈ 8,5 min; um teste conhecido é instável por ordem: `tests/test_fii_ausencia_gravavel.py::test_a_ausencia_do_proprio_ciclo_chega_ao_look_through`; se só ele falhar, rode-o isolado e anote)
- em `web/`: `npx tsc -b`, `npm run lint`, `npm test`, `npm run build`

Expected: tudo verde (exceto o instável acima, se aparecer).

- [ ] **Step 4: Gêmeos, uma última vez**

`grep -rn "acumulado_oficial\|variacao_pct) / 100\|ipca_catalogo.json.gz" --include=*.py --include=*.ts --include=*.tsx . | grep -v "^./.superpowers\|node_modules"`: liste no relatório cada ocorrência e por que fica (ou foi unificada).

- [ ] **Step 5: Commit**

```bash
git add docs
git commit -m "IPCA Pessoal v2 web: tabela de conferencia e contrato final no spec

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```
