import { render, screen } from "@testing-library/react"
import { beforeEach, describe, expect, it, vi } from "vitest"
import { dashboardFixture } from "@/test/fixture"
import type { Dashboard } from "@/types"

const buscar = vi.hoisted(() => vi.fn())
vi.mock("@/lib/api", () => ({ buscarDashboard: buscar }))

import App from "./App"

const com = (meta: Partial<Dashboard["meta"]>): Dashboard =>
  ({ ...dashboardFixture, meta: { ...dashboardFixture.meta, ...meta } })

describe("App: seção do caixa", () => {
  beforeEach(() => buscar.mockReset())

  it("com caixa, mostra a leitura do mês e a evolução financeira", async () => {
    buscar.mockResolvedValue(dashboardFixture)
    render(<App />)
    expect(await screen.findByText("Evolução financeira")).toBeInTheDocument()
    expect(screen.getByText("Comparativo ano a ano")).toBeInTheDocument()
    expect(screen.getByText("Despesas por categoria (2026)")).toBeInTheDocument()
    expect(screen.getByText(/Leitura do mês\./)).toBeInTheDocument()
  })

  it("sem caixa, esconde a evolução financeira", async () => {
    buscar.mockResolvedValue(com({ tem_caixa: false }))
    render(<App />)
    expect(await screen.findByLabelText("Indicadores financeiros principais")).toBeInTheDocument()
    expect(screen.queryByText("Evolução financeira")).not.toBeInTheDocument()
  })
})
