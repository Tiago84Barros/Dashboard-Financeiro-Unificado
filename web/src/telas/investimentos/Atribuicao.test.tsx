import { render, screen, within } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"
import { atribuicaoFixture, atribuicaoIndisponivelFixture, atribuicaoSemMesFixture, mockarApi } from "@/test/investimentos"
import { Atribuicao } from "./Atribuicao"

vi.mock("recharts", async (original) => {
  const { comContainerFixo } = await import("@/test/recharts")
  return comContainerFixo(await original<typeof import("recharts")>())
})

afterEach(() => vi.unstubAllGlobals())

const montar = (corpo: unknown = atribuicaoFixture) => {
  mockarApi({ atribuicao: corpo })
  return render(<Atribuicao />)
}

const CABECALHOS_MES = ["Classe", "Peso real", "Meta", "Retorno", "Referência", "Medido", "Alocação", "Seleção", "Interação", "Total"]

describe("Atribuição contra a meta", () => {
  it("legenda, efeitos, resumo e avisos", async () => {
    montar()
    expect(await screen.findByRole("heading", { name: "Atribuição contra a meta" })).toBeInTheDocument()
    expect(screen.getByText(atribuicaoFixture.legenda)).toBeInTheDocument()
    const efeitos = screen.getByRole("list", { name: "Os três efeitos" })
    expect(within(efeitos).getAllByRole("listitem")).toHaveLength(3)
    expect(within(efeitos).getByText("Alocação").tagName).toBe("STRONG")
    expect(within(efeitos).getByText(/o cruzamento dos dois\./)).toBeInTheDocument()
    expect(screen.getByRole("note", { name: "Resumo da atribuição" })).toHaveTextContent(atribuicaoFixture.resumo!)
    expect(screen.getByText(/02\/2026 incompleto, fora do acumulado/)).toBeInTheDocument()
  })

  it("gráfico e tabela acumulada com os cabeçalhos do Streamlit", async () => {
    montar()
    expect(await screen.findByRole("img", { name: "Efeitos da atribuição por mês" })).toBeInTheDocument()
    expect(screen.getByRole("heading", { name: "Acumulado por classe" })).toBeInTheDocument()
    const t = screen.getByRole("table", { name: "Acumulado por classe" })
    expect(within(t).getAllByRole("columnheader").map((h) => h.textContent)).toEqual(["Classe", "Alocação", "Seleção", "Interação", "Total"])
    expect(within(t).getByTestId("linha-Classe A")).toHaveTextContent("+0,80 p.p.")
  })

  it("mês completo vira expansor com título, tabela de dez colunas e notas; incompleto mostra o texto", async () => {
    montar()
    expect(await screen.findByRole("heading", { name: "Mês a mês" })).toBeInTheDocument()
    const mes = screen.getByText("01/2026 · excesso +1,00 p.p. (carteira 2,00%, meta 1,00%)").closest("details")!
    const t = within(mes).getByRole("table", { name: "Atribuição de 01/2026" })
    expect(within(t).getAllByRole("columnheader").map((h) => h.textContent)).toEqual(CABECALHOS_MES)
    expect(within(t).getByTestId("linha-Classe B")).toHaveTextContent("90%")
    expect(within(mes).getByText("01/2026: CCCC11 contra o índice spot.")).toBeInTheDocument()
    const incompleto = screen.getByText("02/2026").closest("p")!
    expect(incompleto).toHaveTextContent("02/2026 — sem dados suficientes, fora do acumulado.")
    expect(screen.getByText("02/2026").tagName).toBe("STRONG")
  })

  it("detalhe técnico com os detalhes, negrito do markdown resolvido", async () => {
    montar()
    const detalhe = (await screen.findByText("Detalhe técnico")).closest("details")!
    expect(within(detalhe).getByText("Brinson-Fachler por mês fechado.")).toBeInTheDocument()
    expect(within(detalhe).getByText("Medido").tagName).toBe("STRONG")
  })

  it("sem mês completo mostra info, sem resumo, gráfico nem acumulado", async () => {
    montar(atribuicaoSemMesFixture)
    expect(await screen.findByText("Esta análise não está disponível no momento.")).toBeInTheDocument()
    expect(screen.getByText(/Nenhum mês completo\./)).toBeInTheDocument()
    expect(screen.queryByRole("note", { name: "Resumo da atribuição" })).toBeNull()
    expect(screen.queryByRole("img")).toBeNull()
    expect(screen.queryByRole("table", { name: "Acumulado por classe" })).toBeNull()
    expect(screen.getByRole("heading", { name: "Mês a mês" })).toBeInTheDocument()
  })

  it("indisponível mostra o texto e o aviso", async () => {
    montar(atribuicaoIndisponivelFixture)
    expect(await screen.findByText("Esta análise não está disponível no momento.")).toBeInTheDocument()
    expect(screen.getByText(/Atribuição indisponível: sem meta de alocação\./)).toBeInTheDocument()
    expect(screen.queryByRole("heading", { name: "Mês a mês" })).toBeNull()
  })
})
