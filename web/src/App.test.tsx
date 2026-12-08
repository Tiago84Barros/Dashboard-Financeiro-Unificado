import { render, screen } from "@testing-library/react"
import { describe, expect, it, vi } from "vitest"
import { dashboardFixture } from "@/test/fixture"

vi.mock("@/lib/api", () => ({ buscarDashboard: vi.fn().mockResolvedValue(dashboardFixture) }))

import App from "./App"

describe("App", () => {
  it("abre no Dashboard Geral, com o menu das nove telas", async () => {
    window.location.hash = ""
    render(<App />)
    expect(await screen.findByLabelText("Indicadores financeiros principais")).toBeInTheDocument()
    expect(screen.getAllByRole("link")).toHaveLength(9)
  })
})
