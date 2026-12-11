import { render, screen, within } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"
import { alertasFixture, alertasIncompletoFixture, alertasVazioFixture, mockarApi } from "@/test/investimentos"
import { AnaliseAlertas } from "./AnaliseAlertas"

afterEach(() => vi.unstubAllGlobals())

describe("Análise › Alertas", () => {
  it("lista os alertas na ordem do núcleo, com o título do nível e sem interpretar HTML", async () => {
    mockarApi({ alertas: alertasFixture })
    render(<AnaliseAlertas />)
    const red = await screen.findByTestId("alerta-red")
    const itens = screen.getAllByRole("listitem")
    expect(itens.map((i) => i.dataset.testid)).toEqual(["alerta-red", "alerta-yellow", "alerta-green"])
    expect(red).toHaveTextContent("Risco")
    expect(red).toHaveTextContent("Vacância alta")
    expect(red).toHaveTextContent("CCCC11 com vacância de 20% <b>.")
    expect(red.querySelector("b")).toBeNull()
    expect(within(red).getByText("Risco").getAttribute("style")).toContain("var(--cor-negativo)")
    expect(within(screen.getByTestId("alerta-green")).getByText("Oportunidade").getAttribute("style")).toContain("var(--cor-positivo)")
  })

  it("sem alertas mostra a mensagem de sucesso", async () => {
    mockarApi({ alertas: alertasVazioFixture })
    render(<AnaliseAlertas />)
    expect(await screen.findByText(/Nenhum alerta identificado/)).toHaveTextContent("Nenhum alerta identificado — portfólio dentro dos parâmetros.")
    expect(screen.queryAllByRole("listitem")).toHaveLength(0)
  })

  it("sem fundamentos não mostra sucesso: avisa a avaliação incompleta", async () => {
    mockarApi({ alertas: alertasIncompletoFixture })
    render(<AnaliseAlertas />)
    const msg = await screen.findByText(/avaliação está incompleta/)
    expect(msg).not.toHaveTextContent("✅")
    expect(msg.getAttribute("style")).toContain("var(--cor-alerta)")
    expect(screen.queryByText(/dentro dos parâmetros/)).toBeNull()
    expect(screen.getByText(/Sem fundamentos para CCCC11, DDDD11/)).toBeInTheDocument()
  })
})
