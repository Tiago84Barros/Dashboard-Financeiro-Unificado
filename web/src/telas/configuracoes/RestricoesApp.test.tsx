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
  pr_url: "", nota_triagem: "", decisao: "aberta", ...p,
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
                  situacao: "🟢 Aceita", codigo: "tela.a.detalhe", decisao: "legitima" })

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
  decisoes: [
    { status: "aberta", texto: "Pendente — texto de teste." },
    { status: "incerta", texto: "Em análise — texto de teste." },
    { status: "legitima", texto: "Aceita — texto de teste." },
    { status: "resolvida", texto: "Resolvida — texto de teste." },
  ],
}

const CLAUDE_CODE = "/api/configuracoes/restricoes/claude-code"
/** O pedido do atalho do Claude Code, sintético, para a impressão pedida. */
const claudeCode = (impressao: string) => ({
  impressao, pedido: `Pedido sintético do item ${impressao}.\n<<<\n<b>dado do log</b>\n>>>`,
  link_nova_sessao: `https://claude.example.test/code?prompt=${impressao}`,
  link_sessao_fixa: "https://claude.example.test/code/session_teste",
})

/** Servidor falso: devolve a fila que a API filtraria e guarda cada URL pedida da fila.
 *  O pedido do Claude Code tem rota própria e não entra em `pedidos`. */
function servidor(responder: (q: URLSearchParams) => ItemRestricao[],
                  extra: Partial<Restricoes> | ((n: number) => Partial<Restricoes>) = {}) {
  const pedidos: URL[] = []
  vi.stubGlobal("fetch", vi.fn(async (entrada: string) => {
    const url = new URL(entrada)
    if (url.pathname === CLAUDE_CODE) {
      return new Response(JSON.stringify(claudeCode(url.searchParams.get("impressao") ?? "")), { status: 200 })
    }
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

async function expandirFila() {
  fireEvent.click(await screen.findByRole("button", { name: /Fila de itens/, expanded: false }))
}

describe("🧭 Restrições", () => {
  it("mostra fontes, contagens e a fila padrão com a ficha do primeiro item", async () => {
    const pedidos = servidor(() => [r1, e1])
    render(<RestricoesApp />)
    expect(screen.queryByText(/Limitações de dado, erros e detalhes técnicos/)).toBeNull()
    const botao = await screen.findByRole("button", { name: /Fila de itens.*3 no log/, expanded: false })
    expect(screen.queryByRole("table")).toBeNull()
    expect(screen.queryByRole("searchbox")).toBeNull()
    await expandirFila()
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
    fireEvent.click(botao)
    expect(screen.queryByRole("table")).toBeNull()
    await expandirFila()
    expect(screen.getByRole("table")).toBe(tabela)
    expect(screen.queryByText(/Claude Code continua no modo legado/)).not.toBeInTheDocument()
  })

  it("Corrigir com o Claude Code: links em nova aba e o pedido do item escolhido, como texto", async () => {
    servidor(() => [r1, e1])
    const { container } = render(<RestricoesApp />)
    await expandirFila()
    const pedido = await screen.findByTestId("restricoes-pedido-claude")
    expect(pedido).toHaveTextContent("Pedido sintético do item r1.")
    expect(pedido).toHaveTextContent("<b>dado do log</b>")
    expect(container.querySelector("pre b")).toBeNull()
    const nova = screen.getByRole("link", { name: "Nova sessão com este item" })
    expect(nova).toHaveAttribute("href", "https://claude.example.test/code?prompt=r1")
    expect(nova).toHaveAttribute("target", "_blank")
    expect(nova).toHaveAttribute("rel", "noopener noreferrer")
    const fixa = screen.getByRole("link", { name: "Abrir a sessão do Claude Code" })
    expect(fixa).toHaveAttribute("href", "https://claude.example.test/code/session_teste")
    expect(fixa).toHaveAttribute("rel", "noopener noreferrer")

    fireEvent.click(screen.getByRole("button", { name: "<b>não é HTML</b>" }))
    await waitFor(() => expect(screen.getByTestId("restricoes-pedido-claude")).toHaveTextContent("Pedido sintético do item e1."))
    expect(screen.getByRole("link", { name: "Nova sessão com este item" })).toHaveAttribute("href", "https://claude.example.test/code?prompt=e1")
  })

  it("Recarregar remonta o pedido ao Claude Code: falha anterior é tentada de novo e o texto acompanha a fila", async () => {
    let chamadas = 0
    vi.stubGlobal("fetch", vi.fn(async (entrada: string) => {
      const url = new URL(entrada)
      if (url.pathname === CLAUDE_CODE) {
        chamadas += 1
        if (chamadas === 1) return new Response("{}", { status: 500 })
        return new Response(JSON.stringify({ ...claudeCode("r1"), pedido: `Pedido sintético, leitura ${chamadas}.` }), { status: 200 })
      }
      const filtro = { natureza: "Restrição e Erro", situacao: ABERTO, tela: "Todas", busca: "" }
      return new Response(JSON.stringify({ ...base, filtro, itens: [r1] }), { status: 200 })
    }))
    render(<RestricoesApp />)
    await expandirFila()
    expect(await screen.findByText(/Não deu para montar o pedido/)).toBeInTheDocument()
    fireEvent.click(screen.getByRole("button", { name: "↻ Recarregar" }))
    await waitFor(() => expect(screen.getByTestId("restricoes-pedido-claude")).toHaveTextContent("Pedido sintético, leitura 2."))
    fireEvent.click(screen.getByRole("button", { name: "↻ Recarregar" }))
    await waitFor(() => expect(screen.getByTestId("restricoes-pedido-claude")).toHaveTextContent("Pedido sintético, leitura 3."))
  })

  it("Copiar o pedido põe o texto na área de transferência; recusa vira aviso", async () => {
    servidor(() => [r1])
    const writeText = vi.fn().mockResolvedValueOnce(undefined).mockRejectedValueOnce(new Error("negado"))
    vi.stubGlobal("navigator", { ...navigator, clipboard: { writeText } })
    render(<RestricoesApp />)
    await expandirFila()
    await screen.findByTestId("restricoes-pedido-claude")
    fireEvent.click(screen.getByRole("button", { name: "Copiar o pedido" }))
    expect(await screen.findByText("Pedido copiado. Cole na sessão do Claude Code.")).toBeInTheDocument()
    expect(writeText).toHaveBeenCalledWith(claudeCode("r1").pedido)
    fireEvent.click(screen.getByRole("button", { name: "Copiar o pedido" }))
    expect(await screen.findByText(/O navegador não deixou copiar/)).toBeInTheDocument()
  })

  it("item fora da fila lida: o atalho mostra o erro da API e a ficha segue", async () => {
    vi.stubGlobal("fetch", vi.fn(async (entrada: string) => {
      const url = new URL(entrada)
      if (url.pathname === CLAUDE_CODE) {
        return new Response(JSON.stringify({ detail: "Item fora da fila lida. Recarregue a fila." }), { status: 404 })
      }
      const filtro = { natureza: "Restrição e Erro", situacao: ABERTO, tela: "Todas", busca: "" }
      return new Response(JSON.stringify({ ...base, filtro, itens: [r1] }), { status: 200 })
    }))
    render(<RestricoesApp />)
    await expandirFila()
    expect(await screen.findByText(/Não deu para montar o pedido/)).toBeInTheDocument()
    expect(screen.getByTestId("restricoes-ficha")).toBeInTheDocument()
    expect(screen.queryByRole("link", { name: "Nova sessão com este item" })).not.toBeInTheDocument()
  })

  it("clicar numa linha troca a ficha; texto com HTML aparece como texto", async () => {
    servidor(() => [r1, e1])
    const { container } = render(<RestricoesApp />)
    await expandirFila()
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
    await expandirFila()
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
    await expandirFila()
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
    await expandirFila()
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
    await expandirFila()
    await screen.findByRole("table")
    fireEvent.click(screen.getByRole("button", { name: "↻ Recarregar" }))
    await screen.findByRole("table")
    expect(pedidos.some((u) => u.searchParams.get("recarregar") === "true")).toBe(true)
    expect(pedidos.every((u) => u.pathname === "/api/configuracoes/restricoes")).toBe(true)
  })

  it("Recarregar mantém o filtro escolhido e relê com ele", async () => {
    const pedidos = servidor((q) => (q.get("natureza") === "Detalhe técnico" ? [d1] : [r1, e1]))
    render(<RestricoesApp />)
    await expandirFila()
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
    await expandirFila()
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
    await expandirFila()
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

/** A fila do `servidor` mais o token e a rota da decisão; guarda cada corpo enviado. */
function servidorComDecisao(fila: () => ItemRestricao[], responder: (corpo: Record<string, unknown>) => Response) {
  const pedidos = servidor(fila)
  const leitura = globalThis.fetch as typeof fetch
  const corpos: Record<string, unknown>[] = []
  const cabecalhos: Record<string, string>[] = []
  vi.stubGlobal("fetch", vi.fn(async (entrada: string, init?: RequestInit) => {
    const url = new URL(entrada)
    if (url.pathname === "/api/chat/token") {
      return new Response(JSON.stringify({ cabecalho: "X-App4-Token", token: "token-de-teste" }), { status: 200 })
    }
    if (url.pathname === "/api/configuracoes/restricoes/decidir") {
      expect(init?.method).toBe("POST")
      cabecalhos.push(init?.headers as Record<string, string>)
      const corpo = JSON.parse(String(init?.body))
      corpos.push(corpo)
      return responder(corpo)
    }
    return leitura(entrada)
  }))
  return { pedidos, corpos, cabecalhos }
}

const resposta = (corpo: object) => new Response(JSON.stringify(corpo), { status: 200 })

describe("🧭 Restrições → Registrar decisão", () => {
  it("o formulário abre na decisão vigente, com as opções e a explicação da API", async () => {
    servidor(() => [r1, e1, d1])
    render(<RestricoesApp />)
    await expandirFila()
    await screen.findByRole("table")
    const form = screen.getByRole("form", { name: "Decisão sobre o item" })
    const decisao = within(form).getByLabelText("Decisão")
    expect(decisao).toHaveValue("aberta")
    expect(within(decisao).getAllByRole("option").map((o) => o.textContent)).toEqual(base.decisoes.map((d) => d.texto))
    expect(within(form).getByLabelText("Observação (opcional)")).toHaveAttribute("maxLength", "400")
    // "Correção em PR" não é decisão: o item aparece como Pendente, igual ao Streamlit.
    fireEvent.click(screen.getByText("<b>não é HTML</b>"))
    expect(within(screen.getByRole("form", { name: "Decisão sobre o item" })).getByLabelText("Decisão")).toHaveValue("aberta")
    fireEvent.click(screen.getAllByText("Sem dado de teste.")[0])
    expect(within(screen.getByRole("form", { name: "Decisão sobre o item" })).getByLabelText("Decisão")).toHaveValue("legitima")
  })

  it("grava com token, mostra o resultado e relê a fila sem o cache", async () => {
    const { pedidos, corpos, cabecalhos } = servidorComDecisao(() => [r1, e1],
      () => resposta({ ok: true, mensagem: "Decisão registrada — local: ok; nuvem: ok", destinos: { local: "ok", nuvem: "ok" } }))
    render(<RestricoesApp />)
    await expandirFila()
    await screen.findByRole("table")
    const form = screen.getByRole("form", { name: "Decisão sobre o item" })
    fireEvent.change(within(form).getByLabelText("Decisão"), { target: { value: "legitima" } })
    fireEvent.change(within(form).getByLabelText("Observação (opcional)"), { target: { value: "  Limitação conhecida.  " } })
    const lidos = pedidos.length
    fireEvent.click(within(form).getByRole("button", { name: "Registrar decisão" }))

    expect(await screen.findByText("Decisão registrada — local: ok; nuvem: ok")).toBeInTheDocument()
    expect(corpos).toEqual([{ impressao: "r1", status: "legitima", observacao: "Limitação conhecida." }])
    expect(cabecalhos[0]["X-App4-Token"]).toBe("token-de-teste")
    await waitFor(() => expect(pedidos.length).toBeGreaterThan(lidos))
    expect(pedidos[pedidos.length - 1].searchParams.get("recarregar")).toBe("true")
    // O formulário volta limpo depois de gravar.
    await waitFor(() => expect(screen.getByLabelText("Observação (opcional)")).toHaveValue(""))
  })

  it("depois de gravar, o formulário abre na decisão relida, não na antiga", async () => {
    // A fila antiga segue na tela durante a releitura; quando a nova chega com a decisão
    // gravada, o formulário tem de mostrá-la -- senão outra gravação desfaria a decisão.
    let gravou = false
    servidorComDecisao(() => [gravou ? { ...r1, decisao: "incerta" } : r1, e1],
      () => { gravou = true; return resposta({ ok: true, mensagem: "Decisão registrada — local: ok", destinos: { local: "ok" } }) })
    render(<RestricoesApp />)
    await expandirFila()
    await screen.findByRole("table")
    fireEvent.change(screen.getByLabelText("Decisão"), { target: { value: "incerta" } })
    fireEvent.click(screen.getByRole("button", { name: "Registrar decisão" }))
    expect(await screen.findByText("Decisão registrada — local: ok")).toBeInTheDocument()
    await waitFor(() => expect(screen.getByLabelText("Decisão")).toHaveValue("incerta"))
  })

  it("sem observação, o campo nem vai no corpo", async () => {
    const { corpos } = servidorComDecisao(() => [r1],
      () => resposta({ ok: true, mensagem: "Decisão registrada — local: ok", destinos: { local: "ok" } }))
    render(<RestricoesApp />)
    await expandirFila()
    await screen.findByRole("table")
    fireEvent.change(screen.getByLabelText("Observação (opcional)"), { target: { value: "   " } })
    fireEvent.click(screen.getByRole("button", { name: "Registrar decisão" }))
    await screen.findByText("Decisão registrada — local: ok")
    expect(corpos).toEqual([{ impressao: "r1", status: "aberta" }])
  })

  it("nada gravado vira alerta, sem reler a fila, e o texto digitado fica", async () => {
    const { pedidos } = servidorComDecisao(() => [r1],
      () => resposta({ ok: false, mensagem: "A decisão não foi gravada: local: erro de teste", destinos: { local: "erro de teste" } }))
    render(<RestricoesApp />)
    await expandirFila()
    await screen.findByRole("table")
    fireEvent.change(screen.getByLabelText("Observação (opcional)"), { target: { value: "Motivo." } })
    const lidos = pedidos.length
    fireEvent.click(screen.getByRole("button", { name: "Registrar decisão" }))
    expect(await screen.findByRole("alert")).toHaveTextContent("A decisão não foi gravada: local: erro de teste")
    expect(pedidos.length).toBe(lidos)
    expect(screen.getByLabelText("Observação (opcional)")).toHaveValue("Motivo.")
  })

  it("API recusando o pedido mostra o erro; trocar de item limpa o recado", async () => {
    servidorComDecisao(() => [r1, e1], () => new Response(JSON.stringify({ detail: [] }), { status: 422 }))
    render(<RestricoesApp />)
    await expandirFila()
    await screen.findByRole("table")
    fireEvent.click(screen.getByRole("button", { name: "Registrar decisão" }))
    expect(await screen.findByRole("alert")).toHaveTextContent("A API respondeu 422.")
    fireEvent.click(screen.getByText("<b>não é HTML</b>"))
    expect(screen.queryByRole("alert")).toBeNull()
  })
})
