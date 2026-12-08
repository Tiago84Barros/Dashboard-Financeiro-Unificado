# App4 web — Etapa 1 (base comum) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Dar ao app web (React + FastAPI) a base que toda tela vai reusar — casca com menu, kit visual, API em roteadores, estados padrão, script de dev e CI do front — provada reescrevendo o Dashboard Geral sobre ela sem mudar nenhum número.

**Architecture:** O front ganha `casca/` (menu + roteamento por hash), `kit/` (componentes compartilhados) e `telas/<tela>/` (uma pasta por tela; o Dashboard Geral do piloto vira a primeira). A API ganha `api/telas/<tela>.py` (um roteador por tela) e `api/comum.py` (erro 503 padrão). Conta continua em `core/`; o front só desenha.

**Tech Stack:** React 19, Vite 8, Tailwind v4, shadcn (base-ui), Recharts 3, TypeScript ~7, vitest 5 (jsdom), oxlint; FastAPI, pytest, ruff.

**Spec:** `docs/superpowers/specs/2026-12-08-app4-web-migracao-design.md` (seção "Etapa 1").

**Base:** branch `feat/app4-web-base`, empilhada sobre `feat/piloto-web-dashboard` (PR #842). Pasta de trabalho: `C:\dev\dfu-app4-web`.

## Global Constraints

- A API escuta só `127.0.0.1` (`api.main.HOST`); `TrustedHostMiddleware` com `["127.0.0.1", "localhost"]`; CORS só `http://127.0.0.1:5173` e `http://localhost:5173`; **somente GET** nesta etapa (escrita só na etapa 3).
- JSON leva número bruto. Formato pt-BR só em `web/src/lib/format.ts` (`N/D` para nulo/NaN). **Tom** (`positivo|alerta|negativo|info`) é decidido em Python; o front só mapeia tom → variável CSS (`corDoTom`). Nenhuma regra financeira em TypeScript.
- Fonte que falha vem nomeada em `avisos`; falha da fonte base é HTTP 503 com mensagem em português.
- Repositório PÚBLICO: nenhum dado real em código, fixture ou teste. Só dados sintéticos.
- `views/` (Streamlit) e `core/` não mudam nesta etapa. O Streamlit continua sendo a referência dos números.
- As três abas de Configurações (Mapa do App, Documentação, Grau de Confiança) **não mudam**: o app oficial (Streamlit) não mudou. Dizer isso no PR.
- Textos de interface em português do Brasil. Rótulos do menu são idênticos aos de `app.py::_ROTAS` (inclusive emoji), na mesma ordem.
- Comandos: `py -3.12 -m pytest …`, `ruff` só nos arquivos tocados; no `web/`: `npm test`, `npx tsc -b`, `npm run lint`, `npm run build`.
- Commits terminam com `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`.
- Aliases: `@/` = `web/src/`. Testes ao lado do código (`Foo.tsx` + `Foo.test.tsx`).

## File Structure

```
api/comum.py                      NOVO   TelaIndisponivel + registrar_erros(app)
api/telas/__init__.py             NOVO
api/telas/dashboard_geral.py      NOVO   roteador GET /api/dashboard
api/main.py                       MUDA   registra os roteadores e os erros
api/dashboard_payload.py          MUDA   DashboardIndisponivel herda de TelaIndisponivel
scripts/dev_web.py                NOVO   sobe API + front juntos
tests/test_api_comum.py           NOVO
tests/test_api_dashboard_http.py  MUDA   alvo do monkeypatch + guarda "só GET"
tests/test_web_rotas_espelham_app.py  NOVO  menu do web == app.py::_ROTAS
tests/test_dev_web.py             NOVO
.github/workflows/tests.yml       MUDA   job `web`
docs/app4_web_nova_tela.md        NOVO   receita "como criar uma tela nova"
docs/app4_web_conferencia.md      NOVO   roteiro de conferência lado a lado
web/README.md                     MUDA

web/src/lib/api.ts                MUDA   buscarJson<T>
web/src/lib/rota.ts               NOVO   hash router: lerHash, montarHash, useRota
web/src/hooks/useDados.ts         NOVO   estados carregando/erro/ok
web/src/test/recharts.ts          NOVO   helper de teste (ResponsiveContainer fixo)
web/src/kit/                      NOVO   Cartao, Secao, Avisos, TooltipMoeda (movidos),
                                         SeloFonte, KpiCard, CarregaDados, Tabela, Abas,
                                         Filtros, GraficoBarras/Linha/Pizza/Dispersao
web/src/casca/                    NOVO   Casca, Menu, EmBreve
web/src/telas/registro.ts         NOVO   lista das 9 telas (espelha app.py)
web/src/telas/dashboard_geral/    NOVO   Tela + componentes do piloto (movidos)
web/src/App.tsx                   MUDA   só renderiza <Casca/>
```

---

### Task 1: API em roteadores e erro 503 padrão

**Files:**
- Create: `api/comum.py`, `api/telas/__init__.py`, `api/telas/dashboard_geral.py`, `tests/test_api_comum.py`
- Modify: `api/main.py`, `api/dashboard_payload.py:50`, `tests/test_api_dashboard_http.py`

**Interfaces:**
- Produces: `api.comum.TelaIndisponivel(Exception)`; `api.comum.registrar_erros(app: FastAPI) -> None` (converte `TelaIndisponivel` em HTTP 503 `{"detail": <mensagem>}`); `api.telas.dashboard_geral.router` (`APIRouter`, `GET /api/dashboard`); `api.main.ROTEADORES: list[APIRouter]`.
- Contrato de `/api/dashboard` não muda.

- [ ] **Step 1: Escrever os testes novos**

`tests/test_api_comum.py`:

```python
import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from api.comum import TelaIndisponivel, registrar_erros  # noqa: E402
from api.dashboard_payload import DashboardIndisponivel  # noqa: E402


def test_tela_indisponivel_vira_503_com_a_mensagem():
    app = FastAPI()
    registrar_erros(app)

    @app.get("/x")
    def x() -> dict:
        raise TelaIndisponivel("Fonte X fora do ar.")

    r = TestClient(app).get("/x")
    assert r.status_code == 503
    assert r.json() == {"detail": "Fonte X fora do ar."}


def test_dashboard_indisponivel_e_uma_tela_indisponivel():
    assert issubclass(DashboardIndisponivel, TelaIndisponivel)
```

Em `tests/test_api_dashboard_http.py`: trocar `monkeypatch.setattr(main, "montar_dashboard", …)` por `monkeypatch.setattr(dashboard_geral, "montar_dashboard", …)` nos 4 testes que o usam, adicionar o import `from api.telas import dashboard_geral  # noqa: E402` e acrescentar no fim:

```python
def test_todas_as_rotas_da_etapa_1_sao_so_leitura():
    metodos = {m for r in main.app.routes for m in getattr(r, "methods", set())}
    assert metodos <= {"GET", "HEAD", "OPTIONS"}


def test_main_registra_o_roteador_do_dashboard():
    assert dashboard_geral.router in main.ROTEADORES
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `py -3.12 -m pytest tests/test_api_comum.py tests/test_api_dashboard_http.py -q`
Expected: FAIL (`ModuleNotFoundError: api.comum` / `api.telas`).

- [ ] **Step 3: Implementar**

`api/comum.py`:

```python
"""Peças comuns às rotas da API: o erro padrão de fonte fora do ar."""
from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse


class TelaIndisponivel(Exception):
    """A fonte base da tela está fora do ar. A mensagem vai ao usuário, em português."""


def registrar_erros(app: FastAPI) -> None:
    @app.exception_handler(TelaIndisponivel)
    async def _indisponivel(_req: Request, exc: TelaIndisponivel) -> JSONResponse:
        return JSONResponse(status_code=503, content={"detail": str(exc)})
```

`api/telas/__init__.py`: arquivo vazio.

`api/telas/dashboard_geral.py`:

```python
"""Roteador do Dashboard Geral (`views/dashboard_geral.py`)."""
from __future__ import annotations

from fastapi import APIRouter

from api.dashboard_payload import montar_dashboard

router = APIRouter(prefix="/api")


@router.get("/dashboard")
def dashboard() -> dict:
    # Falha da fonte base sobe como DashboardIndisponivel -> 503 (api.comum).
    return montar_dashboard()
```

`api/dashboard_payload.py` linha 50: trocar por `class DashboardIndisponivel(TelaIndisponivel):` (docstring mantida) e adicionar `from api.comum import TelaIndisponivel` junto dos imports do topo.

`api/main.py` (arquivo inteiro):

```python
"""API local do app web. Só leitura, só `127.0.0.1`.

Rodar:  py -3.12 -m api.main   (ou scripts/dev_web.py, que sobe também o front)
"""
from __future__ import annotations

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from api.comum import registrar_erros
from api.telas import dashboard_geral

HOST = "127.0.0.1"
PORT = 8000
ORIGENS_LOCAIS = ["http://127.0.0.1:5173", "http://localhost:5173"]
# Contra DNS rebinding: site de fora que aponte o próprio nome para 127.0.0.1
# manda `Host` diferente de localhost e leva 400.
HOSTS_PERMITIDOS = ["127.0.0.1", "localhost"]

# Uma entrada por tela migrada. Tela nova = roteador novo em api/telas/ + linha aqui.
ROTEADORES: list[APIRouter] = [dashboard_geral.router]

app = FastAPI(title="App4 web", docs_url=None, redoc_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=HOSTS_PERMITIDOS)
app.add_middleware(
    CORSMiddleware,
    allow_origins=ORIGENS_LOCAIS,
    allow_methods=["GET"],
    allow_headers=[],
)
registrar_erros(app)
for _roteador in ROTEADORES:
    app.include_router(_roteador)


@app.get("/api/saude")
def saude() -> dict:
    return {"ok": True}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host=HOST, port=PORT)
```

- [ ] **Step 4: Rodar e ver passar**

Run: `py -3.12 -m pytest tests/test_api_comum.py tests/test_api_dashboard_http.py tests/test_api_dashboard_payload.py tests/test_api_equivalencia_streamlit.py -q`
Expected: tudo PASS. Se algum outro teste ou arquivo ainda usa `main.montar_dashboard` ou `from api.main import montar_dashboard`, `grep -rn "main.montar_dashboard\|main import" tests api` e ajuste para `api.telas.dashboard_geral`.

- [ ] **Step 5: Lint e commit**

```bash
py -3.12 -m ruff check api tests/test_api_comum.py tests/test_api_dashboard_http.py
git add api tests/test_api_comum.py tests/test_api_dashboard_http.py
git commit -m "feat(api): roteadores por tela e erro 503 padrao

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

---

### Task 2: `buscarJson<T>` no front

**Files:**
- Modify: `web/src/lib/api.ts`, `web/src/lib/api.test.ts`

**Interfaces:**
- Produces: `buscarJson<T>(caminho: string): Promise<T>` (caminho começa com `/api/…`; mesmas mensagens de erro do piloto); `buscarDashboard(): Promise<Dashboard>` continua exportado com o mesmo comportamento.

- [ ] **Step 1: Teste novo** (acrescentar em `api.test.ts`, trocando o import para `import { buscarDashboard, buscarJson } from "./api"`)

```ts
describe("buscarJson", () => {
  it("busca o caminho pedido e devolve o JSON", async () => {
    const fetchMock = vi.fn().mockResolvedValue({ ok: true, json: async () => ({ x: 1 }) })
    vi.stubGlobal("fetch", fetchMock)
    expect(await buscarJson<{ x: number }>("/api/qualquer")).toEqual({ x: 1 })
    const [url, init] = fetchMock.mock.calls[0]
    expect(url).toMatch(/\/api\/qualquer$/)
    expect(init).toBeUndefined()
  })
})
```

- [ ] **Step 2:** `cd web && npx vitest run src/lib/api.test.ts` → FAIL (`buscarJson` não existe).

- [ ] **Step 3: Implementar** — em `api.ts`, renomear a função `buscarDashboard` para genérica e reexportar:

```ts
// GET simples, sem headers: o CORS da API só libera GET sem cabeçalhos próprios.
export async function buscarJson<T>(caminho: string): Promise<T> {
  let resposta: Response
  try {
    resposta = await fetch(`${BASE}${caminho}`)
  } catch {
    // fetch só rejeita por falha de rede ("Failed to fetch"): API desligada, CORS ou DNS.
    throw new Error(`Não foi possível falar com a API local (${hostDaApi()}). Ela está rodando?`)
  }
  if (!resposta.ok) {
    let mensagem = `A API respondeu ${resposta.status}.`
    try {
      const { detail } = await resposta.json()
      // O detail do 422 do FastAPI é uma lista; só texto vira mensagem.
      if (typeof detail === "string" && detail) mensagem = detail
    } catch { /* corpo sem JSON: fica a mensagem padrão */ }
    throw new Error(mensagem)
  }
  return (await resposta.json()) as T
}

export const buscarDashboard = (): Promise<Dashboard> => buscarJson<Dashboard>("/api/dashboard")
```

- [ ] **Step 4:** `npx vitest run src/lib/api.test.ts` → PASS (os 5 testes antigos + o novo).

- [ ] **Step 5: Commit**

```bash
git add web/src/lib/api.ts web/src/lib/api.test.ts
git commit -m "feat(web): buscarJson generico

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

---

### Task 3: Roteamento por hash (`lib/rota.ts`)

**Files:**
- Create: `web/src/lib/rota.ts`, `web/src/lib/rota.test.ts`

**Interfaces:**
- Produces:
  - `interface Rota { tela: string; params: URLSearchParams }`
  - `lerHash(hash: string): Rota` — `"#/fiis?ano=2025"` → `{tela:"fiis", params:{ano:"2025"}}`; `""` → `{tela:"", params vazio}`
  - `montarHash(tela: string, params?: URLSearchParams): string` — `"#/fiis?ano=2025"`
  - `useRota(): Rota & { ir(tela: string, params?: URLSearchParams): void; mudarParams(mudancas: Record<string, string | null>): void }` — `mudarParams` mescla na URL atual; valor `null` ou `""` remove a chave; a tela não muda.
- Decisão: o estado de filtros e abas vive na query da hash (`#/tela?aba=x&ano=2025`): recarregar a página ou copiar o link preserva a tela.

- [ ] **Step 1: Testes** (`web/src/lib/rota.test.ts`)

```ts
import { act, renderHook, waitFor } from "@testing-library/react"
import { beforeEach, describe, expect, it } from "vitest"
import { lerHash, montarHash, useRota } from "./rota"

describe("lerHash / montarHash", () => {
  it("hash vazia não tem tela nem parâmetros", () => {
    const r = lerHash("")
    expect(r.tela).toBe("")
    expect([...r.params]).toEqual([])
  })
  it("lê tela e parâmetros", () => {
    const r = lerHash("#/controle?ano=2025&q=a%20b")
    expect(r.tela).toBe("controle")
    expect(r.params.get("ano")).toBe("2025")
    expect(r.params.get("q")).toBe("a b")
  })
  it("monta com e sem parâmetros", () => {
    expect(montarHash("fiis")).toBe("#/fiis")
    expect(montarHash("fiis", new URLSearchParams({ ano: "2025" }))).toBe("#/fiis?ano=2025")
  })
})

describe("useRota", () => {
  beforeEach(() => { window.location.hash = "" })

  it("acompanha a hash do navegador", async () => {
    const { result } = renderHook(() => useRota())
    act(() => { window.location.hash = "#/fiis?ano=2025" })
    await waitFor(() => expect(result.current.tela).toBe("fiis"))
    expect(result.current.params.get("ano")).toBe("2025")
  })

  it("ir troca a tela e descarta os parâmetros da anterior", async () => {
    window.location.hash = "#/fiis?ano=2025"
    const { result } = renderHook(() => useRota())
    act(() => result.current.ir("investimentos"))
    await waitFor(() => expect(result.current.tela).toBe("investimentos"))
    expect(result.current.params.has("ano")).toBe(false)
  })

  it("mudarParams mescla, mantém a tela e remove com null", async () => {
    window.location.hash = "#/fiis?a=1"
    const { result } = renderHook(() => useRota())
    act(() => result.current.mudarParams({ b: "2", a: null }))
    await waitFor(() => expect(result.current.params.get("b")).toBe("2"))
    expect(result.current.tela).toBe("fiis")
    expect(result.current.params.has("a")).toBe(false)
  })
})
```

- [ ] **Step 2:** `npx vitest run src/lib/rota.test.ts` → FAIL (módulo não existe).

- [ ] **Step 3: Implementar** (`web/src/lib/rota.ts`)

```ts
import { useCallback, useMemo, useSyncExternalStore } from "react"

export interface Rota { tela: string; params: URLSearchParams }

export function lerHash(hash: string): Rota {
  const bruto = hash.replace(/^#\/?/, "")
  const i = bruto.indexOf("?")
  const tela = i < 0 ? bruto : bruto.slice(0, i)
  const consulta = i < 0 ? "" : bruto.slice(i + 1)
  return { tela, params: new URLSearchParams(consulta) }
}

export function montarHash(tela: string, params?: URLSearchParams): string {
  const consulta = params?.toString() ?? ""
  return `#/${tela}${consulta ? `?${consulta}` : ""}`
}

function assinar(aoMudar: () => void): () => void {
  window.addEventListener("hashchange", aoMudar)
  return () => window.removeEventListener("hashchange", aoMudar)
}

export function useRota() {
  const hash = useSyncExternalStore(assinar, () => window.location.hash, () => "")
  const rota = useMemo(() => lerHash(hash), [hash])

  const ir = useCallback((tela: string, params?: URLSearchParams) => {
    window.location.hash = montarHash(tela, params)
  }, [])

  const mudarParams = useCallback((mudancas: Record<string, string | null>) => {
    const atual = lerHash(window.location.hash)
    const novos = new URLSearchParams(atual.params)
    for (const [chave, valor] of Object.entries(mudancas)) {
      if (valor === null || valor === "") novos.delete(chave)
      else novos.set(chave, valor)
    }
    window.location.hash = montarHash(atual.tela, novos)
  }, [])

  return { ...rota, ir, mudarParams }
}
```

- [ ] **Step 4:** `npx vitest run src/lib/rota.test.ts` → PASS. Se o jsdom não disparar `hashchange` e os `waitFor` estourarem, confirme com um `console.log` antes de mudar a implementação; a implementação não deve depender de `history.replaceState`.

- [ ] **Step 5: Commit**

```bash
git add web/src/lib/rota.ts web/src/lib/rota.test.ts
git commit -m "feat(web): roteamento por hash com parametros na URL

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

---

### Task 4: Kit base — mover os compartilhados, `SeloFonte`, `KpiCard`

**Files:**
- Move (git mv): `web/src/components/{Cartao,Secao,Avisos,TooltipMoeda}.tsx` e `Avisos.test.tsx` → `web/src/kit/`
- Create: `web/src/kit/SeloFonte.tsx`, `SeloFonte.test.tsx`, `KpiCard.tsx`, `KpiCard.test.tsx`
- Modify: imports em todo `web/src`; `components/Cabecalho.tsx` (usa `SeloFonte`); `components/KpiGrid.tsx` (usa `KpiCard`); `kit/TooltipMoeda.tsx` (prop `formatar`)

**Interfaces:**
- Produces:
  - `SeloFonte({ rotulo: string; tom?: Tom })` — selo (badge) de fonte/frescor; sem `tom`, neutro.
  - `KpiCard({ id: string; titulo: string; valor: string; detalhe: string; tom: Tom; atrasoMs?: number })` — renderiza o card com `data-testid="kpi-<id>"`; `valor` já vem formatado.
  - `TooltipMoeda` ganha `formatar?: (v: number | null) => string` (padrão: `moeda`).

- [ ] **Step 1: Mover e reapontar imports (comportamento idêntico)**

```bash
cd web/src && mkdir -p kit
git mv components/Cartao.tsx components/Secao.tsx components/Avisos.tsx components/TooltipMoeda.tsx components/Avisos.test.tsx kit/
grep -rlE '@/components/(Cartao|Secao|Avisos|TooltipMoeda)' . | xargs sed -i -E 's#@/components/(Cartao|Secao|Avisos|TooltipMoeda)#@/kit/\1#g'
grep -rlE '"\./(Cartao|Secao|TooltipMoeda)"' components | xargs sed -i -E 's#"\./(Cartao|Secao|TooltipMoeda)"#"@/kit/\1"#g'
cd .. && npx tsc -b && npm test
```
Expected: tsc limpo e todos os testes do piloto passando (nada mudou além do caminho).

- [ ] **Step 2: Testes novos**

`kit/SeloFonte.test.tsx`:

```tsx
import { render, screen } from "@testing-library/react"
import { describe, expect, it } from "vitest"
import { SeloFonte } from "./SeloFonte"

describe("SeloFonte", () => {
  it("mostra o rótulo", () => {
    render(<SeloFonte rotulo="Dados reais" />)
    expect(screen.getByText("Dados reais")).toBeInTheDocument()
  })
  it("sem tom fica neutro; com tom usa a variável de cor do tema", () => {
    const { rerender } = render(<SeloFonte rotulo="Fonte" />)
    expect(screen.getByText("Fonte").getAttribute("style") ?? "").not.toContain("--cor-")
    rerender(<SeloFonte rotulo="Fonte" tom="alerta" />)
    expect(screen.getByText("Fonte").getAttribute("style")).toContain("var(--cor-alerta)")
  })
})
```

`kit/KpiCard.test.tsx`:

```tsx
import { render, screen } from "@testing-library/react"
import { describe, expect, it } from "vitest"
import { KpiCard } from "./KpiCard"

describe("KpiCard", () => {
  it("mostra título, valor e detalhe, e a cor segue o tom", () => {
    render(<KpiCard id="saldo" titulo="Saldo" valor="R$ 10,00" detalhe="Mês" tom="negativo" />)
    const card = screen.getByTestId("kpi-saldo")
    expect(card.textContent).toContain("Saldo")
    expect(card.textContent).toContain("Mês")
    expect(screen.getByText("R$ 10,00").getAttribute("style")).toContain("var(--cor-negativo)")
  })
})
```

- [ ] **Step 3:** `npx vitest run src/kit` → FAIL (`SeloFonte`/`KpiCard` não existem).

- [ ] **Step 4: Implementar**

`kit/SeloFonte.tsx`:

```tsx
import { Badge } from "@/components/ui/badge"
import { corDoTom } from "@/lib/tons"
import type { Tom } from "@/types"

/** Selo da fonte ou do frescor de um dado. Sem tom, fica neutro. */
export function SeloFonte({ rotulo, tom }: { rotulo: string; tom?: Tom }) {
  const cor = tom ? corDoTom(tom) : undefined
  return <Badge variant="outline" style={cor ? { color: cor, borderColor: cor } : undefined}>{rotulo}</Badge>
}
```

`kit/KpiCard.tsx` (o markup é o mesmo que `KpiGrid` repetia por KPI):

```tsx
import { Card } from "@/components/ui/card"
import { corDoTom } from "@/lib/tons"
import type { Tom } from "@/types"

interface Props { id: string; titulo: string; valor: string; detalhe: string; tom: Tom; atrasoMs?: number }

/** Card de indicador. `valor` chega formatado; a cor vem do tom decidido na API. */
export function KpiCard({ id, titulo, valor, detalhe, tom, atrasoMs = 0 }: Props) {
  return (
    <Card data-testid={`kpi-${id}`} className="entrada p-4 transition-transform hover:-translate-y-0.5"
          style={{ background: "var(--cartao)", borderColor: "var(--borda)", animationDelay: `${atrasoMs}ms` }}>
      <div className="text-xs uppercase tracking-wide" style={{ color: "var(--texto-suave)" }}>{titulo}</div>
      <div className="mt-1 whitespace-nowrap text-2xl font-bold" style={{ color: corDoTom(tom) }}>{valor}</div>
      <div className="mt-1 text-xs" style={{ color: "var(--texto-suave)" }}>{detalhe}</div>
    </Card>
  )
}
```

`components/KpiGrid.tsx`: no `.map`, trocar o `<Card …>…</Card>` por `<KpiCard key={c.id} id={c.id} titulo={c.titulo} valor={c.valor} detalhe={c.detalhe} tom={c.tom} atrasoMs={i * 60} />`; remover os imports que ficaram sem uso (`Card`, `corDoTom`) e importar `KpiCard` de `@/kit/KpiCard`. Os testes de `KpiGrid` não mudam e devem continuar passando.

`components/Cabecalho.tsx`: trocar o primeiro `<Badge …>` por `<SeloFonte rotulo={meta.fonte_rotulo} tom={meta.fonte_tom} />` (import de `@/kit/SeloFonte`; os outros dois `Badge` ficam).

`kit/TooltipMoeda.tsx`: em `Props` acrescentar `formatar?: (v: number | null) => string`; na função, desestruturar `formatar = moeda` e trocar `{moeda(comoNumero(p.value))}` por `{formatar(comoNumero(p.value))}`.

- [ ] **Step 5: Verificar e commitar**

Run (em `web/`): `npx tsc -b && npm run lint && npm test` → tudo verde.

```bash
git add -A web/src
git commit -m "refactor(web): kit com Cartao, Secao, Avisos, TooltipMoeda, SeloFonte e KpiCard

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

---

### Task 5: Estados padrão de tela (`useDados` + `CarregaDados`)

**Files:**
- Create: `web/src/hooks/useDados.ts`, `web/src/hooks/useDados.test.ts`, `web/src/kit/CarregaDados.tsx`, `web/src/kit/CarregaDados.test.tsx`

**Interfaces:**
- Produces:
  - `type Estado<T> = { tipo: "carregando" } | { tipo: "erro"; mensagem: string } | { tipo: "ok"; dados: T }`
  - `useDados<T>(buscar: () => Promise<T>): { estado: Estado<T>; recarregar: () => void }` — `buscar` precisa ter identidade estável (função de módulo como `buscarDashboard`, ou `useCallback`); resultado de busca antiga é descartado ao desmontar.
  - `CarregaDados<T>({ buscar, vazio?, mensagemVazio?, children: (dados: T) => ReactNode })` — carregando: `role="status"`; erro: `role="alert"` + botão "Tentar de novo"; vazio (quando `vazio(dados)` é verdadeiro): mensagem; senão `children(dados)`. Avisos de fonte parcial continuam a cargo de cada tela (componente `Avisos`).

- [ ] **Step 1: Testes**

`hooks/useDados.test.ts`:

```ts
import { act, renderHook, waitFor } from "@testing-library/react"
import { describe, expect, it, vi } from "vitest"
import { useDados } from "./useDados"

describe("useDados", () => {
  it("começa carregando e vira ok com os dados", async () => {
    const buscar = vi.fn().mockResolvedValue({ x: 1 })
    const { result } = renderHook(() => useDados(buscar))
    expect(result.current.estado.tipo).toBe("carregando")
    await waitFor(() => expect(result.current.estado).toEqual({ tipo: "ok", dados: { x: 1 } }))
  })
  it("falha vira erro com a mensagem", async () => {
    const buscar = vi.fn().mockRejectedValue(new Error("Fonte fora do ar."))
    const { result } = renderHook(() => useDados(buscar))
    await waitFor(() => expect(result.current.estado).toEqual({ tipo: "erro", mensagem: "Fonte fora do ar." }))
  })
  it("recarregar busca de novo", async () => {
    const buscar = vi.fn().mockRejectedValueOnce(new Error("x")).mockResolvedValueOnce("ok")
    const { result } = renderHook(() => useDados(buscar))
    await waitFor(() => expect(result.current.estado.tipo).toBe("erro"))
    act(() => result.current.recarregar())
    await waitFor(() => expect(result.current.estado).toEqual({ tipo: "ok", dados: "ok" }))
    expect(buscar).toHaveBeenCalledTimes(2)
  })
})
```

`kit/CarregaDados.test.tsx`:

```tsx
import { fireEvent, render, screen } from "@testing-library/react"
import { describe, expect, it, vi } from "vitest"
import { CarregaDados } from "./CarregaDados"

describe("CarregaDados", () => {
  it("mostra carregando e depois o conteúdo", async () => {
    render(<CarregaDados buscar={() => Promise.resolve({ nome: "Alfa" })}>{(d) => <p>Olá {d.nome}</p>}</CarregaDados>)
    expect(screen.getByRole("status").textContent).toContain("Carregando")
    expect(await screen.findByText("Olá Alfa")).toBeInTheDocument()
  })
  it("erro mostra a mensagem e deixa tentar de novo", async () => {
    const buscar = vi.fn().mockRejectedValueOnce(new Error("Visão geral indisponível.")).mockResolvedValueOnce({ nome: "Beta" })
    render(<CarregaDados buscar={buscar}>{(d) => <p>Olá {d.nome}</p>}</CarregaDados>)
    expect((await screen.findByRole("alert")).textContent).toContain("Visão geral indisponível.")
    fireEvent.click(screen.getByRole("button", { name: "Tentar de novo" }))
    expect(await screen.findByText("Olá Beta")).toBeInTheDocument()
  })
  it("vazio mostra a mensagem em vez do conteúdo", async () => {
    render(
      <CarregaDados buscar={() => Promise.resolve({ itens: [] as string[] })}
                    vazio={(d) => d.itens.length === 0} mensagemVazio="Nada por aqui.">
        {() => <p>conteúdo</p>}
      </CarregaDados>,
    )
    expect(await screen.findByText("Nada por aqui.")).toBeInTheDocument()
    expect(screen.queryByText("conteúdo")).not.toBeInTheDocument()
  })
})
```

- [ ] **Step 2:** `npx vitest run src/hooks/useDados.test.ts src/kit/CarregaDados.test.tsx` → FAIL.

- [ ] **Step 3: Implementar**

`hooks/useDados.ts`:

```ts
import { useCallback, useEffect, useState } from "react"

export type Estado<T> =
  | { tipo: "carregando" }
  | { tipo: "erro"; mensagem: string }
  | { tipo: "ok"; dados: T }

/** `buscar` precisa ter identidade estável: função de módulo ou `useCallback`. */
export function useDados<T>(buscar: () => Promise<T>) {
  const [estado, setEstado] = useState<Estado<T>>({ tipo: "carregando" })
  const [tentativa, setTentativa] = useState(0)

  useEffect(() => {
    let ativo = true
    buscar().then(
      (dados) => { if (ativo) setEstado({ tipo: "ok", dados }) },
      (e: unknown) => { if (ativo) setEstado({ tipo: "erro", mensagem: e instanceof Error ? e.message : String(e) }) },
    )
    return () => { ativo = false }
  }, [buscar, tentativa])

  const recarregar = useCallback(() => {
    setEstado({ tipo: "carregando" })
    setTentativa((t) => t + 1)
  }, [])

  return { estado, recarregar }
}
```

`kit/CarregaDados.tsx`:

```tsx
import type { ReactNode } from "react"
import { useDados } from "@/hooks/useDados"

interface Props<T> {
  buscar: () => Promise<T>
  vazio?: (dados: T) => boolean
  mensagemVazio?: string
  children: (dados: T) => ReactNode
}

/** Estados padrão de tela: carregando, erro (com nova tentativa), vazio e pronto. */
export function CarregaDados<T>({ buscar, vazio, mensagemVazio = "Sem dados para mostrar.", children }: Props<T>) {
  const { estado, recarregar } = useDados(buscar)
  if (estado.tipo === "carregando") {
    return <p role="status" style={{ color: "var(--texto-suave)" }}>Carregando…</p>
  }
  if (estado.tipo === "erro") {
    return (
      <div role="alert" style={{ color: "var(--cor-negativo)" }}>
        <p>Não foi possível carregar: {estado.mensagem}</p>
        <button type="button" onClick={recarregar} className="mt-2 rounded-md border px-3 py-1.5 text-sm"
                style={{ borderColor: "var(--borda)", background: "var(--cartao)", color: "var(--texto)" }}>
          Tentar de novo
        </button>
      </div>
    )
  }
  if (vazio?.(estado.dados)) return <p style={{ color: "var(--texto-suave)" }}>{mensagemVazio}</p>
  return <>{children(estado.dados)}</>
}
```

- [ ] **Step 4:** mesmos testes → PASS; `npx tsc -b && npm run lint`.

- [ ] **Step 5: Commit**

```bash
git add web/src/hooks/useDados.ts web/src/hooks/useDados.test.ts web/src/kit/CarregaDados.tsx web/src/kit/CarregaDados.test.tsx
git commit -m "feat(web): estados padrao de tela (carregando, erro, vazio)

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

---

### Task 6: Casca com menu e o Dashboard Geral como primeira tela

**Files:**
- Create: `web/src/telas/registro.ts`, `web/src/casca/Menu.tsx`, `Menu.test.tsx`, `Casca.tsx`, `Casca.test.tsx`, `EmBreve.tsx`, `web/src/telas/dashboard_geral/Tela.tsx`, `web/src/telas/dashboard_geral/Tela.test.tsx`, `tests/test_web_rotas_espelham_app.py`
- Move (git mv) para `web/src/telas/dashboard_geral/`: `components/{Cabecalho,GraficoAnoAno,GraficoCategorias,GraficoHistorico,KpiGrid,RaioX}.tsx` e seus `.test.tsx` (inclui `Graficos.test.tsx`)
- Modify: `web/src/App.tsx`, `Cabecalho.tsx` e `Cabecalho.test.tsx` (sai o botão de tema), `web/src/App.test.tsx` (vira `Tela.test.tsx` + novo `App.test.tsx`)

**Interfaces:**
- Consumes: `useRota` (Task 3), `CarregaDados` (Task 5), `SeloFonte`/`KpiCard` (Task 4), `useTema` (existente).
- Produces:
  - `TelaDef { id: string; rotulo: string; Componente: ComponentType | null }`, `TELAS: TelaDef[]`, `TELA_PADRAO: string` (`"dashboard_geral"`) em `telas/registro.ts`.
  - `Casca()` — menu lateral + área da tela; escolhe a tela por `useRota().tela`, cai em `TELA_PADRAO` se desconhecida; `Componente: null` mostra `EmBreve`.
  - `TelaDashboardGeral()` (export nomeado de `telas/dashboard_geral/Tela.tsx`).
  - Botão de tema (`data-testid="alternar-tema"`) mora no `Menu`, não mais no `Cabecalho`. `Cabecalho` passa a receber só `{ meta }`.

- [ ] **Step 1: Guarda Python — o menu do web espelha o do Streamlit**

`tests/test_web_rotas_espelham_app.py`:

```python
"""O menu do app web tem de ser o do Streamlit: mesmos ids, rótulos e ordem.

Quem muda `app.py::_ROTAS` e esquece `web/src/telas/registro.ts` (ou o contrário)
quebra aqui, no CI.
"""
from __future__ import annotations

import ast
import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


def _rotas_do_app() -> list[tuple[str, str]]:
    arvore = ast.parse((RAIZ / "app.py").read_text(encoding="utf-8"))
    for no in arvore.body:
        if isinstance(no, ast.AnnAssign) and getattr(no.target, "id", "") == "_ROTAS":
            return [(rotulo, modulo) for rotulo, modulo in ast.literal_eval(no.value).items()]
    raise AssertionError("_ROTAS não encontrado em app.py")


def _rotas_do_web() -> list[tuple[str, str]]:
    texto = (RAIZ / "web" / "src" / "telas" / "registro.ts").read_text(encoding="utf-8")
    achados = re.findall(r'id:\s*"([a-z0-9_]+)",\s*rotulo:\s*"([^"]+)"', texto)
    return [(rotulo, id_) for id_, rotulo in achados]


def test_menu_do_web_espelha_o_menu_do_streamlit():
    assert _rotas_do_web() == _rotas_do_app()
```

Run: `py -3.12 -m pytest tests/test_web_rotas_espelham_app.py -q` → FAIL (arquivo `registro.ts` não existe).

- [ ] **Step 2: Registro das telas** — `web/src/telas/registro.ts`

```ts
import type { ComponentType } from "react"
import { TelaDashboardGeral } from "@/telas/dashboard_geral/Tela"

export interface TelaDef { id: string; rotulo: string; Componente: ComponentType | null }

// Mesmos ids, rótulos (com emoji) e ordem de app.py::_ROTAS; o teste
// tests/test_web_rotas_espelham_app.py barra qualquer divergência.
// Componente nulo = tela ainda não migrada (a casca mostra "em breve").
// Se o teste acusar diferença só no ⚙️, copie o rótulo de app.py byte a byte (tem U+FE0F).
export const TELAS: TelaDef[] = [
  { id: "dashboard_geral", rotulo: "📊 Dashboard Geral", Componente: TelaDashboardGeral },
  { id: "controle_financeiro", rotulo: "💰 Controle Financeiro", Componente: null },
  { id: "controle_cnpj", rotulo: "💼 Controle CNPJ", Componente: null },
  { id: "investimentos", rotulo: "📈 Investimentos", Componente: null },
  { id: "empresas_b3", rotulo: "🏢 Empresas B3", Componente: null },
  { id: "empresas_americanas", rotulo: "🌎 Empresas Americanas", Componente: null },
  { id: "fiis", rotulo: "🏬 Seleção de FIIs", Componente: null },
  { id: "portfolio_global", rotulo: "🌐 Portfólio Global", Componente: null },
  { id: "configuracoes", rotulo: "⚙️ Configurações", Componente: null },
]

export const TELA_PADRAO = TELAS[0].id
```

- [ ] **Step 3: Mover o Dashboard Geral do piloto**

```bash
cd web/src && mkdir -p telas/dashboard_geral
for f in Cabecalho GraficoAnoAno GraficoCategorias GraficoHistorico KpiGrid RaioX; do
  git mv components/$f.tsx telas/dashboard_geral/$f.tsx
  [ -f components/$f.test.tsx ] && git mv components/$f.test.tsx telas/dashboard_geral/$f.test.tsx
done
git mv components/Graficos.test.tsx telas/dashboard_geral/Graficos.test.tsx
git mv App.test.tsx telas/dashboard_geral/Tela.test.tsx
ls components    # deve sobrar só ui/
```

`telas/dashboard_geral/Tela.tsx` (corpo do antigo `App`, agora sobre `CarregaDados`; `Cabecalho` sem tema):

```tsx
import { buscarDashboard } from "@/lib/api"
import { Avisos } from "@/kit/Avisos"
import { CarregaDados } from "@/kit/CarregaDados"
import { Cartao } from "@/kit/Cartao"
import { Secao } from "@/kit/Secao"
import { Cabecalho } from "./Cabecalho"
import { GraficoAnoAno } from "./GraficoAnoAno"
import { GraficoCategorias } from "./GraficoCategorias"
import { GraficoHistorico } from "./GraficoHistorico"
import { KpiGrid } from "./KpiGrid"
import { RaioX } from "./RaioX"

export function TelaDashboardGeral() {
  return (
    <CarregaDados buscar={buscarDashboard}>
      {(dados) => (
        <>
          <Cabecalho meta={dados.meta} />
          <KpiGrid kpis={dados.kpis} meta={dados.meta} />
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
          {dados.meta.tem_carteira && <RaioX dados={dados.raio_x} />}
          <Avisos avisos={dados.avisos} />
        </>
      )}
    </CarregaDados>
  )
}
```

`Cabecalho.tsx`: props viram `{ meta: Dashboard["meta"] }`; apagar o `<button data-testid="alternar-tema">…</button>`; o `<header>` mantém `flex flex-wrap items-center justify-between gap-3`. `Cabecalho.test.tsx`: remover `tema`/`alternar` das chamadas `render(<Cabecalho meta=… />)` e apagar o terceiro teste (do botão) — ele vai para `Menu.test.tsx`. `Tela.test.tsx`: trocar `import App from "./App"` por `import { TelaDashboardGeral } from "./Tela"`, `render(<App />)` por `render(<TelaDashboardGeral />)`, e `describe("App: …")` por `describe("Tela: …")`; o mock de `@/lib/api` continua igual.

`web/src/App.tsx`:

```tsx
import { Casca } from "@/casca/Casca"

export default function App() {
  return <Casca />
}
```

- [ ] **Step 4: Testes da casca** (escrever antes dos componentes)

`casca/Menu.test.tsx`:

```tsx
import { fireEvent, render, screen } from "@testing-library/react"
import { describe, expect, it, vi } from "vitest"
import { Menu } from "./Menu"

const telas = [
  { id: "a", rotulo: "📊 Alfa", Componente: null },
  { id: "b", rotulo: "💰 Beta", Componente: null },
]

describe("Menu", () => {
  it("lista as telas como links para a hash e marca a atual", () => {
    render(<Menu telas={telas} atual="b" tema="claro" alternar={() => {}} />)
    expect(screen.getByRole("link", { name: "📊 Alfa" }).getAttribute("href")).toBe("#/a")
    expect(screen.getByRole("link", { name: "💰 Beta" }).getAttribute("aria-current")).toBe("page")
    expect(screen.getByRole("link", { name: "📊 Alfa" }).getAttribute("aria-current")).toBeNull()
  })
  it("o botão chama alternar e o rótulo acompanha o tema", () => {
    const alternar = vi.fn()
    const { rerender } = render(<Menu telas={telas} atual="a" tema="claro" alternar={alternar} />)
    expect(screen.getByTestId("alternar-tema").textContent).toContain("Escuro")
    fireEvent.click(screen.getByTestId("alternar-tema"))
    expect(alternar).toHaveBeenCalledTimes(1)
    rerender(<Menu telas={telas} atual="a" tema="escuro" alternar={alternar} />)
    expect(screen.getByTestId("alternar-tema").textContent).toContain("Claro")
  })
})
```

`casca/Casca.test.tsx`:

```tsx
import { act, render, screen, waitFor } from "@testing-library/react"
import { beforeEach, describe, expect, it, vi } from "vitest"

vi.mock("@/telas/registro", () => ({
  TELAS: [
    { id: "a", rotulo: "📊 Alfa", Componente: () => <p>conteúdo da alfa</p> },
    { id: "b", rotulo: "💰 Beta", Componente: null },
  ],
  TELA_PADRAO: "a",
}))

import { Casca } from "./Casca"

describe("Casca", () => {
  beforeEach(() => { window.location.hash = "" })

  it("sem hash mostra a tela padrão", () => {
    render(<Casca />)
    expect(screen.getByText("conteúdo da alfa")).toBeInTheDocument()
  })
  it("hash desconhecida cai na tela padrão", () => {
    window.location.hash = "#/nao_existe"
    render(<Casca />)
    expect(screen.getByText("conteúdo da alfa")).toBeInTheDocument()
  })
  it("tela ainda não migrada mostra 'em breve' com o nome dela", async () => {
    render(<Casca />)
    act(() => { window.location.hash = "#/b" })
    await waitFor(() => expect(screen.getByText(/Em breve/)).toBeInTheDocument())
    expect(screen.getAllByText("💰 Beta").length).toBeGreaterThan(0)
  })
})
```

`App.test.tsx` novo (em `web/src/`):

```tsx
import { render, screen } from "@testing-library/react"
import { describe, expect, it, vi } from "vitest"
import { dashboardFixture } from "@/test/fixture"

vi.mock("@/lib/api", () => ({ buscarDashboard: vi.fn().mockResolvedValue(dashboardFixture) }))

import App from "./App"

describe("App", () => {
  it("abre no Dashboard Geral, com o menu das nove telas", async () => {
    window.location.hash = ""
    render(<App />)
    expect(await screen.findByLabelText("Indicadores financeiros principais")).toBeInTheDocument()
    expect(screen.getAllByRole("link")).toHaveLength(9)
  })
})
```

- [ ] **Step 5: Implementar a casca**

`casca/EmBreve.tsx`:

```tsx
export function EmBreve({ rotulo }: { rotulo: string }) {
  return (
    <section className="entrada mt-8 rounded-md border p-6" style={{ borderColor: "var(--borda)", background: "var(--cartao)" }}>
      <h1 className="text-2xl font-bold">{rotulo}</h1>
      <p className="mt-2 text-sm" style={{ color: "var(--texto-suave)" }}>
        Em breve nesta versão. Por enquanto, esta tela continua no app em Streamlit.
      </p>
    </section>
  )
}
```

`casca/Menu.tsx`:

```tsx
import type { TelaDef } from "@/telas/registro"

interface Props { telas: TelaDef[]; atual: string; tema: "claro" | "escuro"; alternar: () => void }

export function Menu({ telas, atual, tema, alternar }: Props) {
  return (
    <nav aria-label="Menu principal" className="flex w-60 shrink-0 flex-col gap-1 border-r p-3"
         style={{ borderColor: "var(--borda)", background: "var(--cartao)" }}>
      {telas.map((t) => (
        <a key={t.id} href={`#/${t.id}`} aria-current={t.id === atual ? "page" : undefined}
           className="rounded-md px-3 py-2 text-sm"
           style={t.id === atual ? { background: "var(--borda)", fontWeight: 600 } : { color: "var(--texto-suave)" }}>
          {t.rotulo}
        </a>
      ))}
      <button type="button" onClick={alternar} data-testid="alternar-tema"
              className="mt-auto rounded-md border px-3 py-1.5 text-sm" style={{ borderColor: "var(--borda)" }}>
        {tema === "claro" ? "🌙 Escuro" : "☀️ Claro"}
      </button>
    </nav>
  )
}
```

`casca/Casca.tsx`:

```tsx
import { useTema } from "@/hooks/useTema"
import { useRota } from "@/lib/rota"
import { TELAS, TELA_PADRAO } from "@/telas/registro"
import { EmBreve } from "./EmBreve"
import { Menu } from "./Menu"

export function Casca() {
  const { tema, alternar } = useTema()
  const { tela } = useRota()
  const atual = TELAS.find((t) => t.id === tela) ?? TELAS.find((t) => t.id === TELA_PADRAO) ?? TELAS[0]
  const Conteudo = atual.Componente
  return (
    <div className="flex min-h-screen">
      <Menu telas={TELAS} atual={atual.id} tema={tema} alternar={alternar} />
      <main className="min-w-0 flex-1 p-6">
        <div className="mx-auto max-w-6xl">{Conteudo ? <Conteudo /> : <EmBreve rotulo={atual.rotulo} />}</div>
      </main>
    </div>
  )
}
```

- [ ] **Step 6: Verificar tudo**

Run: `py -3.12 -m pytest tests/test_web_rotas_espelham_app.py -q` → PASS.
Run (em `web/`): `npx tsc -b && npm run lint && npm test && npm run build` → tudo verde. Os testes do piloto (KpiGrid, RaioX, gráficos, Tela) passam sem mudar asserções; só caminhos e props do `Cabecalho` mudaram.

- [ ] **Step 7: Commit**

```bash
git add -A web/src tests/test_web_rotas_espelham_app.py
git commit -m "feat(web): casca com menu das 9 telas; Dashboard Geral vira a primeira tela

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

---

### Task 7: Kit — `Tabela` ordenável

**Files:**
- Create: `web/src/kit/Tabela.tsx`, `web/src/kit/Tabela.test.tsx`

**Interfaces:**
- Produces:
  - `type Valor = number | string | null`
  - `interface Coluna<L> { chave: string; rotulo: string; valor: (linha: L) => Valor; formatar?: (v: Valor, linha: L | null) => string; alinhar?: "esq" | "dir" }` — sem `formatar`: número em `decimal` (pt-BR), texto como veio, `null`/NaN → `N/D`. `alinhar` padrão: número à direita.
  - `interface Ordem { chave: string; sentido: "asc" | "desc" }`
  - `Tabela<L>({ rotulo, colunas, linhas, idLinha, ordemInicial?, total? })`. `total` é `Record<chave, Valor>` **calculado na API** (a tabela não soma nada); aparece num `<tfoot>` (`data-testid="linha-total"`) formatado pelas mesmas colunas. Clique no cabeçalho alterna asc/desc; nulos e NaN vão sempre para o fim; `aria-sort` no `<th>`; linhas com `data-testid="linha-<idLinha>"`; sem linhas: "Sem linhas para mostrar."

- [ ] **Step 1: Testes** (`Tabela.test.tsx`; dados sintéticos)

```tsx
import { fireEvent, render, screen } from "@testing-library/react"
import { describe, expect, it } from "vitest"
import { moeda } from "@/lib/format"
import { Tabela, type Coluna } from "./Tabela"

interface L { id: string; nome: string; valor: number | null }
const linhas: L[] = [
  { id: "a", nome: "Alfa", valor: 30 },
  { id: "b", nome: "Beta", valor: null },
  { id: "c", nome: "Gama", valor: 10 },
]
const colunas: Coluna<L>[] = [
  { chave: "nome", rotulo: "Nome", valor: (l) => l.nome },
  { chave: "valor", rotulo: "Valor", valor: (l) => l.valor, formatar: (v) => moeda(v as number | null) },
]
const ordem = () => screen.getAllByTestId(/^linha-[abc]$/).map((e) => e.getAttribute("data-testid"))
const n = (s: string | null) => (s ?? "").replace(/\u00a0/g, " ")

describe("Tabela", () => {
  it("formata com pt-BR e mostra N/D para nulo", () => {
    render(<Tabela rotulo="t" colunas={colunas} linhas={linhas} idLinha={(l) => l.id} />)
    expect(n(screen.getByTestId("linha-a").textContent)).toContain("R$ 30,00")
    expect(screen.getByTestId("linha-b").textContent).toContain("N/D")
  })
  it("clicar no cabeçalho ordena asc e depois desc, com nulo sempre por último", () => {
    render(<Tabela rotulo="t" colunas={colunas} linhas={linhas} idLinha={(l) => l.id} />)
    fireEvent.click(screen.getByRole("button", { name: "Valor" }))
    expect(ordem()).toEqual(["linha-c", "linha-a", "linha-b"])
    expect(screen.getByRole("columnheader", { name: "Valor" }).getAttribute("aria-sort")).toBe("ascending")
    fireEvent.click(screen.getByRole("button", { name: "Valor" }))
    expect(ordem()).toEqual(["linha-a", "linha-c", "linha-b"])
    expect(screen.getByRole("columnheader", { name: "Valor" }).getAttribute("aria-sort")).toBe("descending")
  })
  it("texto ordena em pt-BR", () => {
    render(<Tabela rotulo="t" colunas={colunas} linhas={linhas} idLinha={(l) => l.id}
                   ordemInicial={{ chave: "nome", sentido: "desc" }} />)
    expect(ordem()).toEqual(["linha-c", "linha-b", "linha-a"])
  })
  it("mostra o total que a API mandou, sem calcular", () => {
    render(<Tabela rotulo="t" colunas={colunas} linhas={linhas} idLinha={(l) => l.id}
                   total={{ nome: "Total", valor: 999 }} />)
    expect(n(screen.getByTestId("linha-total").textContent)).toContain("R$ 999,00")
  })
  it("sem linhas diz que não há linhas", () => {
    render(<Tabela rotulo="t" colunas={colunas} linhas={[]} idLinha={(l: L) => l.id} />)
    expect(screen.getByText("Sem linhas para mostrar.")).toBeInTheDocument()
  })
})
```

- [ ] **Step 2:** `npx vitest run src/kit/Tabela.test.tsx` → FAIL.

- [ ] **Step 3: Implementar** (`kit/Tabela.tsx`)

```tsx
import { useMemo, useState } from "react"
import { decimal } from "@/lib/format"

export type Valor = number | string | null

export interface Coluna<L> {
  chave: string
  rotulo: string
  valor: (linha: L) => Valor
  formatar?: (v: Valor, linha: L | null) => string
  alinhar?: "esq" | "dir"
}
export interface Ordem { chave: string; sentido: "asc" | "desc" }

interface Props<L> {
  rotulo: string
  colunas: Coluna<L>[]
  linhas: L[]
  idLinha: (linha: L) => string
  ordemInicial?: Ordem
  /** Total calculado na API: a tabela só o exibe. */
  total?: Record<string, Valor>
}

const vazio = (v: Valor) => v === null || (typeof v === "number" && Number.isNaN(v))

function formatarPadrao(v: Valor): string {
  if (vazio(v)) return "N/D"
  return typeof v === "number" ? decimal(v) : String(v)
}

function comparar(a: Valor, b: Valor): number {
  if (typeof a === "number" && typeof b === "number") return a - b
  return String(a).localeCompare(String(b), "pt-BR")
}

export function Tabela<L>({ rotulo, colunas, linhas, idLinha, ordemInicial, total }: Props<L>) {
  const [ordem, setOrdem] = useState<Ordem | undefined>(ordemInicial)

  const ordenadas = useMemo(() => {
    const col = ordem && colunas.find((c) => c.chave === ordem.chave)
    if (!ordem || !col) return linhas
    const sinal = ordem.sentido === "asc" ? 1 : -1
    return [...linhas].sort((x, y) => {
      const a = col.valor(x)
      const b = col.valor(y)
      if (vazio(a) || vazio(b)) return vazio(a) === vazio(b) ? 0 : vazio(a) ? 1 : -1
      return sinal * comparar(a, b)
    })
  }, [linhas, colunas, ordem])

  const alternar = (chave: string) =>
    setOrdem((o) => (o?.chave === chave ? { chave, sentido: o.sentido === "asc" ? "desc" : "asc" } : { chave, sentido: "asc" }))

  const alinhamento = (c: Coluna<L>, exemplo: Valor) =>
    (c.alinhar ?? (typeof exemplo === "number" ? "dir" : "esq")) === "dir" ? "text-right" : "text-left"

  if (linhas.length === 0) {
    return <p style={{ color: "var(--texto-suave)" }}>Sem linhas para mostrar.</p>
  }

  const exemplo = (c: Coluna<L>): Valor => c.valor(linhas[0])
  const celula = (c: Coluna<L>, v: Valor, l: L | null) => (c.formatar ?? formatarPadrao)(v, l)

  return (
    <div className="overflow-x-auto">
      <table aria-label={rotulo} className="w-full text-sm">
        <thead>
          <tr>
            {colunas.map((c) => (
              <th key={c.chave} scope="col" className={`px-2 py-1 ${alinhamento(c, exemplo(c))}`}
                  aria-sort={ordem?.chave === c.chave ? (ordem.sentido === "asc" ? "ascending" : "descending") : "none"}>
                <button type="button" onClick={() => alternar(c.chave)} className="font-semibold">{c.rotulo}</button>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {ordenadas.map((l) => (
            <tr key={idLinha(l)} data-testid={`linha-${idLinha(l)}`} className="border-t" style={{ borderColor: "var(--borda)" }}>
              {colunas.map((c) => (
                <td key={c.chave} className={`px-2 py-1 ${alinhamento(c, exemplo(c))}`}>{celula(c, c.valor(l), l)}</td>
              ))}
            </tr>
          ))}
        </tbody>
        {total && (
          <tfoot>
            <tr data-testid="linha-total" className="border-t font-semibold" style={{ borderColor: "var(--borda)" }}>
              {colunas.map((c) => (
                <td key={c.chave} className={`px-2 py-1 ${alinhamento(c, exemplo(c))}`}>
                  {c.chave in total ? celula(c, total[c.chave], null) : ""}
                </td>
              ))}
            </tr>
          </tfoot>
        )}
      </table>
    </div>
  )
}
```

- [ ] **Step 4:** `npx vitest run src/kit/Tabela.test.tsx` → PASS; `npx tsc -b && npm run lint`.

- [ ] **Step 5: Commit**

```bash
git add web/src/kit/Tabela.tsx web/src/kit/Tabela.test.tsx
git commit -m "feat(web): tabela ordenavel com formato pt-BR e total vindo da API

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

---

### Task 8: Kit — `Abas` (equivalente de `st.tabs`/`abas_secao`)

**Files:**
- Create: `web/src/kit/Abas.tsx`, `web/src/kit/Abas.test.tsx`

**Interfaces:**
- Consumes: `useRota` (Task 3).
- Produces: `Aba { id: string; rotulo: string; conteudo: ReactNode }` e `Abas({ rotulo, abas, nome? })`. Aba ativa vive no parâmetro `nome` da URL (padrão `"aba"`); id inválido ou ausente cai na primeira aba. Só o conteúdo da aba ativa é montado (aba pesada não busca dado antes de abrir). Subabas = outro `<Abas nome="subaba" …>` dentro do conteúdo. Teclado: seta direita/esquerda move a seleção.

- [ ] **Step 1: Testes**

```tsx
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react"
import { beforeEach, describe, expect, it } from "vitest"
import { Abas } from "./Abas"

const abas = [
  { id: "um", rotulo: "Um", conteudo: <p>conteúdo um</p> },
  { id: "dois", rotulo: "Dois", conteudo: <p>conteúdo dois</p> },
]

describe("Abas", () => {
  beforeEach(() => { window.location.hash = "#/tela" })

  it("abre na primeira aba e só monta o conteúdo dela", () => {
    render(<Abas rotulo="Seções" abas={abas} />)
    expect(screen.getByRole("tab", { name: "Um" }).getAttribute("aria-selected")).toBe("true")
    expect(screen.getByText("conteúdo um")).toBeInTheDocument()
    expect(screen.queryByText("conteúdo dois")).not.toBeInTheDocument()
  })
  it("clicar numa aba troca o conteúdo e grava a escolha na URL", async () => {
    render(<Abas rotulo="Seções" abas={abas} />)
    fireEvent.click(screen.getByRole("tab", { name: "Dois" }))
    expect(await screen.findByText("conteúdo dois")).toBeInTheDocument()
    expect(window.location.hash).toBe("#/tela?aba=dois")
  })
  it("a URL manda: aba da query abre direto, e id inválido cai na primeira", async () => {
    window.location.hash = "#/tela?aba=dois"
    const { unmount } = render(<Abas rotulo="Seções" abas={abas} />)
    expect(screen.getByText("conteúdo dois")).toBeInTheDocument()
    unmount()
    window.location.hash = "#/tela?aba=nao_existe"
    render(<Abas rotulo="Seções" abas={abas} />)
    expect(screen.getByText("conteúdo um")).toBeInTheDocument()
  })
  it("seta direita seleciona a próxima aba", async () => {
    render(<Abas rotulo="Seções" abas={abas} />)
    fireEvent.keyDown(screen.getByRole("tab", { name: "Um" }), { key: "ArrowRight" })
    await waitFor(() => expect(screen.getByText("conteúdo dois")).toBeInTheDocument())
  })
  it("usa o nome do parâmetro pedido (subabas)", async () => {
    render(<Abas rotulo="Subseções" abas={abas} nome="subaba" />)
    fireEvent.click(screen.getByRole("tab", { name: "Dois" }))
    await act(async () => {})
    expect(window.location.hash).toBe("#/tela?subaba=dois")
  })
})
```

- [ ] **Step 2:** `npx vitest run src/kit/Abas.test.tsx` → FAIL.

- [ ] **Step 3: Implementar** (`kit/Abas.tsx`)

```tsx
import type { KeyboardEvent, ReactNode } from "react"
import { useRota } from "@/lib/rota"

export interface Aba { id: string; rotulo: string; conteudo: ReactNode }

/** Abas com a escolha na URL (`?aba=<id>`). Subabas: outro `Abas` com `nome="subaba"`. */
export function Abas({ rotulo, abas, nome = "aba" }: { rotulo: string; abas: Aba[]; nome?: string }) {
  const { params, mudarParams } = useRota()
  const ativa = abas.find((a) => a.id === params.get(nome)) ?? abas[0]

  const mover = (e: KeyboardEvent, passo: 1 | -1) => {
    e.preventDefault()
    const i = abas.findIndex((a) => a.id === ativa.id)
    mudarParams({ [nome]: abas[(i + passo + abas.length) % abas.length].id })
  }

  return (
    <div>
      <div role="tablist" aria-label={rotulo} className="flex flex-wrap gap-1 border-b" style={{ borderColor: "var(--borda)" }}>
        {abas.map((a) => (
          <button key={a.id} type="button" role="tab" id={`${nome}-${a.id}`} aria-selected={a.id === ativa.id}
                  aria-controls={`${nome}-painel`} tabIndex={a.id === ativa.id ? 0 : -1}
                  onClick={() => mudarParams({ [nome]: a.id })}
                  onKeyDown={(e) => { if (e.key === "ArrowRight") mover(e, 1); else if (e.key === "ArrowLeft") mover(e, -1) }}
                  className="px-3 py-2 text-sm"
                  style={a.id === ativa.id ? { fontWeight: 600, borderBottom: "2px solid var(--cor-info)" } : { color: "var(--texto-suave)" }}>
            {a.rotulo}
          </button>
        ))}
      </div>
      <div role="tabpanel" id={`${nome}-painel`} aria-labelledby={`${nome}-${ativa.id}`} className="pt-4">
        {ativa.conteudo}
      </div>
    </div>
  )
}
```

- [ ] **Step 4:** `npx vitest run src/kit/Abas.test.tsx` → PASS; `npx tsc -b && npm run lint`.

- [ ] **Step 5: Commit**

```bash
git add web/src/kit/Abas.tsx web/src/kit/Abas.test.tsx
git commit -m "feat(web): abas e subabas com a escolha na URL

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

---

### Task 9: Kit — filtros com estado na URL

**Files:**
- Create: `web/src/kit/Filtros.tsx`, `web/src/kit/Filtros.test.tsx`

**Interfaces:**
- Consumes: `useRota` (Task 3).
- Produces:
  - `useFiltroUrl(nome: string, padrao: string): [string, (valor: string) => void]` — valor atual da query; gravar o valor padrão remove a chave da URL.
  - `FiltroSelecao({ nome, rotulo, opcoes: { valor: string; rotulo: string }[], padrao })` — `<select>` ligado à URL.
  - `FiltroBusca({ nome, rotulo, atrasoMs? = 250 })` — caixa de busca; grava na URL após `atrasoMs` sem digitar (campo não controlado: o texto digitado nunca é sobrescrito; voltar no histórico não reescreve o campo).

- [ ] **Step 1: Testes**

```tsx
import { act, fireEvent, render, renderHook, screen, waitFor } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { FiltroBusca, FiltroSelecao, useFiltroUrl } from "./Filtros"

beforeEach(() => { window.location.hash = "#/tela" })
afterEach(() => vi.useRealTimers())

describe("useFiltroUrl", () => {
  it("usa o padrão sem parâmetro e grava mudanças na URL", async () => {
    const { result } = renderHook(() => useFiltroUrl("ano", "2026"))
    expect(result.current[0]).toBe("2026")
    act(() => result.current[1]("2025"))
    await waitFor(() => expect(result.current[0]).toBe("2025"))
    expect(window.location.hash).toBe("#/tela?ano=2025")
  })
  it("gravar o padrão limpa a chave", async () => {
    window.location.hash = "#/tela?ano=2025"
    const { result } = renderHook(() => useFiltroUrl("ano", "2026"))
    act(() => result.current[1]("2026"))
    await waitFor(() => expect(window.location.hash).toBe("#/tela"))
  })
})

describe("FiltroSelecao", () => {
  it("troca a opção e grava na URL", async () => {
    render(<FiltroSelecao nome="ano" rotulo="Ano" padrao="2026"
                          opcoes={[{ valor: "2026", rotulo: "2026" }, { valor: "2025", rotulo: "2025" }]} />)
    fireEvent.change(screen.getByLabelText("Ano"), { target: { value: "2025" } })
    await waitFor(() => expect(window.location.hash).toBe("#/tela?ano=2025"))
    expect((screen.getByLabelText("Ano") as HTMLSelectElement).value).toBe("2025")
  })
})

describe("FiltroBusca", () => {
  it("só grava na URL depois da pausa na digitação", () => {
    vi.useFakeTimers()
    render(<FiltroBusca nome="q" rotulo="Buscar" atrasoMs={250} />)
    const campo = screen.getByLabelText("Buscar") as HTMLInputElement
    fireEvent.change(campo, { target: { value: "al" } })
    act(() => { vi.advanceTimersByTime(100) })
    expect(window.location.hash).toBe("#/tela")
    fireEvent.change(campo, { target: { value: "alfa" } })
    act(() => { vi.advanceTimersByTime(250) })
    expect(window.location.hash).toBe("#/tela?q=alfa")
    expect(campo.value).toBe("alfa")
  })
})
```

- [ ] **Step 2:** `npx vitest run src/kit/Filtros.test.tsx` → FAIL.

- [ ] **Step 3: Implementar** (`kit/Filtros.tsx`)

```tsx
import { useCallback, useEffect, useRef } from "react"
import { useRota } from "@/lib/rota"

export function useFiltroUrl(nome: string, padrao: string): [string, (valor: string) => void] {
  const { params, mudarParams } = useRota()
  const valor = params.get(nome) ?? padrao
  const gravar = useCallback(
    (novo: string) => mudarParams({ [nome]: novo === padrao ? null : novo }),
    [mudarParams, nome, padrao],
  )
  return [valor, gravar]
}

const estiloCampo = { borderColor: "var(--borda)", background: "var(--cartao)", color: "var(--texto)" } as const

export function FiltroSelecao({ nome, rotulo, opcoes, padrao }: {
  nome: string; rotulo: string; opcoes: { valor: string; rotulo: string }[]; padrao: string
}) {
  const [valor, gravar] = useFiltroUrl(nome, padrao)
  return (
    <label className="flex flex-col gap-1 text-xs" style={{ color: "var(--texto-suave)" }}>
      {rotulo}
      <select value={valor} onChange={(e) => gravar(e.target.value)} className="rounded-md border px-2 py-1.5 text-sm" style={estiloCampo}>
        {opcoes.map((o) => <option key={o.valor} value={o.valor}>{o.rotulo}</option>)}
      </select>
    </label>
  )
}

export function FiltroBusca({ nome, rotulo, atrasoMs = 250 }: { nome: string; rotulo: string; atrasoMs?: number }) {
  const [inicial, gravar] = useFiltroUrl(nome, "")
  const relogio = useRef<ReturnType<typeof setTimeout> | undefined>(undefined)
  useEffect(() => () => clearTimeout(relogio.current), [])
  return (
    <label className="flex flex-col gap-1 text-xs" style={{ color: "var(--texto-suave)" }}>
      {rotulo}
      <input type="search" defaultValue={inicial} className="rounded-md border px-2 py-1.5 text-sm" style={estiloCampo}
             onChange={(e) => {
               const texto = e.target.value
               clearTimeout(relogio.current)
               relogio.current = setTimeout(() => gravar(texto), atrasoMs)
             }} />
    </label>
  )
}
```

- [ ] **Step 4:** `npx vitest run src/kit/Filtros.test.tsx` → PASS; `npx tsc -b && npm run lint`.

- [ ] **Step 5: Commit**

```bash
git add web/src/kit/Filtros.tsx web/src/kit/Filtros.test.tsx
git commit -m "feat(web): filtros de selecao e busca com estado na URL

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

---

### Task 10: Kit — gráficos genéricos (barras, linha, pizza, dispersão)

**Files:**
- Create: `web/src/test/recharts.ts`, `web/src/kit/GraficoBarras.tsx`, `GraficoLinha.tsx`, `GraficoPizza.tsx`, `GraficoDispersao.tsx`, `web/src/kit/Graficos.test.tsx`

**Interfaces:**
- Consumes: `TooltipMoeda` com `formatar` (Task 4), `useMenosMovimento`, `corCategoria`, `moeda`, `moedaCompacta`.
- Produces (todos desligam a animação com `useMenosMovimento`, usam `TooltipMoeda` e a paleta `corCategoria(i)`; sem dados mostram "Sem dados para mostrar."; o contêiner tem `role="img"` e `aria-label={rotulo}`):
  - `interface Serie { chave: string; nome: string; cor?: string }`
  - `GraficoBarras({ rotulo, dados, categoria, series, formatar?, formatarEixo?, empilhado?, altura? })`
  - `GraficoLinha({ rotulo, dados, categoria, series, formatar?, formatarEixo?, altura? })`
  - `GraficoPizza({ rotulo, dados: { nome: string; valor: number; cor?: string | null }[], formatar?, rosca?, altura? })`
  - `GraficoDispersao({ rotulo, pontos: { x: number; y: number; nome?: string }[], rotuloX, rotuloY, formatar?, formatarEixo?, altura? })`
  - `dados` das barras/linha: `Record<string, number | string | null>[]`. `formatar` (tooltip) padrão `moeda`; `formatarEixo` padrão `moedaCompacta`; `altura` padrão 300.
- Helper de teste: `comContainerFixo(recharts)` troca `ResponsiveContainer` por contêiner 640×300 (jsdom não mede layout).

- [ ] **Step 1: Helper de teste** — `web/src/test/recharts.ts`

```ts
import { cloneElement, isValidElement, type ReactElement } from "react"

// jsdom não mede layout: o ResponsiveContainer ficaria com largura 0 e nada seria desenhado.
export function comContainerFixo<T extends object>(recharts: T): T {
  return {
    ...recharts,
    ResponsiveContainer: ({ children }: { children: ReactElement }) =>
      isValidElement(children)
        ? cloneElement(children as ReactElement<{ width?: number; height?: number }>, { width: 640, height: 300 })
        : null,
  }
}
```

- [ ] **Step 2: Testes** — `kit/Graficos.test.tsx`

```tsx
import { render, screen } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"
import { GraficoBarras } from "./GraficoBarras"
import { GraficoDispersao } from "./GraficoDispersao"
import { GraficoLinha } from "./GraficoLinha"
import { GraficoPizza } from "./GraficoPizza"

vi.mock("recharts", async (original) => {
  const { comContainerFixo } = await import("@/test/recharts")
  return comContainerFixo(await original<typeof import("recharts")>())
})

afterEach(() => vi.unstubAllGlobals())

// Pede menos movimento: sem animação o SVG final aparece já no primeiro render.
const semAnimacao = () =>
  vi.stubGlobal("matchMedia", vi.fn().mockReturnValue({ matches: true, addEventListener: vi.fn(), removeEventListener: vi.fn() }))

const dados = [
  { mes: "Jan", receitas: 100, despesas: 40 },
  { mes: "Fev", receitas: 120, despesas: 60 },
  { mes: "Mar", receitas: 90, despesas: 70 },
]
const series = [{ chave: "receitas", nome: "Receitas" }, { chave: "despesas", nome: "Despesas" }]

describe("gráficos genéricos do kit", () => {
  it("barras: uma barra por categoria e por série, com rótulo acessível", () => {
    semAnimacao()
    const { container } = render(<GraficoBarras rotulo="Receitas e despesas" dados={dados} categoria="mes" series={series} />)
    expect(screen.getByRole("img", { name: "Receitas e despesas" })).toBeInTheDocument()
    expect(container.querySelectorAll(".recharts-bar-rectangle").length).toBe(6)
  })
  it("linha: uma linha por série", () => {
    semAnimacao()
    const { container } = render(<GraficoLinha rotulo="Evolução" dados={dados} categoria="mes" series={series} />)
    expect(container.querySelectorAll(".recharts-line").length).toBe(2)
  })
  it("pizza: uma fatia por item", () => {
    semAnimacao()
    const { container } = render(
      <GraficoPizza rotulo="Classes" dados={[{ nome: "A", valor: 60 }, { nome: "B", valor: 40, cor: "#123456" }]} />,
    )
    expect(container.querySelectorAll(".recharts-pie-sector").length).toBe(2)
  })
  it("dispersão: um ponto por par", () => {
    semAnimacao()
    const { container } = render(
      <GraficoDispersao rotulo="Risco x retorno" rotuloX="Risco" rotuloY="Retorno"
                        pontos={[{ x: 1, y: 2 }, { x: 2, y: 3 }, { x: 3, y: 1 }]} />,
    )
    expect(container.querySelectorAll(".recharts-scatter-symbol").length).toBe(3)
  })
  it("sem dados, todos dizem que não há dados", () => {
    render(<GraficoBarras rotulo="a" dados={[]} categoria="mes" series={series} />)
    render(<GraficoLinha rotulo="b" dados={[]} categoria="mes" series={series} />)
    render(<GraficoPizza rotulo="c" dados={[]} />)
    render(<GraficoDispersao rotulo="d" pontos={[]} rotuloX="x" rotuloY="y" />)
    expect(screen.getAllByText("Sem dados para mostrar.")).toHaveLength(4)
  })
})
```

Se um seletor `.recharts-*` não existir no Recharts 3 instalado, inspecione `container.innerHTML`, corrija o seletor para o equivalente real e **mantenha** a contagem exata; não troque por uma asserção mais fraca.

- [ ] **Step 3:** `npx vitest run src/kit/Graficos.test.tsx` → FAIL (módulos não existem).

- [ ] **Step 4: Implementar**

`kit/GraficoBarras.tsx`:

```tsx
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts"
import { useMenosMovimento } from "@/hooks/useMenosMovimento"
import { moeda, moedaCompacta } from "@/lib/format"
import { corCategoria } from "@/lib/tons"
import { TooltipMoeda } from "./TooltipMoeda"

export interface Serie { chave: string; nome: string; cor?: string }

interface Props {
  rotulo: string
  dados: Record<string, number | string | null>[]
  categoria: string
  series: Serie[]
  formatar?: (v: number | null) => string
  formatarEixo?: (v: number) => string
  empilhado?: boolean
  altura?: number
}

export function GraficoBarras({ rotulo, dados, categoria, series, formatar = moeda, formatarEixo = moedaCompacta, empilhado = false, altura = 300 }: Props) {
  const menosMovimento = useMenosMovimento()
  if (dados.length === 0) return <p style={{ color: "var(--texto-suave)" }}>Sem dados para mostrar.</p>
  return (
    <div role="img" aria-label={rotulo} style={{ height: altura }}>
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={dados}>
          <CartesianGrid strokeDasharray="3 3" stroke="var(--borda)" />
          <XAxis dataKey={categoria} stroke="var(--texto-suave)" />
          <YAxis stroke="var(--texto-suave)" tickFormatter={formatarEixo} />
          <Tooltip content={<TooltipMoeda formatar={formatar} />} />
          <Legend />
          {series.map((s, i) => (
            <Bar key={s.chave} dataKey={s.chave} name={s.nome} fill={s.cor ?? corCategoria(i)}
                 stackId={empilhado ? "pilha" : undefined} isAnimationActive={!menosMovimento} />
          ))}
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}
```

`kit/GraficoLinha.tsx`: mesma estrutura, trocando `BarChart`/`Bar` por `LineChart`/`Line` (`<Line key dataKey name stroke={s.cor ?? corCategoria(i)} dot={false} strokeWidth={2} isAnimationActive={!menosMovimento} />`), sem `empilhado`; importa `Serie` de `./GraficoBarras`.

`kit/GraficoPizza.tsx`:

```tsx
import { Cell, Legend, Pie, PieChart, ResponsiveContainer, Tooltip } from "recharts"
import { useMenosMovimento } from "@/hooks/useMenosMovimento"
import { moeda } from "@/lib/format"
import { corCategoria } from "@/lib/tons"
import { TooltipMoeda } from "./TooltipMoeda"

interface Fatia { nome: string; valor: number; cor?: string | null }
interface Props { rotulo: string; dados: Fatia[]; formatar?: (v: number | null) => string; rosca?: boolean; altura?: number }

export function GraficoPizza({ rotulo, dados, formatar = moeda, rosca = true, altura = 300 }: Props) {
  const menosMovimento = useMenosMovimento()
  if (dados.length === 0) return <p style={{ color: "var(--texto-suave)" }}>Sem dados para mostrar.</p>
  return (
    <div role="img" aria-label={rotulo} style={{ height: altura }}>
      <ResponsiveContainer width="100%" height="100%">
        <PieChart>
          <Pie data={dados} dataKey="valor" nameKey="nome" innerRadius={rosca ? "55%" : 0} outerRadius="85%"
               isAnimationActive={!menosMovimento}>
            {dados.map((f, i) => <Cell key={f.nome} fill={f.cor ?? corCategoria(i)} stroke="var(--cartao)" />)}
          </Pie>
          <Tooltip content={<TooltipMoeda formatar={formatar} />} />
          <Legend />
        </PieChart>
      </ResponsiveContainer>
    </div>
  )
}
```

`kit/GraficoDispersao.tsx`:

```tsx
import { CartesianGrid, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis } from "recharts"
import { useMenosMovimento } from "@/hooks/useMenosMovimento"
import { decimal } from "@/lib/format"
import { corCategoria } from "@/lib/tons"
import { TooltipMoeda } from "./TooltipMoeda"

interface Ponto { x: number; y: number; nome?: string }
interface Props {
  rotulo: string
  pontos: Ponto[]
  rotuloX: string
  rotuloY: string
  formatar?: (v: number | null) => string
  formatarEixo?: (v: number) => string
  altura?: number
}

export function GraficoDispersao({ rotulo, pontos, rotuloX, rotuloY, formatar = decimal, formatarEixo = decimal, altura = 300 }: Props) {
  const menosMovimento = useMenosMovimento()
  if (pontos.length === 0) return <p style={{ color: "var(--texto-suave)" }}>Sem dados para mostrar.</p>
  return (
    <div role="img" aria-label={rotulo} style={{ height: altura }}>
      <ResponsiveContainer width="100%" height="100%">
        <ScatterChart>
          <CartesianGrid strokeDasharray="3 3" stroke="var(--borda)" />
          <XAxis type="number" dataKey="x" name={rotuloX} stroke="var(--texto-suave)" tickFormatter={formatarEixo} />
          <YAxis type="number" dataKey="y" name={rotuloY} stroke="var(--texto-suave)" tickFormatter={formatarEixo} />
          <Tooltip cursor={{ strokeDasharray: "3 3" }} content={<TooltipMoeda formatar={formatar} />} />
          <Scatter data={pontos} fill={corCategoria(0)} isAnimationActive={!menosMovimento} />
        </ScatterChart>
      </ResponsiveContainer>
    </div>
  )
}
```

- [ ] **Step 5:** `npx vitest run src/kit/Graficos.test.tsx` → PASS; depois `npx tsc -b && npm run lint && npm test && npm run build`.

- [ ] **Step 6: Commit**

```bash
git add web/src/test/recharts.ts web/src/kit/Grafico*.tsx web/src/kit/Graficos.test.tsx
git commit -m "feat(web): graficos genericos do kit (barras, linha, pizza, dispersao)

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

---

### Task 11: Script único de desenvolvimento

**Files:**
- Create: `scripts/dev_web.py`, `tests/test_dev_web.py`

**Interfaces:**
- Produces: `scripts.dev_web.comandos(python: str | None = None, npm: str | None = None) -> list[tuple[str, list[str], Path]]` — `(nome, comando, pasta)` da API (`<python> -m api.main`, na raiz) e do front (`<npm> run dev`, em `web/`); `main() -> int` (sobe os dois, espera, derruba os dois no Ctrl+C ou quando um morrer).

- [ ] **Step 1: Teste**

```python
"""scripts/dev_web.py: sobe a API e o front juntos, sem abrir nada para fora."""
from __future__ import annotations

from pathlib import Path

from scripts import dev_web


def test_comandos_sobem_api_e_front_nas_pastas_certas():
    cmds = {nome: (cmd, pasta) for nome, cmd, pasta in dev_web.comandos(python="py-x", npm="npm-x")}
    assert set(cmds) == {"api", "web"}
    assert cmds["api"][0] == ["py-x", "-m", "api.main"]
    assert cmds["web"][0] == ["npm-x", "run", "dev"]
    assert (cmds["api"][1] / "api" / "main.py").is_file()
    assert (cmds["web"][1] / "package.json").is_file()


def test_nenhum_comando_troca_o_host():
    # O host vem de api.main.HOST e de web/vite.config.ts (127.0.0.1); o script não passa --host.
    for _nome, cmd, _pasta in dev_web.comandos():
        assert not any("host" in parte.lower() for parte in cmd)
    assert isinstance(dev_web.RAIZ, Path)
```

Run: `py -3.12 -m pytest tests/test_dev_web.py -q` → FAIL (módulo não existe). (Se `scripts` não for pacote, `ls scripts/__init__.py`; o resto dos testes do repositório já importa de `scripts.…`, então siga o mesmo padrão.)

- [ ] **Step 2: Implementar** (`scripts/dev_web.py`)

```python
"""Sobe a API (127.0.0.1:8000) e o front (127.0.0.1:5173) juntos.

Uso:  py -3.12 scripts/dev_web.py      Ctrl+C derruba os dois.
Para dados de demonstração:  $env:MOCK_MODE = "true"  antes de rodar.
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
WEB = RAIZ / "web"


def comandos(python: str | None = None, npm: str | None = None) -> list[tuple[str, list[str], Path]]:
    py = python or sys.executable
    gerenciador = npm or ("npm.cmd" if os.name == "nt" else "npm")
    return [
        ("api", [py, "-m", "api.main"], RAIZ),
        ("web", [gerenciador, "run", "dev"], WEB),
    ]


def main() -> int:
    processos: list[subprocess.Popen] = []
    codigo = 0
    try:
        for nome, cmd, pasta in comandos():
            print(f"[{nome}] {' '.join(cmd)}", flush=True)
            processos.append(subprocess.Popen(cmd, cwd=pasta))
        print("Abra http://127.0.0.1:5173  (Ctrl+C para parar)", flush=True)
        while all(p.poll() is None for p in processos):
            time.sleep(0.5)
        codigo = next((p.returncode for p in processos if p.returncode not in (None, 0)), 1)
    except KeyboardInterrupt:
        codigo = 0
    finally:
        for p in processos:
            if p.poll() is None:
                p.terminate()
        for p in processos:
            try:
                p.wait(timeout=10)
            except subprocess.TimeoutExpired:
                p.kill()
    return codigo


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 3:** `py -3.12 -m pytest tests/test_dev_web.py -q` → PASS; `py -3.12 -m ruff check scripts/dev_web.py tests/test_dev_web.py`.

- [ ] **Step 4: Commit**

```bash
git add scripts/dev_web.py tests/test_dev_web.py
git commit -m "feat: script unico para subir API e front em 127.0.0.1

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

---

### Task 12: CI do front

**Files:**
- Modify: `.github/workflows/tests.yml` (novo job `web`, depois do job `pytest`)

**Interfaces:** nenhuma de código. O job `pytest` não muda.

- [ ] **Step 1: Conferir pré-requisitos**

Run: `ls web/package-lock.json` (precisa existir para `npm ci`) e `node --version` (o job usa a mesma major do desenvolvimento; o piloto usa Vite 8 / vitest 5, que pedem Node ≥ 20.19 — o job fixa 22).

- [ ] **Step 2: Acrescentar o job** ao final do arquivo, no mesmo nível de `pytest:` dentro de `jobs:`

```yaml
  web:
    name: web (front React)
    runs-on: ubuntu-latest
    timeout-minutes: 15
    defaults:
      run:
        working-directory: web
    steps:
      - name: Checkout
        uses: actions/checkout@v4
      - name: Configurar Node
        uses: actions/setup-node@v4
        with:
          node-version: "22"
          cache: npm
          cache-dependency-path: web/package-lock.json
      - name: Instalar dependências
        run: npm ci
      - name: Tipos
        run: npx tsc -b
      - name: Lint
        run: npm run lint
      - name: Testes
        run: npm test
      - name: Build
        run: npm run build
```

- [ ] **Step 3: Validar o YAML localmente**

Run: `py -3.12 -c "import yaml,sys; d=yaml.safe_load(open('.github/workflows/tests.yml',encoding='utf-8')); print(sorted(d['jobs']))"`
Expected: `['pytest', 'web']`.
Run: `cd web && npm ci && npx tsc -b && npm run lint && npm test && npm run build` → verde (é o que o CI vai rodar).

- [ ] **Step 4: Commit**

```bash
git add .github/workflows/tests.yml
git commit -m "ci: job do front (tsc, lint, vitest, build)

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

---

### Task 13: Documentação e verificação final

**Files:**
- Create: `docs/app4_web_nova_tela.md`, `docs/app4_web_conferencia.md`
- Modify: `web/README.md`

**Interfaces:** nenhuma de código.

- [ ] **Step 1: `docs/app4_web_nova_tela.md`** — receita curta, com estes passos (escreva o texto completo; sem "a definir"):

  1. **Conta em `core/`**: se a view faz conta própria, ela sobe para `core/` sem Streamlit; view e API chamam a mesma função (regra "gêmeos"); acrescente um teste de identidade (modelo: `tests/test_api_equivalencia_streamlit.py`).
  2. **Montador do JSON** em `api/<tela>_payload.py`: número bruto, tom decidido em Python, fonte que falha em `avisos`, falha da fonte base como `TelaIndisponivel` (→ 503).
  3. **Roteador** em `api/telas/<tela>.py` (`APIRouter(prefix="/api")`, só GET) e uma linha em `api.main.ROTEADORES`. Teste HTTP no modelo de `tests/test_api_dashboard_http.py` (monkeypatch no módulo do roteador).
  4. **Tipos** da resposta em `web/src/telas/<tela>/` e função de busca com `buscarJson<T>("/api/<tela>")`.
  5. **Tela** em `web/src/telas/<tela>/Tela.tsx` sobre `CarregaDados` + componentes do `kit/` (`Abas`, `Tabela`, `Filtros`, `Grafico*`, `KpiCard`, `SeloFonte`, `Avisos`). Formato pt-BR só por `lib/format.ts`; nenhuma regra financeira em TypeScript.
  6. **Registro**: trocar `Componente: null` pelo componente da tela em `web/src/telas/registro.ts` (o id e o rótulo já existem e são espelho de `app.py::_ROTAS`).
  7. **Conferência lado a lado** com o Streamlit (roteiro em `docs/app4_web_conferencia.md`) e PR em rascunho até o CI passar.
  8. **Configurações**: enquanto o Streamlit for o menu oficial, as três abas não mudam; diga isso no PR.

- [ ] **Step 2: `docs/app4_web_conferencia.md`** — roteiro de conferência lado a lado, com:
  - preparo: Streamlit (`streamlit run app.py`) e web (`py -3.12 scripts/dev_web.py`) abertos lado a lado, mesmo usuário e mesmo `.env`;
  - tabela de conferência por tela (colunas: Número/elemento · Streamlit · Web · Igual?) com as linhas do Dashboard Geral (cada KPI, histórico de 6 meses, categorias do ano, ano a ano, raio-X) — células em branco para preencher, **sem números reais no repositório**;
  - ação medida nas duas versões: clicar em trocar período/aba; anotar o tempo até a tela responder (cronômetro do navegador, 3 repetições, mediana);
  - registro do resultado fora do repositório (os valores reais não entram no PR).

- [ ] **Step 3: `web/README.md`** — substituir a seção "Rodar" por: `py -3.12 scripts/dev_web.py` (sobe API e front; `MOCK_MODE` para demonstração), abrir http://127.0.0.1:5173; manter "Testes" acrescentando `npx tsc -b`, `npm run lint`, `npm run build`; apontar para `docs/app4_web_nova_tela.md`; trocar o título para "App4 web" e dizer que o Dashboard Geral é a primeira tela de nove (as outras mostram "em breve" até serem migradas).

- [ ] **Step 4: Verificação final (tudo, não só o que mudou)**

```bash
py -3.12 -m pytest tests -q
py -3.12 -m ruff check api scripts/dev_web.py tests/test_api_comum.py tests/test_api_dashboard_http.py tests/test_dev_web.py tests/test_web_rotas_espelham_app.py
cd web && npx tsc -b && npm run lint && npm test && npm run build
```
Expected: tudo verde. Se `tests/test_configuracoes_sincronizadas.py` ou outro guarda do repositório falhar por causa de arquivo novo, leia o motivo e corrija; não desligue a guarda.

- [ ] **Step 5: Conferência no navegador (dados sintéticos)**

Rodar `$env:MOCK_MODE = "true"; py -3.12 scripts/dev_web.py`, abrir http://127.0.0.1:5173 e conferir:
  - abre em "📊 Dashboard Geral" com KPIs e gráficos; menu mostra as 9 telas;
  - clicar em outra tela mostra "Em breve…" e a URL vira `#/<id>`; voltar (←) retorna ao Dashboard;
  - botão de tema alterna claro/escuro e o escolhido persiste ao recarregar;
  - sem erros no console (`read_console_messages`).
  Tirar uma captura de tela do Dashboard no menu novo.

- [ ] **Step 6: Commit**

```bash
git add docs/app4_web_nova_tela.md docs/app4_web_conferencia.md web/README.md
git commit -m "docs: receita de tela nova e roteiro de conferencia do app web

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

---

## Self-Review

**Cobertura do spec (etapa 1):**
- Casca (rotas, menu com os mesmos nomes, tema/`useMenosMovimento` no nível do app, estados padrão) → Tasks 3, 5, 6. `useMenosMovimento` já é hook de app consumido pelos gráficos do kit; o tema agora mora na casca.
- Kit (tabela, abas/subabas, filtros na URL, KPI com tom, barras/linha/pizza/dispersão, aviso/ressalva, selo de fonte/frescor) → Tasks 4, 7, 8, 9, 10.
- API (`main` registra roteadores, `/api/dashboard` vira roteador sem mudar contrato, 503 padrão, `avisos`) → Task 1. `avisos` já faz parte do payload do piloto.
- Equivalência (teste de identidade e de contrato por tela; roteiro lado a lado) → Task 1 (contrato do Dashboard intocado, testes existentes seguem verdes), Task 6 (guarda do menu), Task 13 (roteiro).
- Desenvolvimento (script único, CI do front como job separado) → Tasks 11, 12.
- Critérios de aceite (Dashboard no novo menu com os mesmos números; kit testado; `npm test`/`tsc -b`/build/pytest/ruff; doc "como criar tela nova") → Tasks 6, 7–10, 13.

**Mudanças em relação ao spec** (o spec é emendado junto com este plano): (1) o menu do Streamlit é uma lista plana, sem seções "Visão/Finanças/…": a casca espelha a lista plana de `app.py::_ROTAS`; (2) "cache curto por rota" e "seleção de fonte numa função só" saem da etapa 1 por YAGNI — nenhuma tela migrada precisa deles ainda; entram na primeira etapa que os exigir; (3) o total da `Tabela` vem da API, para não pôr conta financeira no TypeScript.

**Varredura de placeholders:** nenhuma etapa sem código ou comando; o texto dos dois documentos da Task 13 é descrito por tópicos fechados (passos e colunas), não por "a definir".

**Consistência de tipos:** `Serie` (Task 10) exportada por `GraficoBarras` e reusada por `GraficoLinha`; `TelaDef` (Task 6) usada por `Menu`; `Valor`/`Coluna` (Task 7) só dentro de `Tabela`; `TooltipMoeda.formatar` (Task 4) consumida na Task 10; `useRota().mudarParams` (Task 3) consumida em Tasks 8 e 9; `buscarJson` (Task 2) usada por `buscarDashboard` e documentada na receita (Task 13).
