import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import type { TrajetoriaMacro as Trajetoria } from "./tipos"
import { TrajetoriaMacro } from "./TrajetoriaMacro"

// Dados 100% sintéticos (repositório público): tickers e números inventados.
type Pendente = { url: string; resolver: (v: Trajetoria) => void; falhar: (status: number) => void }
let pedidos: Pendente[]

beforeEach(() => {
  pedidos = []
  vi.stubGlobal("fetch", vi.fn((url: string) => new Promise((ok) => {
    const u = new URL(url)
    pedidos.push({
      url: `${u.pathname}${u.search}`,
      resolver: (v) => ok({ ok: true, status: 200, json: async () => v }),
      falhar: (status) => ok({ ok: false, status, json: async () => ({ detail: "falha sintética" }) }),
    })
  })))
})
afterEach(() => { vi.unstubAllGlobals() })

const textos = { titulo: "🕰️ Trajetória sintética", legenda: "Legenda da trajetória.", botao: "Calcular trajetória" }
const colunas: Trajetoria["colunas"] = [
  { chave: "ativo", rotulo: "Ativo" }, { chave: "peso_fundamental", rotulo: "Peso fundamental" },
  { chave: "peso_contextual", rotulo: "Peso contextual" }, { chave: "delta_peso", rotulo: "Δ peso" },
  { chave: "impacto_macro", rotulo: "Impacto macro" }, { chave: "cobertura", rotulo: "Cobertura" },
]

function trajetoria(extra: Partial<Trajetoria> = {}): Trajetoria {
  return {
    titulo: textos.titulo, legenda: textos.legenda, detalhes: ["Viés sintético."], botao: textos.botao,
    rotulo_ano: "Data de corte reconstruída", colunas, anos: [2026, 2025],
    por_ano: {
      2026: [{ ativo: "USAA", peso_fundamental: 0.6, peso_contextual: 0.55, delta_peso: -0.05, impacto_macro: -1.25, cobertura: 1 },
             { ativo: "USBB", peso_fundamental: 0.4, peso_contextual: 0.45, delta_peso: 0.05, impacto_macro: 0.5, cobertura: null }],
      2025: [{ ativo: "USBB", peso_fundamental: 0.4, peso_contextual: 0.5, delta_peso: 0.1, impacto_macro: 2, cobertura: 0.5 }],
    },
    avisos: [], erro: null, ...extra,
  }
}

async function calcular(t: Trajetoria | null = trajetoria()) {
  render(<TrajetoriaMacro textos={textos} valores={{ modo: "a", n: 10, teto: false }} />)
  fireEvent.click(screen.getByRole("button", { name: textos.botao }))
  await waitFor(() => expect(pedidos.length).toBe(1))
  if (t) await act(async () => pedidos[0].resolver(t))
}

describe("TrajetoriaMacro", () => {
  it("só calcula no botão, com os controles da carteira rodada", async () => {
    render(<TrajetoriaMacro textos={textos} valores={{ modo: "a", n: 10 }} />)
    expect(screen.getByText(textos.titulo)).toBeInTheDocument()
    expect(screen.getByText(textos.legenda)).toBeInTheDocument()
    expect(pedidos).toHaveLength(0)
    expect(screen.queryByRole("table")).not.toBeInTheDocument()
  })

  it("mostra o ano mais recente com os formatos do Streamlit e troca de ano", async () => {
    await calcular()
    expect(pedidos[0].url).toMatch(/^\/api\/empresas-americanas\/criacao\/trajetoria\?modo=a&n=10&teto=false&acompanhamento=[0-9a-f-]{36}$/)
    const seletor = screen.getByLabelText("Data de corte reconstruída") as HTMLSelectElement
    expect(seletor.value).toBe("2026")
    const tabela = screen.getByRole("table", { name: `${textos.titulo} — 2026` })
    const linhas = within(tabela).getAllByRole("row")
    expect(linhas[1]).toHaveTextContent("USAA60,00%55,00%-5,00%-1,2100,00%")
    expect(linhas[2]).toHaveTextContent("USBB40,00%45,00%+5,00%+0,5N/D")
    fireEvent.change(seletor, { target: { value: "2025" } })
    const outra = screen.getByRole("table", { name: `${textos.titulo} — 2025` })
    expect(within(outra).getAllByRole("row")[1]).toHaveTextContent("USBB40,00%50,00%+10,00%+2,050,00%")
  })

  it("falha da trajetória vira texto neutro e detalhe, sem tabela", async () => {
    await calcular(trajetoria({ erro: "Trajetória indisponível.", anos: [], por_ano: {}, detalhes: ["Banco ausente."] }))
    expect(screen.queryByRole("alert")).not.toBeInTheDocument()
    expect(screen.getByText("Trajetória indisponível.")).toBeInTheDocument()
    expect(screen.queryByRole("table")).not.toBeInTheDocument()
    expect(screen.getByText("Banco ausente.")).toBeInTheDocument()
  })

  it("erro de rede vira alerta e o botão volta", async () => {
    await calcular(null)
    await act(async () => pedidos[0].falhar(500))
    expect(screen.getByRole("alert")).toBeInTheDocument()
    expect(screen.getByRole("button", { name: textos.botao })).not.toBeDisabled()
  })
})
