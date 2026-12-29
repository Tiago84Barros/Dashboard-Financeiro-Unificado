import { afterEach, describe, expect, it, vi } from "vitest"
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react"
import { ConteudoScoreB3, ScoreEmpresaB3 } from "./Score"
import type { ScoreB3 } from "./tipos"

vi.mock("recharts", async (original) => {
  const mod = await original<typeof import("recharts")>()
  return {
    ...mod,
    ResponsiveContainer: ({ children }: { children: React.ReactNode }) => <div style={{ width: 800, height: 400 }}>{children}</div>,
  }
})

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

// Tudo sintético: ticker AAAA3, números e textos inventados.
const score: ScoreB3 = {
  ticker: "AAAA3",
  vazio: null,
  avisos: ["Pontuação calculada sem a trilha de dividendos."],
  detalhes: ["Metodologia sintética.", "Nota com 80% dos indicadores."],
  aviso_escala: "A escala não se compara com a de outro mercado.",
  selo: { rotulo: "Forte", tipo: "forte", tom: "positivo" },
  cards: [
    { rotulo: "Pontuação fundamentalista", valor: "70,0" },
    { rotulo: "Cobertura", valor: "80%" },
    { rotulo: "ROIC", valor: "12,0%" },
    { rotulo: "Retorno do fluxo de caixa operacional", valor: "9,0%" },
  ],
  radar: [{ rotulo: "Qualidade", nota: 70 }, { rotulo: "Valor", nota: 55 }, { rotulo: "Crescimento", nota: 40 }],
  referencia: "o setor sintético",
  dossie: {
    classificacao: "Classificação quantitativa relativa a o setor sintético.",
    erro: null,
    flags: { risco: ["Risco sintético."], contexto: ["Contexto sintético."], cobertura: ["Cobertura sintética parcial."] },
    pontos_fortes: ["Força sintética."],
    invalidacao: ["Invalidação sintética."],
    criterios: [
      { trilha: "Qualidade", pontuacao: 70.25, cobertura: 80, indicadores: "ROE, ROIC" },
      { trilha: "Valor", pontuacao: null, cobertura: 0, indicadores: "P/L" },
    ],
    juros: "Sensibilidade sintética aos juros.",
    eventos: [{ data: "2026-01-02", categoria: "Fato Relevante", titulo: "Evento sintético" }],
  },
}

describe("Score da empresa B3", () => {
  it("mostra cards, selo, radar, referência e escala; o dossiê começa fechado", () => {
    render(<ConteudoScoreB3 s={score} />)
    expect(within(screen.getByTestId("kpi-score-b3-0")).getByText("70,0")).toBeTruthy()
    expect(within(screen.getByTestId("kpi-score-b3-3")).getByText("9,0%")).toBeTruthy()
    expect(screen.getByTestId("selo-score").textContent).toBe("Forte")
    expect(screen.getByRole("img", { name: "Notas por trilha de AAAA3" })).toBeTruthy()
    expect(screen.getByText("Referência da comparação: o setor sintético.")).toBeTruthy()
    expect(screen.getByText(score.aviso_escala)).toBeTruthy()
    expect(screen.getByText(`⚠️ ${score.avisos[0]}`)).toBeTruthy()
    const dossie = screen.getByTestId("dossie-b3")
    expect(dossie.hasAttribute("open")).toBe(false)
    expect(within(dossie).getByText("📄 Dossiê, classificação e critérios avançados")).toBeTruthy()
  })

  it("o dossiê traz classificação, alertas, tese, critérios, juros e eventos", () => {
    render(<ConteudoScoreB3 s={score} />)
    const dossie = screen.getByTestId("dossie-b3")
    fireEvent.click(within(dossie).getByText("📄 Dossiê, classificação e critérios avançados"))
    expect(within(dossie).getByText(score.dossie!.classificacao)).toBeTruthy()
    expect(within(dossie).getByRole("alert").textContent).toBe("Risco sintético.")
    expect(within(dossie).getByText("Contexto sintético.")).toBeTruthy()
    expect(within(dossie).queryByText(/Cobertura sintética parcial/)).toBeNull()
    expect(within(dossie).getByText("Tese / pontos fortes")).toBeTruthy()
    expect(within(dossie).getByText("Força sintética.")).toBeTruthy()
    expect(within(dossie).getByText("Invalidação sintética.")).toBeTruthy()
    expect(within(dossie).getByText("70,3")).toBeTruthy()
    expect(within(dossie).getByText("80%")).toBeTruthy()
    expect(within(dossie).getAllByText("N/D").length).toBeGreaterThan(0)
    expect(within(dossie).getByText("Sensibilidade sintética aos juros.")).toBeTruthy()
    expect(within(dossie).getByText("Evento sintético")).toBeTruthy()
  })

  it("dossiê com erro não mostra o motivo e esconde o que não veio", () => {
    const d = { ...score.dossie!, erro: "Dossiê determinístico indisponível: sintético.", juros: null, eventos: [],
                flags: { risco: [], contexto: [], cobertura: [] } }
    render(<ConteudoScoreB3 s={{ ...score, dossie: d }} />)
    const dossie = screen.getByTestId("dossie-b3")
    expect(within(dossie).queryByText(/indisponível/)).toBeNull()
    expect(within(dossie).queryByRole("alert")).toBeNull()
    expect(within(dossie).queryByText("Sensibilidade aos juros brasileiros")).toBeNull()
    expect(within(dossie).queryByText("Eventos societários recentes (CVM)")).toBeNull()
  })

  it("score vazio mostra só a mensagem, os avisos e os detalhes", () => {
    render(<ConteudoScoreB3 s={{ ticker: "AAAA3", vazio: "A pontuação desta empresa não pôde ser calculada agora.",
                                 avisos: [], detalhes: ["Score da empresa: RuntimeError."], aviso_escala: "" }} />)
    expect(screen.getByRole("status").textContent).toBe("A pontuação desta empresa não pôde ser calculada agora.")
    expect(screen.queryByTestId("selo-score")).toBeNull()
    expect(screen.queryByTestId("dossie-b3")).toBeNull()
  })

  it("busca a rota própria do score com o ticker codificado", async () => {
    const fn = vi.fn(async () => new Response(JSON.stringify(score)))
    vi.stubGlobal("fetch", fn)
    render(<ScoreEmpresaB3 ticker="AAAA3" />)
    expect(screen.getByRole("heading", { name: "🏆 Score e critérios de avaliação" })).toBeTruthy()
    expect(await screen.findByTestId("selo-score")).toBeTruthy()
    const url = new URL(String((fn.mock.calls[0] as unknown[])[0]), "http://127.0.0.1")
    expect(url.pathname).toBe("/api/empresas-b3/empresa/AAAA3/score")
  })
})
