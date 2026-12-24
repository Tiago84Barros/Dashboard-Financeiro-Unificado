import { render, screen, within } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { chatClasseFixture, chatsDeClasse, desempenhoFixture, mockarApi, tesouroFixture, tesouroPainelFixture, tesouroSemTitulosFixture } from "@/test/investimentos"
import { AnaliseTesouro } from "./AnaliseTesouro"

beforeEach(() => { window.location.hash = "#/investimentos?aba=analise&subaba=tesouro" })
afterEach(() => vi.unstubAllGlobals())

const montar = (corpo: unknown = tesouroFixture, status: Record<string, number> = {}) => {
  // a sub-aba também busca o desempenho: sem corpo, o erro dele vira um segundo "alert" conforme a ordem das respostas
  mockarApi({ tesouro: corpo, desempenho: desempenhoFixture, ...chatsDeClasse }, status)
  return render(<AnaliseTesouro />)
}

const urls = () => (fetch as unknown as { mock: { calls: string[][] } }).mock.calls.map((c) => c[0])

describe("Análise › Tesouro", () => {
  it("o chat da classe fecha a sub-aba, pela rota da classe", async () => {
    montar()
    const chat = await screen.findByRole("region", { name: "Chat da carteira" })
    expect(within(chat).getByRole("heading", { name: chatClasseFixture.titulo })).toBeInTheDocument()
    expect(within(chat).queryByRole("button", { name: "Sugestão da classe" })).toBeNull()
    expect(within(chat).queryByTestId("chat-cartao")).toBeNull()
    expect(urls().filter((u) => u.includes("/api/chat/")).map((u) => new URL(u).pathname)).toEqual(["/api/chat/carteira/tesouro"])
    // por último: nada da sub-aba depois do chat
    expect(chat.nextElementSibling).toBeNull()
  })
  it("quatro KPIs do caminho sem marcação e o alerta", async () => {
    montar()
    expect(await screen.findByRole("heading", { name: "🏦 Tesouro Direto — Retorno e Marcação a Mercado" })).toBeInTheDocument()
    if (!tesouroFixture.tem_titulos || !tesouroFixture.pobre) throw new Error("fixture")
    for (const k of tesouroFixture.pobre.kpis) {
      const card = screen.getByTestId(`kpi-tesouro-${k.id}`)
      expect(card).toHaveTextContent(k.titulo)
      expect(card).toHaveTextContent(k.valor)
    }
    // o desempenho tem busca própria: espera chegar, para o único alerta ser o da marcação
    await screen.findByText(desempenhoFixture.rodape)
    expect(screen.getByRole("alert")).toHaveTextContent("Sem o Extrato Analítico não há marcação.")
    expect(screen.queryByTestId("painel-venda")).not.toBeInTheDocument()
  })

  it("cards por título: retorno, células com tom, suficiência literal e borda no tom", async () => {
    montar()
    const card = await screen.findByTestId("card-titulo-TIPCA2029")
    expect(card).toHaveTextContent("Tesouro IPCA+ 2029")
    expect(card).toHaveTextContent("RETORNO MERCADO/CUSTO")
    expect(card).toHaveTextContent("+10.00%")
    expect(card.style.borderLeft).toContain("var(--cor-info)")
    expect(within(card).getByText("+R$ 100,00").style.color).toBe("var(--cor-positivo)")
    expect(within(card).getByText("R$ 1.000,00").style.color).toBe("var(--texto-suave)")
    expect(within(card).getByTestId("suficiencia")).toHaveTextContent("Falta a taxa contratada <b>do lote</b>.")
    expect(screen.getByTestId("card-titulo-TPRE2028").style.borderLeft).toContain("var(--cor-alerta)")
    expect(screen.getByTestId("nota-cards")).toHaveTextContent("💡 Retorno acumulado, não taxa ao ano.")
  })

  it("médias, composição, conjuntura com série recolhível", async () => {
    montar()
    expect(await screen.findByTestId("media-tesouro-Prazo médio")).toHaveTextContent("2.5 anos")
    expect(screen.getByTestId("composicao")).toHaveTextContent("IPCA 55% · Prefixado 45%")
    expect(screen.getByTestId("conjuntura-Selic")).toHaveTextContent("10.50")
    expect(screen.getByTestId("conjuntura-Selic")).toHaveTextContent("ano 2025")
    const serie = screen.getByTestId("serie-recente")
    expect(serie.tagName).toBe("DETAILS")
    expect(within(serie).getAllByRole("row")).toHaveLength(3)
    expect(within(serie).getByText("—")).toBeInTheDocument()
    expect(screen.getByRole("list", { name: "Avisos" })).toHaveTextContent("Sem marcação a mercado.")
    expect(screen.getByText("Fonte: public.macro.")).toBeInTheDocument()
  })

  it("painel aplicável: o painel de venda no lugar dos KPIs e cards", async () => {
    montar(tesouroPainelFixture)
    expect(await screen.findByTestId("painel-venda")).toHaveTextContent("Venda 1 dos 2 títulos")
    expect(screen.queryByTestId("kpi-tesouro-valor_mercado")).not.toBeInTheDocument()
    expect(screen.queryByTestId("card-titulo-TIPCA2029")).not.toBeInTheDocument()
    expect(screen.getByTestId("media-tesouro-Títulos distintos")).toBeInTheDocument()
  })

  it("conjuntura em erro mostra o aviso e nenhum card", async () => {
    if (!tesouroFixture.tem_titulos) throw new Error("fixture")
    montar({ ...tesouroFixture, conjuntura: { titulo: "🏦 Conjuntura no banco", erro: "A conjuntura não está disponível no momento.", cards: [], anos: [], nota: null } })
    expect(await screen.findByText("A conjuntura não está disponível no momento.")).toBeInTheDocument()
    expect(screen.queryByTestId("conjuntura-Selic")).not.toBeInTheDocument()
    expect(screen.queryByTestId("serie-recente")).not.toBeInTheDocument()
  })

  it("sem títulos mostra a mensagem", async () => {
    montar(tesouroSemTitulosFixture)
    expect(await screen.findByText("Sem títulos do Tesouro Direto na carteira.")).toBeInTheDocument()
    expect(screen.queryByRole("region", { name: "Chat da carteira" })).not.toBeInTheDocument()
    expect(urls().some((u) => u.includes("/api/chat/"))).toBe(false)
  })

  it("carteira fora do ar mostra o erro", async () => {
    montar(tesouroFixture, { tesouro: 503 })
    expect(await screen.findByText(/Carteira indisponível/)).toBeInTheDocument()
  })
})
