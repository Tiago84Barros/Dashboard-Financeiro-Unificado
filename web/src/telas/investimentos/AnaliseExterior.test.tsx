import { render, screen, within } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { exteriorFixture, exteriorSemPosicoesFixture, mockarApi } from "@/test/investimentos"
import { AnaliseExterior } from "./AnaliseExterior"

beforeEach(() => { window.location.hash = "#/investimentos?aba=analise" })
afterEach(() => vi.unstubAllGlobals())

const montar = (corpo: unknown = exteriorFixture) => {
  mockarApi({ exterior: corpo })
  return render(<AnaliseExterior />)
}

describe("Análise › Exterior", () => {
  it("seis KPIs com valor e detalhe", async () => {
    montar()
    expect(await screen.findByRole("heading", { name: "🌎 Exterior" })).toBeInTheDocument()
    if (!exteriorFixture.tem_posicoes) throw new Error("fixture")
    expect(exteriorFixture.kpis).toHaveLength(6)
    for (const k of exteriorFixture.kpis) {
      const card = screen.getByTestId(`kpi-${k.id}`)
      expect(card).toHaveTextContent(k.titulo)
      expect(card).toHaveTextContent(k.valor)
      expect(card).toHaveTextContent(k.detalhe)
    }
  })

  it("cards dos ativos", async () => {
    montar()
    expect(await screen.findByTestId("card-USAA")).toBeInTheDocument()
    expect(screen.getByTestId("card-USBB")).toBeInTheDocument()
  })

  it("duas grades de médias com — e a legenda", async () => {
    montar()
    expect(await screen.findByTestId("media-0-pe")).toHaveTextContent("20.0")
    expect(screen.getByTestId("media-1-pe")).toBeInTheDocument()
    expect(screen.getByTestId("media-0-pb")).toHaveTextContent("—")
    expect(screen.getByTestId("medias-legenda")).toHaveTextContent("Médias sobre os ativos com dado.")
  })

  it("confronto: nota, /100, cor do tom, texto literal e rodapé", async () => {
    montar()
    const l = await screen.findByTestId("confronto-USAA")
    expect(l).toHaveTextContent("72.5")
    expect(l).toHaveTextContent("/100")
    expect(l.style.borderLeft).toContain("var(--cor-positivo)")
    expect(within(l).getByText("Empresa <b>&")).toBeInTheDocument()
    expect(l).toHaveTextContent("Setor X · Porte Y")
    expect(screen.getByTestId("confronto-rodape")).toHaveTextContent("Nota de 0 a 100.")
  })

  it("nota do chat e detalhes técnicos", async () => {
    montar()
    expect(await screen.findByTestId("nota-chat")).toHaveTextContent("Pergunte ao chat sobre o exterior.")
  })

  it("confronto em erro mostra a mensagem e nenhuma linha", async () => {
    if (!exteriorFixture.tem_posicoes || !exteriorFixture.confronto) throw new Error("fixture")
    montar({ ...exteriorFixture, confronto: { ...exteriorFixture.confronto, estado: "erro", mensagem: "Fonte fora do ar.", linhas: [], rodape: null } })
    expect(await screen.findByText("Fonte fora do ar.")).toBeInTheDocument()
    expect(screen.queryByTestId("confronto-USAA")).toBeNull()
  })

  it("sem posições mostra a mensagem", async () => {
    montar(exteriorSemPosicoesFixture)
    expect(await screen.findByText("Nenhuma posição no exterior.")).toBeInTheDocument()
  })

  it("valuations e confronto nulos não quebram", async () => {
    montar({ ...exteriorFixture, valuations: null, confronto: null })
    expect(await screen.findByTestId("card-USAA")).toBeInTheDocument()
    expect(screen.queryByTestId("media-0-pe")).toBeNull()
  })
})
