import { fireEvent, render, screen, within } from "@testing-library/react"
import { describe, expect, it } from "vitest"
import { detalhadaIAFixture } from "@/test/investimentos"
import { AnaliseDetalhada } from "./AnaliseDetalhada"

const d = detalhadaIAFixture!

const abrir = () => {
  const { container } = render(<AnaliseDetalhada d={d} />)
  const det = container.querySelector("details")!
  expect(det.open).toBe(false)
  fireEvent.click(screen.getByText(d.titulo))
  return det
}

describe("Análise detalhada por ativo (4g3)", () => {
  it("começa fechada, como o toggle do Streamlit, e lista os ativos pelo rótulo", () => {
    const det = abrir()
    expect(det.open).toBe(true)
    const sel = screen.getByRole("combobox", { name: "Ativo" })
    expect(within(sel).getAllByRole("option").map((o) => o.textContent)).toEqual(["AAAA3 · Empresa A", "BBBB4 · Empresa B"])
  })

  it("questões, etapas, e a nota dos relatórios por IA logo depois do corte", () => {
    abrir()
    expect(screen.getByText("O que mudou?")).toBeInTheDocument()
    const etapas = screen.getAllByRole("region").map((r) => r.getAttribute("aria-label"))
    expect(etapas).toEqual([
      "Etapa 1", "Etapa 2", "Etapa 3", "Etapa 13", "Referência · carteira recomendada do Portfólio Global",
      "Portfolio Fit pelas regras da sua política",
    ])
    const nota = screen.getByText(d.nota_relatorios_ia)
    const e2 = screen.getByRole("region", { name: "Etapa 2" })
    const e3 = screen.getByRole("region", { name: "Etapa 3" })
    expect(e2.compareDocumentPosition(nota) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(nota.compareDocumentPosition(e3) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  })

  it("blocos novos: grade, tabela, citações, pares, gatilhos, destaque e etapa em preparação", () => {
    abrir()
    expect(screen.getByText("ROE")).toBeInTheDocument()
    const tab = screen.getByRole("table")
    expect(within(tab).getByText("R$ 10,00")).toHaveAttribute("style", expect.stringContaining("color: var(--cor-negativo)"))
    expect(screen.getByText("Receita cresceu.")).toBeInTheDocument()
    expect(screen.getByText("— Release 3T")).toBeInTheDocument()
    expect(within(screen.getByRole("region", { name: "Etapa 3" })).getByText("em preparação")).toBeInTheDocument()
    expect(screen.getByText("⚠")).toHaveAttribute("style", expect.stringContaining("color: var(--cor-negativo)"))
    expect(screen.getByText("Reavaliar tese")).toHaveAttribute("style", expect.stringContaining("color: var(--cor-alerta)"))
    expect(screen.getByRole("region", { name: "Etapa 13" })).toHaveAttribute("style", expect.stringContaining("border-left: 4px solid var(--cor-alerta)"))
  })

  it("só http vira link", () => {
    abrir()
    expect(screen.getByText("R$ 10,00").closest("a")).toBeNull()
    expect(screen.getByRole("link", { name: "fonte" })).toHaveAttribute("href", "https://exemplo.test/f")
  })

  it("referência, substituição, Portfolio Fit inerte, avisos e detalhes do ativo", () => {
    abrir()
    expect(screen.getByText("AAAA3 está no modelo.")).toBeInTheDocument()
    expect(screen.getByText("Substituição sugerida · AAAA3")).toBeInTheDocument()
    expect(screen.getByText("CCCC3 é melhor na qualidade.")).toBeInTheDocument()
    expect(screen.getByText("Portfolio Fit")).toBeInTheDocument()
    expect(screen.getByText(d.nota_portfolio_fit)).toBeInTheDocument()
    expect(screen.queryByRole("button", { name: /Gerar|Resumir/ })).toBeNull()
    expect(screen.getByRole("list", { name: "Dados que faltaram neste ativo" })).toHaveTextContent("Preço: sem cotação recente")
  })

  it("Portfolio Fit pelas regras (4g4): nível na cor do tom, bloqueios, listas e vazio", () => {
    abrir()
    const fit = screen.getByRole("region", { name: "Portfolio Fit pelas regras da sua política" })
    expect(within(fit).getByText("Baixo")).toHaveAttribute("style", expect.stringContaining("color: var(--cor-negativo)"))
    expect(within(fit).getByText("Limites da política violados")).toBeInTheDocument()
    expect(within(fit).getByText("Peso do ativo acima do limite")).toBeInTheDocument()
    expect(within(fit).getByText("Classe acima do alvo")).toBeInTheDocument()
    // "A favor" vazio mostra o texto de dado ausente, como no Streamlit.
    expect(within(fit).getByText("Dado não disponível.")).toBeInTheDocument()
    const cen = screen.getByRole("status")
    expect(within(cen).getByText(d.aviso_cenario!.frase)).toBeInTheDocument()
    expect(within(cen).getByText("Selic publicada acima da premissa")).toBeInTheDocument()
    expect(within(cen).getByText(d.aviso_cenario!.nota)).toBeInTheDocument()
    // O cartão vem antes da nota da leitura por LLM, que continua inerte.
    const nota = screen.getByText(d.nota_portfolio_fit)
    expect(fit.compareDocumentPosition(nota) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  })

  it("sem fit nem aviso de cenário, nada aparece no lugar", () => {
    render(<AnaliseDetalhada d={{ ...d, aviso_cenario: null }} />)
    fireEvent.click(screen.getByText(d.titulo))
    fireEvent.change(screen.getByRole("combobox", { name: "Ativo" }), { target: { value: "1" } })
    expect(screen.queryByRole("region", { name: "Portfolio Fit pelas regras da sua política" })).toBeNull()
    expect(screen.queryByRole("status")).toBeNull()
  })

  it("trocar de ativo troca o conteúdo; sem relatórios, sem a nota da IA", () => {
    abrir()
    fireEvent.change(screen.getByRole("combobox", { name: "Ativo" }), { target: { value: "1" } })
    expect(screen.getByText("BBBB4 não foi identificado na carteira nem no modelo.")).toBeInTheDocument()
    expect(screen.queryByText(d.nota_relatorios_ia)).toBeNull()
    expect(screen.queryByText("O que mudou?")).toBeNull()
    expect(screen.getByText(d.nota_portfolio_fit)).toBeInTheDocument()
  })
})
