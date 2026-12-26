import { render, screen } from "@testing-library/react"
import { beforeEach, describe, expect, it, vi } from "vitest"
import { dashboardFixture } from "@/test/fixture"
import type { Dashboard } from "@/types"

const buscar = vi.hoisted(() => vi.fn())
const buscarBloco = vi.hoisted(() => vi.fn())
vi.mock("@/lib/api", () => ({ buscarDashboard: buscar, buscarJson: buscarBloco, postarJson: vi.fn() }))

import { TelaDashboardGeral } from "./Tela"

const com = (meta: Partial<Dashboard["meta"]>): Dashboard =>
  ({ ...dashboardFixture, meta: { ...dashboardFixture.meta, ...meta } })

function zerar() {
  buscar.mockReset()
  buscarBloco.mockReset().mockResolvedValue({ imoveis: [] })
}

describe("Tela: imóveis e dívidas", () => {
  beforeEach(zerar)

  it("se a leitura dos imóveis falha, o resto do Dashboard continua", async () => {
    buscar.mockResolvedValue(dashboardFixture)
    buscarBloco.mockRejectedValue(new Error("imóveis fora do ar"))
    render(<TelaDashboardGeral />)
    expect(await screen.findByText(/imóveis fora do ar/)).toBeInTheDocument()
    expect(screen.getByLabelText("Indicadores financeiros principais")).toBeInTheDocument()
    expect(screen.getByText("Evolução financeira")).toBeInTheDocument()
  })
})

describe("Tela: seção do caixa", () => {
  beforeEach(zerar)

  it("com caixa, mostra a leitura do mês e a evolução financeira", async () => {
    buscar.mockResolvedValue(dashboardFixture)
    render(<TelaDashboardGeral />)
    expect(await screen.findByText("Evolução financeira")).toBeInTheDocument()
    expect(screen.getByText("Comparativo ano a ano")).toBeInTheDocument()
    expect(screen.getByText("Despesas por categoria (2026)")).toBeInTheDocument()
    expect(screen.getByText(/Leitura do mês\./)).toBeInTheDocument()
  })

  it("sem caixa, esconde a evolução financeira", async () => {
    buscar.mockResolvedValue(com({ tem_caixa: false }))
    render(<TelaDashboardGeral />)
    expect(await screen.findByLabelText("Indicadores financeiros principais")).toBeInTheDocument()
    expect(screen.queryByText("Evolução financeira")).not.toBeInTheDocument()
  })
})

describe("Tela: raio-x da carteira", () => {
  beforeEach(zerar)

  it("omite só o informe de custo incompleto e preserva os demais avisos", async () => {
    buscar.mockResolvedValue({
      ...dashboardFixture,
      avisos: ["Valor Investido sem linha em 2 foto(s) (Jan/26 a Fev/26)", "Exterior sem cotação na data."],
    })
    render(<TelaDashboardGeral />)
    expect(await screen.findByText(/Exterior sem cotação/)).toBeInTheDocument()
    expect(screen.queryByText(/Valor Investido sem linha/)).not.toBeInTheDocument()
  })

  it("mostra o alerta do Open Finance antes dos indicadores", async () => {
    buscar.mockResolvedValue({ ...dashboardFixture, alertas_open_finance: ["Open Finance (Rico): reconecte."] })
    render(<TelaDashboardGeral />)
    const alerta = await screen.findByText(/Open Finance \(Rico\)/)
    const kpis = screen.getByLabelText("Indicadores financeiros principais")
    expect(alerta.compareDocumentPosition(kpis) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  })

  it("com carteira, mostra o raio-x", async () => {
    buscar.mockResolvedValue(dashboardFixture)
    render(<TelaDashboardGeral />)
    expect(await screen.findByText("Raio X do portfólio investido")).toBeInTheDocument()
    expect(screen.getByTestId("metrica-top5")).toBeInTheDocument()
  })

  it("sem carteira, esconde o raio-x e não mostra os zeros que a API manda", async () => {
    // Sem carteira a API manda 0.0 nas métricas: elas não podem aparecer como valor real.
    const zerado: Dashboard = {
      ...com({ tem_carteira: false }),
      raio_x: {
        metricas: { rentabilidade: 0, pct_exterior: 0, valor_exterior: 0, n_efetivo: 0, top5_pct: 0, maior_posicao: null },
        classes: [], br_ext: { brasil: 0, exterior: 0 },
        top_posicoes: [{ rotulo: "AAA3", ticker: "AAA3", classe: "Ações", valor: 0, pct: 0, cor: null }],
        evolucao: [],
      },
    }
    buscar.mockResolvedValue(zerado)
    render(<TelaDashboardGeral />)
    expect(await screen.findByLabelText("Indicadores financeiros principais")).toBeInTheDocument()
    expect(screen.queryByText("Raio X do portfólio investido")).not.toBeInTheDocument()
    expect(screen.queryByTestId("metrica-rentabilidade")).not.toBeInTheDocument()
  })
})
