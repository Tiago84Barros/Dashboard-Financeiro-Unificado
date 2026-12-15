import { render, screen, within } from "@testing-library/react"
import { describe, expect, it } from "vitest"
import { ConteudoRelatorio, SecaoRelatorioAnalista } from "./RelatorioAnalista"
import { relatorioFixture } from "@/test/relatorio"

describe("Relatório do analista", () => {
  it("mostra cabeçalho, limite, leituras, tese, riscos vazios, faixas, gatilhos e aviso", () => {
    render(<ConteudoRelatorio r={relatorioFixture} />)
    const cab = screen.getByTestId("relatorio-cabecalho")
    expect(cab.textContent).toContain("AAAA3")
    expect(cab.textContent).toContain("— EMPRESA TESTE")
    expect(within(cab).getByText(/Limite: Reduzir/)).toBeTruthy()
    expect(cab.textContent).toContain("Valuation caro contra o próprio histórico.")
    const leituras = screen.getAllByTestId("relatorio-leitura")
    expect(leituras).toHaveLength(2)
    expect(leituras[0].textContent).toContain("1 a favor · 3 contra")
    expect(leituras[1].textContent).toContain("Margem estável.")
    expect(within(screen.getByTestId("relatorio-tese")).getByText(/Margem acima dos pares\./)).toBeTruthy()
    expect(within(screen.getByTestId("relatorio-riscos")).getByText("Nenhum ponto apurado nos dados de hoje."))
      .toBeTruthy()
    expect(screen.getByTestId("relatorio-contexto").textContent).toContain("Setor teste em alta.")
    const faixas = screen.getByTestId("relatorio-faixas")
    expect(faixas.textContent).toContain("Preço R$ 8,00 a R$ 10,00")
    expect(faixas.textContent).toContain("Preço acima da faixa histórica.")
    const gat = screen.getByTestId("relatorio-gatilhos")
    expect(gat.textContent).toContain("Regra: ROE abaixo de 10%")
    expect(within(gat).getByText(/Acionado/)).toBeTruthy()
    expect(screen.queryByTestId("relatorio-noticias")).toBeNull()
    expect(screen.getByText(/sem IA\. Não é recomendação\./)).toBeTruthy()
  })

  it("sem gatilhos, contexto e faixas, mostra o texto vazio da API e esconde os opcionais", () => {
    render(<ConteudoRelatorio r={{ ...relatorioFixture, gatilhos: [], contexto: [], faixas: [], leitura_faixas: null,
                                   nome: null, motivo: null, noticias: ["Notícia sintética."] }} />)
    expect(screen.getByText("Nenhum gatilho conferido com os dados de hoje.")).toBeTruthy()
    expect(screen.queryByTestId("relatorio-contexto")).toBeNull()
    expect(screen.queryByTestId("relatorio-faixas")).toBeNull()
    expect(screen.getByTestId("relatorio-cabecalho").textContent).not.toContain("—")
    expect(screen.queryByText("Por quê:")).toBeNull()
    expect(screen.getByTestId("relatorio-noticias").textContent).toContain("Notícia sintética.")
  })

  it("a seção busca o relatório e mostra o título", async () => {
    render(<SecaoRelatorioAnalista buscar={async () => relatorioFixture} chave="t" />)
    expect(screen.getByRole("heading", { name: "🧭 Relatório do analista" })).toBeTruthy()
    expect(await screen.findByTestId("relatorio-cabecalho")).toBeTruthy()
  })
})
