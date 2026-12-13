import { render, screen, waitFor, within } from "@testing-library/react"
import { useEffect } from "react"
import { afterEach, describe, expect, it, vi } from "vitest"
import { useMemoriaCarteiraFii } from "./memoriaCarteira"
import { AbaRetrospectivaFii } from "./Retrospectiva"
import type { MontagemIntegrada, RetrospectivaFii, ValidacaoFii } from "./tipos"

// Dados 100% sintéticos (repositório público): códigos, nomes e números inventados.
afterEach(() => { vi.unstubAllGlobals() })

const card = (label: string, value: string) => ({ label, value, sub: null, sub_color: "#999", accent: "#00C896" })
const det = (texto: string) => ({ texto, codigo: "COD_SINTETICO" })

const validacao: ValidacaoFii = {
  titulo: "Validação sintética", cards: [card("Excesso anual", "+1,0 p.p.")],
  saida_de_campo: det("Saída de campo sintética."),
  liquido: {
    pre_liquido: null, titulo: "Líquido sintético", cards: [card("Excesso líquido", "+0,5 p.p.")],
    legenda: "Legenda do líquido.", premissas: det("Premissas sintéticas."),
  },
  coortes: [{
    cabecalho: "Coortes por padrão",
    coortes: [
      { titulo: "Coorte A", cards: [card("Períodos A", "12")], vazio: null },
      { titulo: "Coorte B", cards: [], vazio: "nenhum período nesta coorte." },
    ],
    detalhe: det("Detalhe da coorte."), sensibilidade: null,
  }],
  bloqueada: false, bloqueada_texto: null, bloqueios: null,
  gates_atendidos: "Gates atendidos (sintético).",
  alerta: { tipo: "warning", texto: "Alerta sintético." },
  retrospectiva: { titulo: "Retrospectiva sintética", sem_carteira: "Monte a carteira primeiro (sintético)." },
}

const retro: RetrospectivaFii = {
  titulo: "Retrospectiva sintética", legenda: "Legenda da retrospectiva.",
  detalhes: [det("Viés sintético."), det("Retorno total sintético.")],
  bench_nome: "IFIX (XFIX11)", sem_serie: null, avisos: [],
  kpis: [card("Retorno carteira", "+10,0%"), card("Retorno IFIX", "+5,0%")],
  serie: [
    { data: "2025-01-02", carteira: 100, bench: 100 },
    { data: "2025-02-03", carteira: 104, bench: 101 },
  ],
  legenda_grafico: "Legenda do gráfico.",
}

const montagem = { selecao: [{ ticker: "SINT0011", peso: 0.6 }, { ticker: "SINT0111", peso: 0.4 }] } as MontagemIntegrada

function Harness({ m }: { m?: MontagemIntegrada }) {
  const mem = useMemoriaCarteiraFii()
  const { setExecucaoIntegrada } = mem
  useEffect(() => { if (m) setExecucaoIntegrada({ tipo: "pronto", m, enviados: "" }) }, [m, setExecucaoIntegrada])
  return <AbaRetrospectivaFii mem={mem} />
}

function mockar(v: ValidacaoFii, r: RetrospectivaFii = retro) {
  const fn = vi.fn(async (entrada: string) => {
    const u = new URL(entrada)
    const corpo = u.pathname.endsWith("/retrospectiva/selecao") ? r : v
    return new Response(JSON.stringify(corpo), { status: 200 })
  })
  vi.stubGlobal("fetch", fn)
  return () => fn.mock.calls.map(([u]) => new URL(u))
}

describe("Aba Retrospectiva (FIIs)", () => {
  it("sem carteira montada: validação completa e aviso para montar", async () => {
    const chamadas = mockar(validacao)
    render(<Harness />)
    expect(await screen.findByText("Validação sintética")).toBeTruthy()
    expect(within(screen.getByTestId("cards-validacao")).getByText("+1,0 p.p.")).toBeTruthy()
    expect(within(screen.getByTestId("cards-liquido")).getByText("+0,5 p.p.")).toBeTruthy()
    expect(screen.getByText("Legenda do líquido.")).toBeTruthy()
    expect(within(screen.getByTestId("cards-coorte-Coorte A")).getByText("12")).toBeTruthy()
    expect(screen.getByText("Coorte B")).toBeTruthy()
    expect(screen.getByText(/nenhum período nesta coorte\./)).toBeTruthy()
    expect(screen.getByText("Saída de campo sintética.")).toBeTruthy()
    expect(screen.getByText("Gates atendidos (sintético).")).toBeTruthy()
    expect(screen.getByRole("alert").textContent).toContain("Alerta sintético.")
    expect(screen.getByText("Monte a carteira primeiro (sintético).")).toBeTruthy()
    expect(chamadas().some((u) => u.pathname.endsWith("/selecao"))).toBe(false)
  })

  it("com carteira montada: envia a seleção e mostra KPIs, gráfico e detalhes", async () => {
    const chamadas = mockar(validacao)
    render(<Harness m={montagem} />)
    expect(await screen.findByTestId("cards-retrospectiva")).toBeTruthy()
    const pedido = chamadas().find((u) => u.pathname.endsWith("/retrospectiva/selecao"))!
    expect(pedido.searchParams.get("tickers")).toBe("SINT0011,SINT0111")
    expect(pedido.searchParams.get("pesos")).toBe("0.6,0.4")
    expect(within(screen.getByTestId("cards-retrospectiva")).getByText("+10,0%")).toBeTruthy()
    expect(screen.getByRole("img", { name: /Retrospectiva sintética: carteira e IFIX/ })).toBeTruthy()
    expect(screen.getByText("Legenda do gráfico.")).toBeTruthy()
    expect(screen.getByText("Retorno total sintético.")).toBeTruthy()
    expect(screen.queryByText("Monte a carteira primeiro (sintético).")).toBeNull()
  })

  it("série vazia: aviso no lugar dos KPIs e do gráfico", async () => {
    mockar(validacao, {
      ...retro, sem_serie: "Sem série de preços (sintético).", avisos: ["Lacuna sintética."],
      kpis: [], serie: [], legenda_grafico: null, detalhes: [det("Viés sintético.")],
    })
    render(<Harness m={montagem} />)
    expect(await screen.findByText("Sem série de preços (sintético).")).toBeTruthy()
    expect(screen.getByText("Lacuna sintética.", { exact: false })).toBeTruthy()
    expect(screen.queryByTestId("cards-retrospectiva")).toBeNull()
    expect(screen.queryByRole("img")).toBeNull()
  })

  it("validação bloqueada mostra o bloqueio e esconde gates e alerta", async () => {
    mockar({
      ...validacao, liquido: { pre_liquido: det("Pré-líquido sintético."), titulo: null, cards: [], legenda: null, premissas: null },
      bloqueada: true, bloqueada_texto: "Validação bloqueada (sintético).", bloqueios: det("Bloqueios sintéticos."),
      gates_atendidos: null, alerta: null,
    })
    render(<Harness />)
    expect(await screen.findByText("Validação bloqueada (sintético).")).toBeTruthy()
    expect(screen.getByText("Bloqueios sintéticos.")).toBeTruthy()
    expect(screen.getByText("Pré-líquido sintético.")).toBeTruthy()
    expect(screen.queryByTestId("cards-liquido")).toBeNull()
    expect(screen.queryByText("Gates atendidos (sintético).")).toBeNull()
    await waitFor(() => expect(screen.queryByRole("alert")).toBeNull())
  })
})
