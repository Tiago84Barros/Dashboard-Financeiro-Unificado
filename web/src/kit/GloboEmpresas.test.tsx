import { render, screen, waitFor } from "@testing-library/react"
import { afterEach, expect, test, vi } from "vitest"
import { GloboEmpresas } from "./GloboEmpresas"

vi.mock("./globo/GloboCena", () => ({
  default: (p: { ritmo: string; daCarteira: boolean; pontos: unknown[]; descricao: string }) => (
    <div role="img" aria-label={p.descricao}>{`${p.ritmo} ${p.daCarteira} ${p.pontos.length}`}</div>
  ),
}))

const DADO = {
  disponivel: true, gerado_em: "2026-01-01", fonte: "Fonte de teste", lugares: [["Alfa", 1, 2]], setores: ["S"],
  empresas: [["AAA3", "A", 0, 0], ["BBB3", "B", 0, 0]], sem_lugar: ["ZZZ3"],
}
const responder = (corpo: unknown, status = 200) => {
  const f = vi.fn(async () => new Response(JSON.stringify(corpo), { status }))
  vi.stubGlobal("fetch", f)
  return f
}
const com3d = () => {
  vi.stubGlobal("WebGL2RenderingContext", class {})
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue({ getExtension: () => null } as never)
}
afterEach(() => { vi.unstubAllGlobals(); vi.restoreAllMocks() })

test("sem 3D a tela fica como era e nada é buscado", () => {
  const f = responder(DADO)
  const { container } = render(<GloboEmpresas mercado="b3" fase="ocioso" />)
  expect(container).toBeEmptyDOMElement()
  expect(f).not.toHaveBeenCalled()
})

test("antes, durante e depois de gerar", async () => {
  com3d()
  responder(DADO)
  const { rerender } = render(<GloboEmpresas mercado="b3" fase="ocioso" />)
  expect(await screen.findByText("ocioso false 2")).toBeInTheDocument()
  expect(screen.getByText(/1 sem sede conhecida ficaram fora/)).toBeInTheDocument()
  rerender(<GloboEmpresas mercado="b3" fase="rodando" />)
  expect(screen.getByText("rodando false 2")).toBeInTheDocument()
  rerender(<GloboEmpresas mercado="b3" fase="pronto"
                          selecionadas={[{ ticker: "AAA3", peso: 1 }, { ticker: "ZZZ3", peso: 1 }]} />)
  expect(screen.getByText("pronto true 1")).toBeInTheDocument()
  expect(screen.getByText("Fora do globo, sem sede conhecida: ZZZ3.")).toBeInTheDocument()
  expect(screen.queryByText(/tamanho do ponto|linhas unem|lado a lado|Fonte/)).toBeNull()
})

test.each([[{ disponivel: false }, 200], [{ detail: "x" }, 500]])("sem dado não aparece: %o", async (corpo, status) => {
  com3d()
  const f = responder(corpo, status)
  const { container } = render(<GloboEmpresas mercado="fiis" fase="ocioso" />)
  await waitFor(() => expect(f).toHaveBeenCalled())
  await new Promise((r) => setTimeout(r, 20))
  expect(container).toBeEmptyDOMElement()
})

test("fundos: todos os estados de cada um, com a parte, e quem não tem imóvel é explicado", async () => {
  com3d()
  responder({
    ...DADO, lugares: [["Mato Grosso", 1, 2], ["São Paulo", 3, 4]],
    empresas: [["AAA11", "Fundo A", -1, 0, "Informe de 09/2026", [[0, 0.58], [1, null]]], ["BBB11", "Fundo B", -1, 1, "", [[1, 1]]]],
    sem_lugar: ["CCC11"],
  })
  render(<GloboEmpresas mercado="fiis" fase="pronto"
                        selecionadas={["AAA11", "BBB11", "CCC11"].map((ticker) => ({ ticker, peso: 1 / 3 }))} />)
  expect(await screen.findByText("pronto true 3")).toBeInTheDocument()
  expect(screen.getByText("2 fundos do portfólio, em 2 estados")).toBeInTheDocument()
  const a = screen.getByRole("listitem", { name: "AAA11" })
  expect(a).toHaveTextContent("Mato Grosso 58%")
  expect(a).toHaveTextContent("São Paulo")
  expect(a).not.toHaveTextContent("São Paulo 0%")
  expect(a).toHaveTextContent("sem estado informado 42%")
  expect(screen.getByRole("listitem", { name: "BBB11" })).toHaveTextContent(/São Paulo 100%$/)
  expect(screen.getByText(/Sem lugar informado: CCC11\./)).toBeInTheDocument()
})

test("fundos: lugar que não é imóvel do fundo vem dito na lista e na legenda", async () => {
  com3d()
  responder({
    ...DADO, lugares: [["Minas Gerais", 1, 2]],
    empresas: [["AAA11", "Fundo A", -1, 0, "d", [[0, 1]], "usinas de energia solar"], ["BBB11", "Fundo B", -1, 0, "", [[0, 1]]]],
  })
  render(<GloboEmpresas mercado="fiis" fase="pronto"
                        selecionadas={["AAA11", "BBB11"].map((ticker) => ({ ticker, peso: 0.5 }))} />)
  expect(await screen.findByRole("listitem", { name: "AAA11" })).toHaveTextContent("AAA11 usinas de energia solar: Minas Gerais 100%")
  expect(screen.getByRole("listitem", { name: "BBB11" })).toHaveTextContent(/^BBB11 imóveis do fundo: Minas Gerais 100%$/)
  expect(screen.getByText(/Nem todo ponto é imóvel do fundo/)).toBeInTheDocument()
})

const doMercado = (ticker: string, fonte: string) => ({
  ...DADO, fonte, empresas: [[ticker, ticker, 0, 0]], sem_lugar: [],
})
const porRota = (rotas: Record<string, unknown>) => vi.stubGlobal("fetch", vi.fn(async (u: string) => {
  const corpo = rotas[String(u).split("/").pop()!]
  return new Response(JSON.stringify(corpo ?? {}), { status: corpo ? 200 : 500 })
}))

test("global junta os três mercados", async () => {
  com3d()
  porRota({ eua: doMercado("AAA", "Fonte E"), b3: doMercado("BBB3", "Fonte B"), fiis: doMercado("CCC11", "Fonte F") })
  render(<GloboEmpresas mercado="global" fase="pronto"
                        selecionadas={["AAA", "BBB3", "CCC11", "ZZZ9"].map((ticker) => ({ ticker, peso: null }))} />)
  expect(await screen.findByText("pronto true 3")).toBeInTheDocument()
  expect(screen.getByText(/Fora do globo, sem lugar conhecido: ZZZ9/)).toBeInTheDocument()
  expect(screen.queryByText(/Não carregaram/)).toBeNull()
})

test("global com um mercado fora do ar mostra os outros e diz qual faltou", async () => {
  com3d()
  porRota({ eua: doMercado("AAA", "Fonte E"), b3: { disponivel: false } })
  render(<GloboEmpresas mercado="global" fase="rodando" />)
  expect(await screen.findByText("rodando false 1")).toBeInTheDocument()
  expect(screen.getByText(/Não carregaram os lugares de Empresas B3 e FIIs\./)).toBeInTheDocument()
})
