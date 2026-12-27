import { fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { editorPosicaoAnteriorFixture, histInvFixture, mockarApi, provAtivoFixture } from "@/test/investimentos"
import { Historico } from "./Historico"

vi.mock("recharts", async (original) => {
  const { comContainerFixo } = await import("@/test/recharts")
  return comContainerFixo(await original<typeof import("recharts")>())
})

beforeEach(() => { window.location.hash = "#/investimentos" })
afterEach(() => vi.unstubAllGlobals())

const montar = (hist = histInvFixture, prov = provAtivoFixture) => {
  mockarApi({ historico: hist, "proventos-ativo": prov, "posicao-anterior": editorPosicaoAnteriorFixture })
  return render(<Historico />)
}
const urlsProventos = () =>
  (fetch as unknown as { mock: { calls: [string][] } }).mock.calls
    .map((c) => new URL(c[0])).filter((u) => u.pathname.endsWith("proventos-ativo"))

describe("Histórico: evolução patrimonial", () => {
  it("omite os dois avisos de custo sem ocultar o resumo de vendas ou outros alertas", async () => {
    const evolucao = histInvFixture.evolucao
    montar({ ...histInvFixture, evolucao: { ...evolucao, avisos: [
      ...evolucao.avisos,
      { codigo: "tela.investimentos.vendas_sem_custo_pre_extrato", texto: "Vendas anteriores ao extrato.", legenda: "Resumo de vendas sem custo." },
      { codigo: "tela.investimentos.valor_investido_sem_custo_em_fotos", texto: "Valor Investido sem linha.", legenda: null },
    ] } })
    expect(await screen.findByText("Resumo de vendas sem custo.")).toBeVisible()
    expect(screen.queryByText(/Vendas anteriores ao extrato/)).toBeNull()
    expect(screen.queryByText(/Valor Investido sem linha/)).toBeNull()
    expect(screen.getByText(/Exterior sem cotação na data/)).toBeVisible()
  })

  it("cartões, parcelas, legendas e avisos com legenda", async () => {
    montar()
    expect(await screen.findByText("📈 Evolução Patrimonial")).toBeInTheDocument()
    expect(screen.getByTestId("kpi-hist-mercado")).toHaveTextContent("R$ 1.000,00")
    expect(screen.getByTestId("kpi-hist-crescimento_patrimonio")).toHaveTextContent("+12,50% a.a.")
    expect(screen.getByTestId("kpi-hist-crescimento_proventos")).toHaveTextContent("—")
    expect(screen.getByTestId("kpi-hist-nao_realizado")).toHaveTextContent("R$ 200,00")
    expect(screen.getByTestId("kpi-hist-realizado")).toHaveTextContent("—")
    expect(screen.getByTestId("kpi-hist-proventos")).toHaveTextContent("R$ 50,00")
    // Os cartões repartem a largura da seção (grade que estica), sem largura fixa.
    const grade = screen.getByTestId("evolucao-cartoes")
    expect(grade.className).toContain("grid-cols-[repeat(auto-fit,minmax(13rem,1fr))]")
    expect(grade.className).not.toContain("justify-center")
    expect(grade.children.length).toBeGreaterThan(0)
    for (const filho of Array.from(grade.children)) expect(filho.getAttribute("data-testid")).toMatch(/^kpi-hist-/)
    expect(screen.getByText("Três parcelas, sem soma.")).toBeInTheDocument()
    expect(screen.getByText("Crescimento anual é a taxa por ano.")).toBeInTheDocument()
    expect(screen.getByText(/Exterior sem cotação na data\./)).toBeInTheDocument()
    expect(screen.getByText("Em algumas datas o exterior ficou fora.")).toBeInTheDocument()
    expect(screen.getByText("Remontado pelos extratos de Negociação.")).toBeInTheDocument()
  })

  it("trocar o período muda a tabela, com o ponto mais novo em cima", async () => {
    montar()
    const t = await screen.findByRole("table", { name: "Valor de mercado por período" })
    expect(within(t).getAllByRole("row")[1]).toHaveTextContent("2026")
    fireEvent.click(screen.getByRole("button", { name: "12 M" }))
    await waitFor(() => expect(within(screen.getByRole("table", { name: "Valor de mercado por período" })).getByText("Nov/2026")).toBeInTheDocument())
    expect(within(screen.getByRole("table", { name: "Valor de mercado por período" })).getAllByRole("row")[1]).toHaveTextContent("Dez/2026")
  })

  it("posição anterior com o editor no lugar da frase do Streamlit", async () => {
    montar()
    fireEvent.click(await screen.findByText("Informar custos de compra"))
    expect(screen.queryByText(/Posição anterior ao extrato da B3/)).toBeNull()
    expect(await screen.findByRole("button", { name: "Salvar posição" })).toBeInTheDocument()
    expect(screen.queryByText(/use o Streamlit/)).toBeNull()
    expect(screen.getByText(/BBBB4: 200 un\., custo total R\$ 3\.000,00/)).toBeInTheDocument()
    expect(screen.getByText("A quantidade vendida está nas unidades da data da venda.")).toBeInTheDocument()
  })

  it("vazio mostra só o texto", async () => {
    montar({ ...histInvFixture, evolucao: { ...histInvFixture.evolucao, vazio: "Sem dados históricos.", cartoes: [], parcelas: null, periodos: {},
      procedencia: null, avisos: [], posicao_anterior: null } })
    expect(await screen.findByText("Sem dados históricos.")).toBeInTheDocument()
    expect(screen.queryByTestId("kpi-hist-mercado")).toBeNull()
    expect(screen.queryByRole("button", { name: "12 M" })).toBeNull()
  })
})

describe("Histórico: proventos", () => {
  it("Mensal e Anual trocam o total e a média", async () => {
    montar()
    expect(await screen.findByText("Total no período: R$ 40,00")).toBeInTheDocument()
    expect(screen.getByText("Média R$ 20/mês")).toBeInTheDocument()
    expect(screen.queryByText("Linha tracejada: média mensal.")).toBeNull()
    fireEvent.click(within(screen.getByRole("group", { name: "Visão" })).getByRole("button", { name: "Anual" }))
    expect(await screen.findByText("Total no período: R$ 300,00")).toBeInTheDocument()
    expect(screen.getByText("Histórico completo · 2025–2026 (2 anos).")).toBeInTheDocument()
    expect(screen.getByText("Média R$ 150/ano")).toBeInTheDocument()
  })

  it("série nula mostra o texto de vazio", async () => {
    montar({ ...histInvFixture, proventos: { mensal: null, anual: null, vazio: "Sem histórico de proventos." } })
    expect(await screen.findByText("Sem histórico de proventos.")).toBeInTheDocument()
  })
})

describe("Histórico: proventos por ativo", () => {
  it("abre no ano mais recente, pede a rota sem ativos e mostra o ranking", async () => {
    montar()
    const t = await screen.findByRole("table", { name: "Ranking dos pagadores" })
    expect(screen.getByText("Opções de exibição").closest("details")).not.toHaveAttribute("open")
    // A tabela por ativo nasce fechada, atrás de um resumo com a contagem.
    const resumoTabela = screen.getByText(`Ver tabela por ativo (${provAtivoFixture.ranking.length})`)
    expect(resumoTabela.closest("details")).not.toHaveAttribute("open")
    expect(resumoTabela.closest("details")).toContainElement(t)
    fireEvent.click(screen.getByText("Opções de exibição"))
    expect(within(t).getByText("60,0%")).toBeInTheDocument()
    expect(within(t).getByText("1/2")).toBeInTheDocument()
    expect(within(t).getByText("Média por ano")).toBeInTheDocument()
    // Rentabilidade ao lado da média; sem custo confiável aparece o traço, nunca 0%.
    expect(within(t).getByText("Rentabilidade em 12 meses")).toBeInTheDocument()
    expect(within(t).getByText("7,5%")).toBeInTheDocument()
    expect(within(t).getAllByText("—")).toHaveLength(1)
    expect(within(t).queryByText("0,0%")).toBeNull()
    expect(screen.getByText(provAtivoFixture.legenda)).toBeInTheDocument()
    const u = urlsProventos()[0]
    expect(u.searchParams.get("situacao")).toBe("Todos")
    expect(u.searchParams.get("periodo")).toBe("2026")
    expect(u.searchParams.get("agrup")).toBe("Mensal")
    expect(u.searchParams.has("ativos")).toBe(false)
    expect(within(screen.getByRole("combobox", { name: "Período" })).getByRole("option", { name: "Todo o histórico" })).toBeInTheDocument()
  })

  it("todo o histórico segue escolhível e volta ao agrupamento anual", async () => {
    montar()
    await screen.findByRole("table", { name: "Ranking dos pagadores" })
    fireEvent.click(screen.getByText("Opções de exibição"))
    fireEvent.change(screen.getByRole("combobox", { name: "Período" }), { target: { value: "Todo o histórico" } })
    await waitFor(() => expect(urlsProventos().at(-1)!.searchParams.get("periodo")).toBe("Todo o histórico"))
    expect(urlsProventos().at(-1)!.searchParams.get("agrup")).toBe("Anual")
  })

  it("a lista de ativos começa fechada e mostra quem está no gráfico", async () => {
    montar()
    await screen.findByRole("table", { name: "Ranking dos pagadores" })
    fireEvent.click(screen.getByText("Opções de exibição"))
    expect(screen.queryByRole("checkbox", { name: "AAAA3" })).toBeNull()
    expect(screen.getByText("todos os pagadores (3)")).toBeInTheDocument()
    const botao = screen.getByRole("button", { name: "Escolher ativos (3 de 3)" })
    expect(botao).toHaveAttribute("aria-expanded", "false")
    fireEvent.click(botao)
    expect(screen.getByRole("checkbox", { name: "AAAA3" })).toBeChecked()
    fireEvent.click(screen.getByRole("button", { name: "Fechar a lista" }))
    expect(screen.queryByRole("checkbox", { name: "AAAA3" })).toBeNull()
  })

  it("todos os pagadores vêm marcados; desmarcar e marcar todos de uma vez", async () => {
    montar()
    await screen.findByRole("table", { name: "Ranking dos pagadores" })
    fireEvent.click(screen.getByText("Opções de exibição"))
    expect(urlsProventos().at(-1)!.searchParams.has("ativos")).toBe(false)
    fireEvent.click(screen.getByRole("button", { name: /Escolher ativos/ }))
    for (const t of ["AAAA3", "BBBB4", "CCCC11"]) expect(screen.getByRole("checkbox", { name: t })).toBeChecked()
    expect(screen.getByRole("button", { name: "Marcar todos" })).toBeDisabled()
    fireEvent.click(screen.getByRole("button", { name: "Desmarcar todos" }))
    await waitFor(() => expect(urlsProventos().at(-1)!.searchParams.get("ativos")).toBe(""))
    expect(screen.getByText("nenhum ativo")).toBeInTheDocument()
    fireEvent.click(screen.getByRole("button", { name: "Marcar todos" }))
    await waitFor(() => expect(urlsProventos().at(-1)!.searchParams.get("ativos")).toBe("AAAA3,BBBB4,CCCC11"))
    expect(screen.getByText("todos os pagadores (3)")).toBeInTheDocument()
  })

  it("desmarcar tudo manda ativos vazio; desmarcar um manda a lista", async () => {
    montar()
    await screen.findByRole("table", { name: "Ranking dos pagadores" })
    fireEvent.click(screen.getByText("Opções de exibição"))
    fireEvent.click(screen.getByRole("button", { name: /Escolher ativos/ }))
    fireEvent.click(screen.getByRole("checkbox", { name: "CCCC11" }))
    await waitFor(() => expect(urlsProventos().some((u) => u.searchParams.get("ativos") === "AAAA3,BBBB4")).toBe(true))
    fireEvent.click(screen.getByRole("checkbox", { name: "AAAA3" }))
    await waitFor(() => expect(urlsProventos().at(-1)!.searchParams.get("ativos")).toBe("BBBB4"))
    fireEvent.click(screen.getByRole("checkbox", { name: "BBBB4" }))
    await waitFor(() => {
      const ultima = urlsProventos().at(-1)!
      expect(ultima.searchParams.has("ativos")).toBe(true)
      expect(ultima.searchParams.get("ativos")).toBe("")
    })
  })

  it("escolher um ano trava o agrupamento em Mensal e pede o ano", async () => {
    montar()
    await screen.findByRole("table", { name: "Ranking dos pagadores" })
    fireEvent.click(screen.getByText("Opções de exibição"))
    fireEvent.change(screen.getByRole("combobox", { name: "Período" }), { target: { value: "2026" } })
    await waitFor(() => expect(urlsProventos().at(-1)!.searchParams.get("periodo")).toBe("2026"))
    expect(urlsProventos().at(-1)!.searchParams.get("agrup")).toBe("Mensal")
    expect(within(screen.getByRole("group", { name: "Agrupar" })).getByRole("button", { name: "Anual" })).toBeDisabled()
  })

  it("trocar o tipo de gráfico não refaz o pedido", async () => {
    montar()
    await screen.findByRole("table", { name: "Ranking dos pagadores" })
    fireEvent.click(screen.getByText("Opções de exibição"))
    const antes = urlsProventos().length
    fireEvent.click(screen.getByRole("button", { name: "Linhas" }))
    await waitFor(() => expect(screen.getByRole("button", { name: "Linhas", pressed: true })).toBeInTheDocument())
    expect(urlsProventos().length).toBe(antes)
  })

  it("carteira indisponível desabilita as duas opções; a API recebe a situação da URL e devolve o aviso", async () => {
    window.location.hash = "#/investimentos?situacao_prov=Na%20carteira"
    const base = { ...histInvFixture.por_ativo_base, carteira_indisponivel: true, opcoes: { ...histInvFixture.por_ativo_base.opcoes, "Na carteira": [], "Saíram da carteira": [] } }
    mockarApi({ historico: { ...histInvFixture, por_ativo_base: base } })
    vi.stubGlobal("fetch", vi.fn(async (entrada: string) => {
      const u = new URL(entrada)
      if (u.pathname.endsWith("proventos-ativo")) {
        const aviso = u.searchParams.get("situacao") !== "Todos"
          ? { codigo: "c", texto: "Carteira atual indisponível: não dá para separar quem está e quem saiu.", legenda: "Mostrando todos os ativos." } : null
        return new Response(JSON.stringify({ ...provAtivoFixture, aviso }), { status: 200 })
      }
      if (u.pathname.endsWith("/posicao-anterior")) return new Response(JSON.stringify(editorPosicaoAnteriorFixture), { status: 200 })
      return new Response(JSON.stringify({ ...histInvFixture, por_ativo_base: base }), { status: 200 })
    }))
    render(<Historico />)
    expect(await screen.findByText(/Carteira atual indisponível/)).toBeInTheDocument()
    expect(screen.getByText("Mostrando todos os ativos.")).toBeInTheDocument()
    expect(urlsProventos()[0].searchParams.get("situacao")).toBe("Na carteira")
    expect(screen.getByRole("button", { name: "Na carteira" })).toBeDisabled()
    expect(screen.getByRole("button", { name: "Saíram da carteira" })).toBeDisabled()
    expect(screen.getByRole("button", { name: "Todos", pressed: true })).toBeEnabled()
  })

  it("aviso da fonte de proventos não repete o do fim da aba", async () => {
    montar({ ...histInvFixture, avisos: ["Proventos indisponíveis."] }, { ...provAtivoFixture, avisos: ["Proventos indisponíveis."] })
    await screen.findByRole("table", { name: "Ranking dos pagadores" })
    fireEvent.click(screen.getByText("Opções de exibição"))
    expect(screen.getAllByText(/Proventos indisponíveis\./)).toHaveLength(1)
  })

  it("avisos da fonte de proventos aparecem acima do gráfico e vazio mostra só o texto", async () => {
    montar(histInvFixture, { ...provAtivoFixture, vazio: "Escolha ao menos um ativo para comparar.", series: [], ranking: [], periodos: [], avisos: ["Proventos indisponíveis."] })
    expect(await screen.findByText("Escolha ao menos um ativo para comparar.")).toBeInTheDocument()
    expect(screen.getByText(/Proventos indisponíveis\./)).toBeInTheDocument()
    expect(screen.queryByRole("table", { name: "Ranking dos pagadores" })).toBeNull()
  })

  it("base vazia mostra só o texto", async () => {
    montar({ ...histInvFixture, por_ativo_base: { ...histInvFixture.por_ativo_base, vazio: "Sem proventos por ativo para comparar.", ordem: [], opcoes: { Todos: [], "Na carteira": [], "Saíram da carteira": [] } } })
    expect(await screen.findByText("Sem proventos por ativo para comparar.")).toBeInTheDocument()
    expect(urlsProventos()).toHaveLength(0)
  })
})

describe("Histórico: sem risco e sem atribuição contra a meta", () => {
  it("a aba termina em Proventos por ativo e não pede risco nem atribuição à API", async () => {
    montar()
    await screen.findByRole("heading", { name: "🏦 Proventos por ativo" })
    const pedidos = vi.mocked(fetch).mock.calls.map((c) => String(c[0]))
    expect(screen.queryByRole("heading", { name: "Risco da carteira" })).toBeNull()
    expect(screen.queryByRole("heading", { name: "Atribuição contra a meta" })).toBeNull()
    expect(pedidos.some((u) => u.endsWith("/risco") || u.endsWith("/atribuicao"))).toBe(false)
  })
})
