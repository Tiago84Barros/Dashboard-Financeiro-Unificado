import { fireEvent, render, screen, within } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"
import { acoesFixture, acoesSemPosicoesFixture, chatClasseFixture, chatsDeClasse, fiisFixture, mockarApi } from "@/test/investimentos"
import { AnaliseAcoes, AnaliseFiis } from "./AnaliseFundamentos"

vi.mock("recharts", async (original) => {
  const { comContainerFixo } = await import("@/test/recharts")
  return comContainerFixo(await original<typeof import("recharts")>())
})

afterEach(() => vi.unstubAllGlobals())

const urls = () => (fetch as unknown as { mock: { calls: string[][] } }).mock.calls.map((c) => c[0])

describe("Análise › Ações", () => {
  it("o chat da classe fecha a sub-aba, pela rota da classe", async () => {
    mockarApi({ acoes: acoesFixture, ...chatsDeClasse })
    render(<AnaliseAcoes />)
    const chat = await screen.findByRole("region", { name: "Chat da carteira" })
    expect(within(chat).getByRole("heading", { name: chatClasseFixture.titulo })).toBeInTheDocument()
    expect(within(chat).queryByRole("button", { name: "Sugestão da classe" })).toBeNull()
    expect(within(chat).queryByTestId("chat-cartao")).toBeNull()
    expect(urls().filter((u) => u.includes("/api/chat/")).map((u) => new URL(u).pathname)).toEqual(["/api/chat/carteira/acoes"])
    // por último: nada da sub-aba depois do chat
    expect(chat.nextElementSibling).toBeNull()
  })
  it("desenha cada card com cabeçalho, chips e linhas do núcleo, sem interpretar HTML", async () => {
    mockarApi({ acoes: acoesFixture })
    render(<AnaliseAcoes />)
    const card = await screen.findByTestId("fund-AAAA3")
    expect(card).toHaveTextContent("Empresa AAAA3 <b>&")
    expect(card.querySelector("b")).toBeNull()
    expect(within(card).getByTestId("fund-preco")).toHaveTextContent("R$ 10,00")
    expect(within(card).getByTestId("fund-variacao").getAttribute("style")).toContain("var(--cor-positivo)")
    // a do dia e a sobre o preço médio são independentes: cada uma com o seu tom
    const custo = within(card).getByTestId("fund-variacao-custo")
    expect(custo).toHaveTextContent("▼ 20.00% vs. preço médio")
    expect(custo.getAttribute("style")).toContain("var(--cor-negativo)")
    expect(within(card).getAllByTestId("fund-chip").map((c) => c.textContent)).toEqual(["Revisar", "Setor X"])
    expect(within(card).getAllByTestId("fund-chip")[0].getAttribute("style")).toContain("var(--cor-alerta)")
    // recolhido: só a seção Posição; o botão abre o resto
    expect(within(card).getAllByTestId("fund-linha")).toHaveLength(2)
    expect(within(card).queryByText("Valuation")).toBeNull()
    const botao = within(card).getByTestId("fund-expandir")
    expect(botao).toHaveAttribute("aria-expanded", "false")
    expect(botao).toHaveTextContent("Ver detalhes (1 seção)")
    fireEvent.click(botao)
    expect(botao).toHaveAttribute("aria-expanded", "true")
    const linhas = within(card).getAllByTestId("fund-linha")
    expect(linhas).toHaveLength(4)
    expect(linhas[2]).toHaveTextContent("P/L25.0x")
    expect(within(linhas[2]).getByText("25.0x").getAttribute("style")).toContain("var(--cor-alerta)")
    expect(within(linhas[3]).getByText("0.80x").getAttribute("style")).toContain("var(--cor-negativo)")
    expect(within(card).queryByText("Demonstrativos LTM")).toBeNull()
    expect(card.querySelector("img")).toHaveAttribute("src", "https://cdn.exemplo/AAAA3.png")
  })

  it("cards começam recolhidos; abrir um não abre os outros; Expandir todos abre e recolhe todos", async () => {
    mockarApi({ acoes: acoesFixture })
    render(<AnaliseAcoes />)
    const a = await screen.findByTestId("fund-AAAA3")
    const b = screen.getByTestId("fund-BBBB4")
    const aberto = (card: HTMLElement) => within(card).getByTestId("fund-expandir").getAttribute("aria-expanded")
    expect([aberto(a), aberto(b)]).toEqual(["false", "false"])
    fireEvent.click(within(a).getByTestId("fund-expandir"))
    expect([aberto(a), aberto(b)]).toEqual(["true", "false"])
    const todos = screen.getByTestId("expandir-todos")
    expect(todos).toHaveTextContent("Expandir todos")
    fireEvent.click(todos)
    expect([aberto(a), aberto(b)]).toEqual(["true", "true"])
    expect(todos).toHaveTextContent("Recolher todos")
    fireEvent.click(todos)
    expect([aberto(a), aberto(b)]).toEqual(["false", "false"])
    expect(todos).toHaveTextContent("Expandir todos")
  })

  it("logo vazio não vira imagem; variação negativa sai em vermelho", async () => {
    mockarApi({ acoes: acoesFixture })
    render(<AnaliseAcoes />)
    const card = await screen.findByTestId("fund-BBBB4")
    expect(card.querySelector("img")).toBeNull()
    expect(within(card).getByTestId("fund-variacao").getAttribute("style")).toContain("var(--cor-negativo)")
  })

  it("médias, confronto, avisos e detalhes", async () => {
    mockarApi({ acoes: acoesFixture })
    render(<AnaliseAcoes />)
    expect(await screen.findByTestId("confronto-AAAA3")).toBeInTheDocument()
    expect(screen.getByText("📊 Médias de valuation")).toBeInTheDocument()
    expect(screen.getByText(/Fonte indisponível: Fundamentus \(Erro\)\./)).toBeInTheDocument()
  })

  it("sem posições mostra a mensagem do núcleo", async () => {
    mockarApi({ acoes: acoesSemPosicoesFixture })
    render(<AnaliseAcoes />)
    expect(await screen.findByText("Nenhuma ação na carteira.")).toBeInTheDocument()
    expect(screen.queryByRole("region", { name: "Chat da carteira" })).toBeNull()
    expect(urls().some((u) => u.includes("/api/chat/"))).toBe(false)
  })
})

describe("Análise › FIIs", () => {
  it("o chat da classe fecha a sub-aba, pela rota da classe", async () => {
    mockarApi({ fiis: fiisFixture, ...chatsDeClasse })
    render(<AnaliseFiis />)
    const chat = await screen.findByRole("region", { name: "Chat da carteira" })
    expect(within(chat).getByRole("heading", { name: chatClasseFixture.titulo })).toBeInTheDocument()
    expect(within(chat).queryByRole("button", { name: "Sugestão da classe" })).toBeNull()
    expect(within(chat).queryByTestId("chat-cartao")).toBeNull()
    expect(urls().filter((u) => u.includes("/api/chat/")).map((u) => new URL(u).pathname)).toEqual(["/api/chat/carteira/fiis"])
    // por último: nada da sub-aba depois do chat
    expect(chat.nextElementSibling).toBeNull()
  })
  it("cards sem médias nem confronto quando o payload não traz", async () => {
    mockarApi({ fiis: fiisFixture })
    render(<AnaliseFiis />)
    expect(await screen.findByTestId("fund-CCCC11")).toBeInTheDocument()
    expect(screen.getByTestId("fund-DDDD11")).toBeInTheDocument()
    expect(screen.queryByText("📊 Médias de valuation")).toBeNull()
    expect(screen.queryByTestId("confronto-CCCC11")).toBeNull()
  })
})
