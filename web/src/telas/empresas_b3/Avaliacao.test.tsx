import { render, screen, within } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"
import { AbaAvaliacaoB3 } from "./Avaliacao"
import type { AvaliacaoB3 } from "./tipos"

// Dados 100% sintéticos (repositório público): tickers, nomes e números inventados.
afterEach(() => vi.unstubAllGlobals())

const ok: AvaliacaoB3 = {
  titulo: "🧠 Avaliação de Portfólio B3",
  intro: "Julga a carteira da aba **Criação de Portfólio**. Responde: *é coerente?*",
  estado: "ok",
  mensagem: null,
  nota: "A análise por LLM continua no Streamlit.",
  avisos: ["Aviso sintético."],
  detalhes: ["Detalhe sintético."],
  carteira: {
    nome: "Carteira Sintética",
    cards: [
      { rotulo: "Ativos", valor: "2", sub: "na carteira", mod: "neu" },
      { rotulo: "Alpha vs Selic", valor: "-1.5%", sub: "média", mod: "neg" },
      { rotulo: "Score médio", valor: "70.0", sub: "média", mod: "pos" },
    ],
    itens: [
      { ticker: "BBBB4", nome: "Beta Bancos SA", setor: "Financeiro", segmento: "Bancos", peso: "60.0%", logo: "https://exemplo.test/bbbb4.png" },
      { ticker: "AAAA3", nome: "Alfa Energia SA", setor: "Energia", segmento: "", peso: "40.0%", logo: null },
    ],
  },
  portao: { titulo: "Portão de inteligência", aberto: true, nota: null, legenda: "Legenda sintética.",
            linhas: [{ tipo: "vetado", texto: "**CCCC11** vetada (motivo sintético)." }] },
  macro: {
    ano: 2025,
    titulo: "🌐 Cenário Macroeconômico — 2025",
    cards: [
      { rotulo: "Selic a.a.", valor: "12.00%", delta: "▲ 2.00 p.p. vs 2024", cor: false },
      { rotulo: "IPCA", valor: "4.00%", delta: "▼ 1.00 p.p. vs 2024", cor: true },
      { rotulo: "USD / BRL", valor: "R$ 5.00", delta: "—", cor: null },
    ],
  },
}

function mockar(corpo: unknown, status = 200) {
  const fn = vi.fn(async (_u: string) => new Response(JSON.stringify(corpo), { status }))
  vi.stubGlobal("fetch", fn)
  return fn
}

describe("AbaAvaliacaoB3", () => {
  it("monta carteira, portão e cenário macro com a cor no delta", async () => {
    const fn = mockar(ok)
    render(<AbaAvaliacaoB3 />)
    expect(await screen.findByRole("heading", { name: ok.titulo })).toBeTruthy()
    expect(new URL(fn.mock.calls[0][0]).pathname).toBe("/api/empresas-b3/avaliacao")
    expect(screen.getByText("Criação de Portfólio").tagName).toBe("STRONG")
    expect(screen.getByText("é coerente?").tagName).toBe("EM")

    const carteira = screen.getByRole("region", { name: "Carteira Sintética" })
    expect(within(carteira).getByTestId("kpi-carteira-1").textContent).toContain("-1.5%")
    const itens = within(screen.getByRole("list", { name: "Empresas da carteira" })).getAllByRole("listitem")
    expect(itens.map((li) => li.textContent)).toEqual(["BBBBB460.0%", "AAAAA340.0%"])
    expect(screen.getByTestId("item-AAAA3").getAttribute("title")).toBe("Alfa Energia SA · Energia")
    expect(screen.getByTestId("item-BBBB4").querySelector("img")!.getAttribute("src")).toBe("https://exemplo.test/bbbb4.png")

    const portao = screen.getByText("Portão de inteligência").closest("details")!
    expect(portao.open).toBe(true)
    expect(within(portao).getByText("CCCC11").tagName).toBe("STRONG")

    const macro = screen.getByRole("region", { name: ok.macro!.titulo })
    expect(within(macro).getByTestId("macro-0").textContent).toBe("Selic a.a.12.00%▲ 2.00 p.p. vs 2024")
    expect(screen.getByTestId("delta-macro-0").dataset.tom).toBe("negativo")
    expect(screen.getByTestId("delta-macro-1").dataset.tom).toBe("positivo")
    expect(screen.getByTestId("delta-macro-2").dataset.tom).toBe("neutro")

    expect(within(screen.getByRole("list", { name: "Avisos" })).getByText(/Aviso sintético/)).toBeTruthy()
    expect(screen.getByText(/Detalhe sintético/)).toBeTruthy()
    expect(screen.queryByRole("status")).toBeNull()
  })

  it("sem carteira mostra só a mensagem", async () => {
    mockar({ ...ok, estado: "sem_carteira", mensagem: "Nenhuma carteira salva ainda.", avisos: [], detalhes: [],
             carteira: null, portao: null, macro: null })
    render(<AbaAvaliacaoB3 />)
    expect((await screen.findByText("Nenhuma carteira salva ainda.")).closest("[role=status]")).toBeTruthy()
    expect(screen.queryByRole("list", { name: "Empresas da carteira" })).toBeNull()
    expect(screen.queryByText("Portão de inteligência")).toBeNull()
  })

  it("carteira defasada mostra só o motivo, como o Streamlit", async () => {
    mockar({ ...ok, estado: "defasada", mensagem: "Carteira salva com a versão X.", avisos: [], detalhes: [],
             carteira: null, portao: null, macro: null })
    render(<AbaAvaliacaoB3 />)
    expect((await screen.findByText("Carteira salva com a versão X.")).closest("[role=status]")).toBeTruthy()
    expect(screen.queryByRole("region", { name: "Carteira Sintética" })).toBeNull()
  })

  it("erro da API vira mensagem de falha", async () => {
    mockar({ detail: "erro" }, 500)
    render(<AbaAvaliacaoB3 />)
    expect(await screen.findByRole("alert")).toBeTruthy()
  })
})
