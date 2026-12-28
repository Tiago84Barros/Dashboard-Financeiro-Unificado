import { fireEvent, render, screen, within } from "@testing-library/react"
import { describe, expect, it } from "vitest"
import { visaoGeralIAFixture } from "@/test/investimentos"
import { VisaoGeral } from "./VisaoGeral"

const v = visaoGeralIAFixture!
const abrir = (nome: RegExp) => fireEvent.click(screen.getByRole("button", { name: nome }))

describe("Visão geral da carteira (4g2)", () => {
  it("resumo: indicadores, alocação, concentração, cenário, alerta, evento e revisão", () => {
    render(<VisaoGeral v={v} />)
    expect(screen.getByText("Patrimônio")).toBeInTheDocument()
    expect(screen.getByText("desde o início R$ 480,00")).toBeInTheDocument()
    const aloc = screen.getByRole("list", { name: "Alocação vs alvo" })
    expect(within(aloc).getByText("+10,0 pp")).toHaveAttribute("style", expect.stringContaining("color: var(--cor-alerta)"))
    abrir(/^Concentrações \(\d+\)$/)
    expect(screen.getByText("Logística")).toBeInTheDocument()
    abrir(/Cenário/)
    expect(screen.getByText("Juros em queda.")).toHaveAttribute("style", expect.stringContaining("color: var(--cor-alerta)"))
    expect(screen.getByRole("note")).toHaveTextContent("justificar revisão do cenário")
    expect(screen.getByText("CCCC11 acima do limite por ativo.")).toHaveAttribute("style", expect.stringContaining("border-color: var(--cor-negativo)"))
    abrir(/^Próximos eventos/)
    expect(screen.getByText("Resultado trimestral", { exact: false })).toHaveTextContent("15/01/2027 · AAAA3")
    abrir(/^Ativos para revisar/)
    expect(screen.getByText("— Margem caiu")).toBeInTheDocument()
  })

  it("lista com itens não mostra o texto de vazio; lista vazia mostra", () => {
    render(<VisaoGeral v={v} />)
    abrir(/^Ativos para revisar/)
    expect(screen.queryByText("Nenhum ativo pede revisão agora.")).toBeNull()
    abrir(/^Cálculos$/)
    expect(screen.getByText("Nenhum limite ou faixa da sua estratégia foi ultrapassado.")).toBeInTheDocument()
  })

  it("premissa, cálculos do sistema e a tabela por ativo", () => {
    render(<VisaoGeral v={v} />)
    abrir(/^Objetivo e premissa$/)
    expect(screen.getByText("Premissa de toda análise")).toBeInTheDocument()
    expect(screen.getAllByText("alvo 40%", { exact: false }).length).toBeGreaterThan(1)
    abrir(/^Cálculos$/)
    const calc = screen.getByRole("table", { name: "Alocação por classe" })
    expect(within(calc).getByText("35,0% a 45,0%")).toBeInTheDocument()
    expect(within(calc).getByRole("cell", { name: "Acima" })).toHaveAttribute("style", expect.stringContaining("color: var(--cor-alerta)"))
    expect(screen.getByText("HHI 0,30 · ≈ 3,3 iguais · base carteira")).toBeInTheDocument()
    abrir(/^Todos os ativos \(2\)$/)
    const tab = screen.getByRole("table", { name: "Ativos da carteira" })
    expect(within(tab).getAllByRole("row")).toHaveLength(3)
    expect(within(tab).getByText("Reavaliar tese")).toHaveAttribute("style", expect.stringContaining("color: var(--cor-alerta)"))
  })

  it("sem cálculos e sem ativos: só resumo e premissa", () => {
    render(<VisaoGeral v={{ ...v, calculos: null, tabela: [] }} />)
    expect(screen.queryByRole("button", { name: "Cálculos" })).toBeNull()
    expect(screen.queryByRole("button", { name: /^Todos os ativos/ })).toBeNull()
    expect(screen.getByText("Resumo da carteira")).toBeInTheDocument()
  })
})
