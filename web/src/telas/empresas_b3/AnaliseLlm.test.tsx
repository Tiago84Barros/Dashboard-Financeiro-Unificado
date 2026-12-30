import { fireEvent, render, screen, within } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"
import { PainelAnaliseLlm } from "./AnaliseLlm"
import type { AnaliseLlmB3, EmpresaAnaliseB3 } from "./tipos"

// Dados 100% sintéticos (repositório público). A LLM nunca é chamada: o fetch é simulado.
afterEach(() => vi.unstubAllGlobals())

const empresa: EmpresaAnaliseB3 = {
  ticker: "AAAA3",
  cabecalho: "🟢 AAAA3  —  BARATA  •  60.0%  [FORTE]",
  veto: null,
  ressalva: "⚠️ Ressalva do parecer: motivo **sintético**.",
  sintese: "Síntese sintética.",
  kpis_dossie: [{ rotulo: "Preço", valor: "R$ 10,00", sub: "data sintética", mod: "neu" }],
  secoes: [{ titulo: "Tese", texto: "Tese sintética." }],
  flags: [{ titulo: "Riscos", icone: "🔴", itens: ["Flag sintética."] }],
  riscos: [{ titulo: "Risco A", texto: "Texto do risco.", monitorar: "Indicador X" }],
  sensibilidade: ["Selic ↑ negativo"],
  catalisadores: [{ titulo: "Catalisador A", texto: "Texto do catalisador.", gatilho: "2026" }],
  monitoramento: "Acompanhar o trimestre.",
  cenarios: [{ cenario: "Base", probabilidade: "60%", impacto: "+5%", fundamentacao: "Fundamento sintético." }],
  score_detalhado: [{ criterio: "Governança", nota: "8", peso: "20%", justificativa: "Justa.", evidencia: "Doc." }],
  adequacao: null,
  alerta: "Alerta sintético.",
  conclusao: { linhas: [{ rotulo: "Valor", texto: "barata" }], tese: "Tese final sintética." },
  metricas: [],
}

const resultado: AnaliseLlmB3 = {
  avisos: ["Aviso sintético."],
  detalhes: ["Detalhe sintético."],
  falha: null,
  consolidado: {
    kpis: [{ rotulo: "Perspectiva", valor: "Moderada", sub: "carteira", mod: "pos" }],
    resumo: [{ titulo: null, texto: "Resumo **executivo** sintético." }],
    fortes: ["Forte sintético."],
    fracos: ["Fraco sintético."],
    estrategico: [],
    riscos: [{ titulo: "Juros", texto: "Texto.", expostos: "AAAA3", monitorar: "Copom" }],
    catalisadores: [],
    adequacao: null,
  },
  alocacao: {
    nota: "Nota da alocação sintética.",
    cards: [
      { ticker: "AAAA3", nome: "Alfa Energia SA", peso: "60.0%", delta: "▲ 10.0pp", delta_tom: "pos", forca: "FORTE",
        perspectiva: "forte", logo: null },
      { ticker: "BBBB4", nome: "Beta Bancos SA", peso: "40.0%", delta: "▼ 10.0pp", delta_tom: "neg", forca: "FRACA",
        perspectiva: "fraca", logo: "https://exemplo.test/bbbb4.png" },
    ],
  },
  empresas: [empresa, { ...empresa, ticker: "BBBB4", cabecalho: "🔴 BBBB4", ressalva: null,
                        veto: "🚫 Parecer recomenda VETO: motivo sintético." }],
  conclusao: "Conclusão **estratégica** sintética.",
}

function mockar(corpo: unknown, status = 200) {
  const fn = vi.fn(async (u: string, _init?: RequestInit) => {
    const caminho = new URL(u).pathname
    if (caminho === "/api/chat/token") return new Response(JSON.stringify({ cabecalho: "X-Token", token: "t" }))
    return new Response(JSON.stringify(corpo), { status })
  })
  vi.stubGlobal("fetch", fn)
  return fn
}

describe("PainelAnaliseLlm", () => {
  it("antes de executar só convida e não chama a API", () => {
    const fn = mockar(resultado)
    render(<PainelAnaliseLlm />)
    expect(screen.getByRole("heading", { name: "🤖 Análise Qualitativa via LLM" })).toBeTruthy()
    expect(screen.getByText("🚀 Executar Análise LLM", { selector: "strong" })).toBeTruthy()
    expect(screen.queryByRole("button", { name: "🗑️ Limpar" })).toBeNull()
    expect(fn).not.toHaveBeenCalled()
  })

  it("executa com o token, desenha o relatório e limpa só a tela", async () => {
    const fn = mockar(resultado)
    render(<PainelAnaliseLlm />)
    fireEvent.click(screen.getByRole("button", { name: "🚀 Executar Análise LLM" }))
    expect(await screen.findByRole("heading", { name: "🏁 Conclusão Estratégica" })).toBeTruthy()

    const post = fn.mock.calls.find((c) => new URL(c[0]).pathname === "/api/chat/portfolio-b3/analise")!
    expect(post[1]!.method).toBe("POST")
    expect(JSON.parse(String(post[1]!.body))).toEqual({ acompanhamento: expect.stringMatching(/^[a-f0-9-]{36}$/) })
    expect((post[1]!.headers as Record<string, string>)["X-Token"]).toBe("t")

    expect(screen.getByTestId("kpi-analise-0").textContent).toContain("Moderada")
    expect(screen.getByText("executivo").tagName).toBe("STRONG")
    expect(screen.getByText(/Forte sintético/)).toBeTruthy()
    expect(within(screen.getByRole("list", { name: "Avisos" })).getByText(/Aviso sintético/)).toBeTruthy()
    expect(screen.getByText(/Detalhe sintético/)).toBeTruthy()

    const pesos = within(screen.getByRole("list", { name: "Pesos sugeridos" })).getAllByRole("listitem")
    expect(pesos.map((li) => li.dataset.testid)).toEqual(["alocacao-AAAA3", "alocacao-BBBB4"])
    expect(screen.getByTestId("delta-AAAA3").dataset.tom).toBe("pos")
    expect(screen.getByTestId("delta-BBBB4").dataset.tom).toBe("neg")

    const a = screen.getByTestId("empresa-AAAA3") as HTMLDetailsElement
    expect(a.tagName).toBe("DETAILS")
    expect(a.open).toBe(false)
    expect(within(a).getByText("sintético").tagName).toBe("STRONG")
    expect(within(a).getByRole("table", { name: "Cenários AAAA3" })).toBeTruthy()
    expect(within(a).getByRole("table", { name: "Score qualitativo AAAA3" })).toBeTruthy()
    expect(within(screen.getByTestId("empresa-BBBB4")).getByRole("alert").textContent).toContain("VETO")

    fireEvent.click(screen.getByRole("button", { name: "🗑️ Limpar" }))
    expect(screen.queryByRole("heading", { name: "🏁 Conclusão Estratégica" })).toBeNull()
    expect(screen.getByText("🚀 Executar Análise LLM", { selector: "strong" })).toBeTruthy()
    expect(fn.mock.calls.filter((c) => new URL(c[0]).pathname === "/api/chat/portfolio-b3/analise")).toHaveLength(1)
  })

  it("falha parcial aparece como alerta acima do relatório", async () => {
    mockar({ ...resultado, falha: "1 parte(s) da análise não foram geradas.", empresas: [], alocacao: null })
    render(<PainelAnaliseLlm />)
    fireEvent.click(screen.getByRole("button", { name: "🚀 Executar Análise LLM" }))
    expect((await screen.findByRole("alert")).textContent).toContain("não foram geradas")
    expect(screen.queryByRole("list", { name: "Pesos sugeridos" })).toBeNull()
  })

  it("503 da API (ocupada, sem provedor, sem carteira) vira a mensagem do servidor", async () => {
    mockar({ detail: "Outra análise está em andamento." }, 503)
    render(<PainelAnaliseLlm />)
    fireEvent.click(screen.getByRole("button", { name: "🚀 Executar Análise LLM" }))
    expect((await screen.findByRole("alert")).textContent).toBe("Outra análise está em andamento.")
    expect(screen.queryByRole("button", { name: "🗑️ Limpar" })).toBeNull()
  })
})
