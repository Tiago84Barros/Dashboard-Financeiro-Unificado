import { render, screen, within } from "@testing-library/react"
import { describe, expect, it } from "vitest"
import { visaoGeralIAFixture } from "@/test/investimentos"
import { VisaoGeral } from "./VisaoGeral"

const v = visaoGeralIAFixture!

describe("Visão geral da carteira (4g2)", () => {
  it("resumo: indicadores, alocação, concentração, cenário, alerta, evento e revisão", () => {
    render(<VisaoGeral v={v} />)
    expect(screen.getByText("Patrimônio")).toBeInTheDocument()
    expect(screen.getByText("desde o início R$ 480,00")).toBeInTheDocument()
    const aloc = screen.getByRole("table", { name: "Alocação vs alvo" })
    expect(within(aloc).getByText("+10,0 pp")).toHaveAttribute("style", expect.stringContaining("color: var(--cor-alerta)"))
    expect(screen.getByText("Logística")).toBeInTheDocument()
    expect(screen.getByText("Juros em queda.")).toHaveAttribute("style", expect.stringContaining("color: var(--cor-alerta)"))
    expect(screen.getByRole("note")).toHaveTextContent("justificar revisão do cenário")
    expect(screen.getByText("CCCC11 acima do limite por ativo.")).toHaveAttribute("style", expect.stringContaining("border-color: var(--cor-negativo)"))
    expect(screen.getByText("Resultado trimestral", { exact: false })).toHaveTextContent("15/01/2027 · AAAA3")
    expect(screen.getByText("— Margem caiu")).toBeInTheDocument()
  })

  it("lista com itens não mostra o texto de vazio; lista vazia mostra", () => {
    render(<VisaoGeral v={v} />)
    expect(screen.queryByText("Nenhum ativo pede revisão agora.")).toBeNull()
    expect(screen.getByText("Nenhum limite ou faixa da sua estratégia foi ultrapassado.")).toBeInTheDocument()
  })

  it("premissa, cálculos do sistema e a tabela por ativo", () => {
    render(<VisaoGeral v={v} />)
    expect(screen.getByText("Premissa de toda análise")).toBeInTheDocument()
    expect(screen.getByText("alvo 40%", { exact: false })).toBeInTheDocument()
    const calc = screen.getByRole("table", { name: "Alocação por classe" })
    expect(within(calc).getByText("35,0% a 45,0%")).toBeInTheDocument()
    expect(within(calc).getByRole("cell", { name: "Acima" })).toHaveAttribute("style", expect.stringContaining("color: var(--cor-alerta)"))
    expect(screen.getByText("HHI 0,30 · ≈ 3,3 iguais · base carteira")).toBeInTheDocument()
    const tab = screen.getByRole("table", { name: "Ativos da carteira" })
    expect(within(tab).getAllByRole("row")).toHaveLength(3)
    expect(within(tab).getByText("Reavaliar tese")).toHaveAttribute("style", expect.stringContaining("color: var(--cor-alerta)"))
  })

  it("sem cálculos e sem ativos: só resumo e premissa", () => {
    render(<VisaoGeral v={{ ...v, calculos: null, tabela: [] }} />)
    expect(screen.queryByText(/Cálculos da carteira/)).toBeNull()
    expect(screen.queryByRole("table", { name: "Ativos da carteira" })).toBeNull()
    expect(screen.getByText("Resumo da carteira")).toBeInTheDocument()
  })
})
