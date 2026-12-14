import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"
import type { ItemRestricao, Restricoes } from "./tipos"
import { RestricoesApp } from "./RestricoesApp"

// Fila 100% sintética (repositório público).
const item = (p: Partial<ItemRestricao>): ItemRestricao => ({
  impressao: "x", tela: "Tela A", natureza: "Restrição", tom: "warning", status: "aberta", status_rotulo: "Pendente",
  situacao: "🔴 Pendente", mensagem: "Sem dado de teste.", mensagem_partes: [{ texto: "Sem dado de teste.", negrito: false }],
  entidade: "", modulo: "views.tela_a", codigo: "tela.a.sem_dado", ocorrencias: 3, ocorrencias_14d: 2,
  primeira_vez: "01/12/2026 09:00", ultima_vez: "10/12/2026 09:00", reincidente: false, contexto: "",
  pr_url: "", nota_triagem: "", ...p,
})

const r1 = item({
  impressao: "r1", entidade: "AAAA3", reincidente: true, contexto: "janela=12",
  mensagem: "Falta o preço de teste.",
  mensagem_partes: [{ texto: "Falta ", negrito: false }, { texto: "o preço", negrito: true }, { texto: " de teste.", negrito: false }],
  nota_triagem: "Nota sintética.",
})
const e1 = item({
  impressao: "e1", tela: "Tela B", natureza: "Erro", tom: "danger", status: "em_pr", status_rotulo: "Correção em PR",
  situacao: "🟣 Correção em PR", mensagem: "<b>não é HTML</b>", mensagem_partes: [{ texto: "<b>não é HTML</b>", negrito: false }],
  codigo: "", modulo: "", pr_url: "https://example.test/pr/1",
})
const d1 = item({ impressao: "d1", natureza: "Detalhe técnico", tom: "info", status: "legitima", status_rotulo: "Aceita",
                  situacao: "🟢 Aceita", codigo: "tela.a.detalhe" })

const ABERTO = "Em aberto (Pendente, Em análise, Correção em PR)"
const base: Omit<Restricoes, "itens" | "filtro"> = {
  fontes: [{ nome: "log local", estado: "ok", ok: true }, { nome: "nuvem", estado: "indisponivel: OperationalError", ok: false }],
  lido_em: "13/12/2026 10:00",
  cache_min: 5,
  cards: [
    { rotulo: "Restrições pendentes", valor: 1, texto: "Falta dado.", tom: "warning" },
    { rotulo: "Erros pendentes", valor: 1, texto: "Exceção.", tom: "danger" },
    { rotulo: "Detalhes técnicos", valor: 1, texto: "Informativo.", tom: "info" },
    { rotulo: "Reincidentes", valor: 1, texto: "Voltaram.", tom: "danger" },
  ],
  filtros: {
    naturezas: [{ rotulo: "Restrição e Erro", valores: ["Restrição", "Erro"] }, { rotulo: "Detalhe técnico", valores: ["Detalhe técnico"] },
                { rotulo: "Todas", valores: [] }],
    situacoes: [{ rotulo: ABERTO, valores: ["aberta", "incerta", "em_pr"] }, { rotulo: "Aceita", valores: ["legitima"] },
                { rotulo: "Todas", valores: [] }],
    telas: ["Todas", "Tela A", "Tela B"],
  },
  total: 3,
}

/** Servidor falso: devolve a fila que a API filtraria e guarda cada URL pedida. */
function servidor(responder: (q: URLSearchParams) => ItemRestricao[],
                  extra: Partial<Restricoes> | ((n: number) => Partial<Restricoes>) = {}) {
  const pedidos: URL[] = []
  vi.stubGlobal("fetch", vi.fn(async (entrada: string) => {
    const url = new URL(entrada)
    pedidos.push(url)
    const q = url.searchParams
    const filtro = { natureza: q.get("natureza") ?? "Restrição e Erro", situacao: q.get("situacao") ?? ABERTO,
                     tela: q.get("tela") ?? "Todas", busca: q.get("busca") ?? "" }
    const mais = typeof extra === "function" ? extra(pedidos.length) : extra
    return new Response(JSON.stringify({ ...base, ...mais, filtro, itens: responder(q) }), { status: 200 })
  }))
  return pedidos
}

afterEach(() => { vi.unstubAllGlobals(); vi.useRealTimers() })

describe("🧭 Restrições (só leitura)", () => {
  it("mostra fontes, contagens e a fila padrão com a ficha do primeiro item", async () => {
    const pedidos = servidor(() => [r1, e1])
    render(<RestricoesApp />)
    const tabela = await screen.findByRole("table")
    expect(pedidos[0].pathname).toBe("/api/configuracoes/restricoes")
    expect(pedidos[0].search).toBe("")

    const estado = screen.getByTestId("restricoes-estado")
    expect(within(estado).getByText("indisponivel: OperationalError")).toBeInTheDocument()
    expect(within(estado).getByText("5 min")).toBeInTheDocument()
    expect(screen.getByTestId("kpi-restricoes-0")).toHaveTextContent("Restrições pendentes1")
    expect(screen.getByText("3 no log")).toBeInTheDocument()
    expect(screen.getByText("2 de 3 registros.")).toBeInTheDocument()

    expect(within(tabela).getAllByRole("columnheader").map((c) => c.textContent))
      .toEqual(["!", "Tela", "Natureza", "Situação", "Mensagem", "Ativo", "Vezes (14d)", "Última vez"])
    const linhas = within(tabela).getAllByRole("row").slice(1)
    expect(linhas[0]).toHaveTextContent("⚠")
    expect(linhas[0]).toHaveAttribute("aria-selected", "true")

    const ficha = screen.getByTestId("restricoes-ficha")
    expect(within(ficha).getByText("o preço").tagName).toBe("STRONG")
    expect(ficha).toHaveTextContent("3 no total · 2 em 14 dias")
    expect(ficha).toHaveTextContent("AAAA3")
    expect(ficha).toHaveTextContent("Nota sintética.")
    expect(ficha).toHaveTextContent("reincidente")
    expect(screen.getByText(/continuam no modo legado \(Streamlit\)/)).toBeInTheDocument()
  })

  it("clicar numa linha troca a ficha; texto com HTML aparece como texto", async () => {
    servidor(() => [r1, e1])
    const { container } = render(<RestricoesApp />)
    fireEvent.click(await screen.findByRole("button", { name: "<b>não é HTML</b>" }))
    const ficha = screen.getByTestId("restricoes-ficha")
    expect(ficha).toHaveTextContent("https://example.test/pr/1")
    expect(ficha).toHaveTextContent("(sem código)")
    expect(ficha).not.toHaveTextContent("Ativo")
    expect(container.querySelector("b")).toBeNull()
  })

  it("cada filtro vai para a API, que filtra com a função do Streamlit", async () => {
    const pedidos = servidor((q) => (q.get("natureza") === "Detalhe técnico" ? [d1] : [r1, e1]))
    render(<RestricoesApp />)
    await screen.findByRole("table")
    fireEvent.change(screen.getByLabelText("Natureza"), { target: { value: "Detalhe técnico" } })
    expect(await screen.findByText("1 de 3 registros.")).toBeInTheDocument()
    const q = pedidos[pedidos.length - 1].searchParams
    expect(q.get("natureza")).toBe("Detalhe técnico")
    expect(q.get("situacao")).toBe(ABERTO)
    expect(q.get("tela")).toBe("Todas")
    fireEvent.change(screen.getByLabelText("Tela"), { target: { value: "Tela B" } })
    await screen.findByText("1 de 3 registros.")
    expect(pedidos[pedidos.length - 1].searchParams.get("tela")).toBe("Tela B")
  })

  it("a busca espera a digitação parar antes de pedir", async () => {
    const pedidos = servidor(() => [r1])
    render(<RestricoesApp />)
    await screen.findByRole("table")
    vi.useFakeTimers()
    const n = pedidos.length
    fireEvent.change(screen.getByLabelText("Buscar no texto ou no código"), { target: { value: "tel" } })
    fireEvent.change(screen.getByLabelText("Buscar no texto ou no código"), { target: { value: "tela.a" } })
    expect(pedidos.length).toBe(n)
    await act(async () => { vi.advanceTimersByTime(350) })
    vi.useRealTimers()
    await screen.findByRole("table")
    expect(pedidos.length).toBe(n + 1)
    expect(pedidos[pedidos.length - 1].searchParams.get("busca")).toBe("tela.a")
  })

  it("filtro sem resultado avisa que filtro estreito parece ausência de problema", async () => {
    servidor((q) => (q.get("tela") === "Tela B" ? [] : [r1]))
    render(<RestricoesApp />)
    await screen.findByRole("table")
    fireEvent.change(screen.getByLabelText("Tela"), { target: { value: "Tela B" } })
    expect(await screen.findByText(/filtro estreito parece ausência de problema/)).toBeInTheDocument()
    expect(screen.getByText("0 de 3 registros.")).toBeInTheDocument()
  })

  it("log vazio mostra que não há restrição registrada, sem filtros", async () => {
    servidor(() => [], { total: 0 })
    render(<RestricoesApp />)
    expect(await screen.findByText(/Nenhuma restrição registrada até agora\./)).toBeInTheDocument()
    expect(screen.queryByLabelText("Natureza")).toBeNull()
  })

  it("Recarregar pede a releitura, que só lê de novo", async () => {
    const pedidos = servidor(() => [r1])
    render(<RestricoesApp />)
    await screen.findByRole("table")
    fireEvent.click(screen.getByRole("button", { name: "↻ Recarregar" }))
    await screen.findByRole("table")
    expect(pedidos.some((u) => u.searchParams.get("recarregar") === "true")).toBe(true)
    expect(pedidos.every((u) => u.pathname === "/api/configuracoes/restricoes")).toBe(true)
  })

  it("Recarregar mantém o filtro escolhido e relê com ele", async () => {
    const pedidos = servidor((q) => (q.get("natureza") === "Detalhe técnico" ? [d1] : [r1, e1]))
    render(<RestricoesApp />)
    await screen.findByRole("table")
    fireEvent.change(screen.getByLabelText("Natureza"), { target: { value: "Detalhe técnico" } })
    await screen.findByText("1 de 3 registros.")
    fireEvent.click(screen.getByRole("button", { name: "↻ Recarregar" }))
    const q = pedidos[pedidos.length - 1].searchParams
    expect(q.get("recarregar")).toBe("true")
    expect(q.get("natureza")).toBe("Detalhe técnico")
    await waitFor(() => expect(screen.queryByText("Atualizando…")).toBeNull())
    expect(screen.getByLabelText("Natureza")).toHaveValue("Detalhe técnico")
    expect(screen.getByText("1 de 3 registros.")).toBeInTheDocument()
    // Só o pedido do botão relê; o próximo filtro volta a usar o cache.
    fireEvent.change(screen.getByLabelText("Tela"), { target: { value: "Tela A" } })
    await waitFor(() => expect(pedidos[pedidos.length - 1].searchParams.get("tela")).toBe("Tela A"))
    expect(pedidos[pedidos.length - 1].searchParams.get("recarregar")).toBeNull()
  })

  it("cards, fontes, opções e total vêm da mesma resposta que a fila", async () => {
    servidor(() => [r1, e1], (n) => (n === 1 ? {} : {
      total: 4, lido_em: "13/12/2026 10:06",
      cards: base.cards.map((c, i) => (i === 1 ? { ...c, valor: 2 } : c)),
      filtros: { ...base.filtros, telas: [...base.filtros.telas, "Tela C"] },
    }))
    render(<RestricoesApp />)
    await screen.findByText("2 de 3 registros.")
    fireEvent.change(screen.getByLabelText("Situação"), { target: { value: "Todas" } })
    expect(await screen.findByText("2 de 4 registros.")).toBeInTheDocument()
    expect(screen.getByTestId("kpi-restricoes-1")).toHaveTextContent("Erros pendentes2")
    expect(screen.getByText("4 no log")).toBeInTheDocument()
    expect(within(screen.getByTestId("restricoes-estado")).getByText("13/12/2026 10:06")).toBeInTheDocument()
    expect(within(screen.getByLabelText("Tela")).getByRole("option", { name: "Tela C" })).toBeInTheDocument()
  })

  it("falha depois da 1ª leitura mantém o painel e os filtros à mão", async () => {
    const pedidos = servidor(() => [r1, e1])
    render(<RestricoesApp />)
    await screen.findByRole("table")
    const ok = globalThis.fetch
    vi.stubGlobal("fetch", vi.fn(async (entrada: string) => {
      const url = new URL(entrada)
      if (url.searchParams.get("tela") === "Tela B") return new Response("{}", { status: 503 })
      return (ok as typeof fetch)(entrada)
    }))
    fireEvent.change(screen.getByLabelText("Tela"), { target: { value: "Tela B" } })
    expect(await screen.findByRole("alert")).toHaveTextContent("Não foi possível carregar")
    expect(screen.getByTestId("restricoes-estado")).toBeInTheDocument()
    fireEvent.change(screen.getByLabelText("Tela"), { target: { value: "Todas" } })
    await waitFor(() => expect(screen.queryByRole("alert")).toBeNull())
    expect(pedidos[pedidos.length - 1].searchParams.get("tela")).toBe("Todas")
    expect(screen.getByText("2 de 3 registros.")).toBeInTheDocument()
  })

  it("API fora do ar mostra o erro com nova tentativa", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({ detail: "Restrições indisponíveis (OperationalError)." }), { status: 503 })))
    render(<RestricoesApp />)
    expect(await screen.findByRole("alert")).toHaveTextContent("Restrições indisponíveis (OperationalError).")
  })
})
