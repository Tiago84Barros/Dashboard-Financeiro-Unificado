import { fireEvent, render, screen, within } from "@testing-library/react"
import { describe, expect, it, vi } from "vitest"
import { tesouroPainelFixture } from "@/test/investimentos"
import { PainelVendaTesouro } from "./PainelVendaTesouro"
import type { PainelVenda } from "./tipos"

vi.mock("recharts", async (original) => {
  const { comContainerFixo } = await import("@/test/recharts")
  return comContainerFixo(await original<typeof import("recharts")>())
})

vi.stubGlobal("matchMedia", vi.fn().mockReturnValue({ matches: true, addEventListener: vi.fn(), removeEventListener: vi.fn() }))

if (!tesouroPainelFixture.tem_titulos || !tesouroPainelFixture.painel) throw new Error("fixture")
const painel: PainelVenda = tesouroPainelFixture.painel

describe("Painel de venda do Tesouro", () => {
  it("título, chips com negrito e tom, texto da API sem virar HTML", () => {
    render(<PainelVendaTesouro p={painel} />)
    expect(screen.getByRole("heading", { name: "🏦 Tesouro Direto — levar até o vencimento ou vender antes" })).toBeInTheDocument()
    const chips = screen.getByTestId("chips-estado")
    expect(within(chips).getByText("01/12/2026").tagName).toBe("B")
    expect(within(chips).getByText("01/12/2026").style.color).toBe("var(--cor-positivo)")
    expect(within(chips).getByText("20/11/2026").style.color).toBe("var(--cor-alerta)")
    // "<b>sem</b>" é texto literal do payload: nunca vira marcação.
    expect(chips).toHaveTextContent("Posição de 20/11/2026 <b>sem</b> recálculo")
    expect(screen.getByTestId("card-venda-TPRE2028")).toHaveTextContent("O ágio <b>paga</b> a troca.")
  })

  it("hero com o veredito, a pergunta, a manchete e os quatro números", () => {
    render(<PainelVendaTesouro p={painel} />)
    const hero = screen.getByTestId("hero-venda")
    expect(hero.dataset.veredito).toBe("VENDER")
    expect(hero.style.borderLeft).toContain("var(--cor-alerta)")
    expect(hero).toHaveTextContent("Levar até o vencimento ou vender antes?")
    expect(hero).toHaveTextContent("Venda 1 dos 2 títulos")
    expect(hero).toHaveTextContent("O ágio do TPRE2028 paga a troca.")
    const kpis = within(screen.getByTestId("kpis-venda"))
    for (const k of painel.hero.kpis) {
      expect(kpis.getByText(k.rotulo)).toBeInTheDocument()
      expect(kpis.getByText(k.valor)).toBeInTheDocument()
    }
  })

  it("um card por título, no tom do veredito, com selo, motivo e células", () => {
    render(<PainelVendaTesouro p={painel} />)
    expect(screen.getByRole("heading", { name: "Veredito por título" })).toBeInTheDocument()
    const levar = screen.getByTestId("card-venda-TIPCA2029")
    expect(levar.dataset.veredito).toBe("LEVAR")
    expect(levar.style.borderTop).toContain("var(--cor-positivo)")
    expect(levar).toHaveTextContent("vence em 15/05/2029")
    expect(levar).toHaveTextContent("✓ Leve até o vencimento")
    expect(within(levar).getByTestId("motivo")).toHaveTextContent("A taxa contratada segue acima da oferta.")
    expect(within(levar).getByText("R$ 1.300,00")).toBeInTheDocument()
    expect(screen.getByTestId("card-venda-TPRE2028").style.borderTop).toContain("var(--cor-alerta)")
  })

  it("barras com as três séries do Streamlit", () => {
    render(<PainelVendaTesouro p={painel} />)
    const barras = screen.getByRole("img", { name: "Investido, líquido se vender hoje e líquido no vencimento, por título" })
    expect(barras).toBeInTheDocument()
    for (const nome of ["Investido", "Líquido se vender hoje", "Líquido no vencimento"]) {
      expect(within(barras).getAllByText(nome).length).toBeGreaterThan(0)
    }
  })

  it("seletor começa no título de destaque e troca o gráfico", () => {
    render(<PainelVendaTesouro p={painel} />)
    expect(screen.getByTestId("frase-destaque")).toHaveTextContent("O TPRE2028 é o mais vantajoso de vender.")
    const seletor = screen.getByLabelText("Qual título você quer ver no gráfico") as HTMLSelectElement
    expect(seletor.value).toBe("1")
    expect(screen.getByTestId("grafico-titulo").dataset.titulo).toBe("TPRE2028")
    expect(screen.getByRole("img", { name: "TPRE2028: Marcação em %" })).toBeInTheDocument()
    expect(screen.queryByTestId("final-vencimento")).not.toBeInTheDocument()

    fireEvent.change(seletor, { target: { value: "0" } })
    expect(screen.getByTestId("grafico-titulo").dataset.titulo).toBe("TIPCA2029")
    expect(screen.getByRole("img", { name: "TIPCA2029: Em reais (depende do IPCA)" })).toBeInTheDocument()
    // Sem dois pontos de marcação não há painel de oscilação.
    expect(screen.queryByRole("img", { name: /Marcação em %/ })).not.toBeInTheDocument()
    expect(screen.getByTestId("final-vencimento")).toHaveTextContent("Líquido no vencimento: R$ 1.300,00")
  })

  it("líquido no vencimento abaixo de todas as linhas brutas continua desenhado", () => {
    // Título perto do vencimento e sem série histórica: o IR leva o líquido para
    // baixo do domínio automático do eixo Y, que descartaria o losango.
    const g = {
      rotulo: "TPRE2027", nome: "TPRE2027", prazo: "", titulo_reais: "Em reais",
      titulo_oscilacao: null, mercado: [], curva: [],
      trajetoria: [{ data: "2026-12-01", valor: 9900 }, { data: "2027-01-01", valor: 9967 }],
      final: { data: "2027-01-01", valor: 9522, texto: "R$ 9.522,00" }, oscilacao: [],
    }
    render(<PainelVendaTesouro p={{ ...painel, graficos: { titulo: "", nota: "", pergunta: "Qual título você quer ver no gráfico",
      destaque: 0, frase_destaque: "", itens: [g] } }} />)
    const grafico = screen.getByRole("img", { name: "TPRE2027: Em reais" })
    expect(within(grafico).getByText("R$ 9.522,00")).toBeInTheDocument()
  })

  it("sem gráficos e sem barras, só o hero e os cards", () => {
    render(<PainelVendaTesouro p={{ ...painel, graficos: null, barras: [] }} />)
    expect(screen.getByTestId("hero-venda")).toBeInTheDocument()
    expect(screen.queryByRole("img", { name: /por título/ })).not.toBeInTheDocument()
    expect(screen.queryByTestId("grafico-titulo")).not.toBeInTheDocument()
  })
})
