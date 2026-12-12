import { fireEvent, render, screen, within } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"
import { AbaCarteira20B3 } from "./Carteira20"
import type { Carteira20B3 } from "./tipos"

// Dados 100% sintéticos (repositório público): tickers, nomes e números inventados.
afterEach(() => vi.unstubAllGlobals())

const titulos: Carteira20B3["titulos"] = {
  carteira: ["Carteira vigente", "🗂️", "Sub carteira"],
  desempenho: ["Desempenho", "📈", "Sub desempenho"],
  medicao: "Medição mensal do protocolo",
  expectativa: ["Expectativa", "🎯", "Sub expectativa"],
  historico: ["Histórico", "🧾", "Sub histórico"],
}

const tabela = (rotulo: string) => ({ colunas: ["Mês", rotulo], linhas: [["10/2026", "+1,00%"], ["11/2026", null]] })

const ok: Carteira20B3 = {
  estado: "ok",
  titulo: ["Carteira 20", "📒", "20 ações sintéticas"],
  titulos,
  mensagem: null,
  avisos: ["Aviso sintético."],
  cadeia: { integra: true, erros: [], texto: "Cadeia íntegra (2 registros)" },
  cards: [
    { rotulo: "Revisão vigente", valor: "Formação 30/10/2026", delta: "Execução no fechamento de 03/11/2026", ajuda: "Ajuda A" },
    { rotulo: "Próxima revisão", valor: "Formação 30/04/2027", delta: null, ajuda: null },
    { rotulo: "Revisões registradas", valor: "1", delta: "Conclusão só com 12 meses", ajuda: null },
  ],
  carteira: {
    cards: [
      { ticker: "TCK003", nome: "Alfa Energia SA", setor: "Energia", rank: 1, logo: "https://exemplo.test/tck003.png",
        metricas: [{ rotulo: "Retorno", valor: "+5,00%", tom: "pos" }, { rotulo: "Peso", valor: "5,00%", tom: "" }] },
      { ticker: "TCK013", nome: "Beta Bancos SA", setor: "Financeiro", rank: 2, logo: null,
        metricas: [{ rotulo: "Retorno", valor: "-2,00%", tom: "neg" }, { rotulo: "Peso", valor: "N/D", tom: "nd" }] },
    ],
    legenda: "Legenda da carteira.",
    correcoes: "Correção sintética.",
  },
  sem_revisao: "Sem revisão vigente.",
  desempenho: {
    periodo_curto: "Período curto: não é veredito.", estado: "publicado", alerta: null, vazio: null,
    cards: [
      { chave: "carteira20", rotulo: "Carteira 20", valor: "R$ 1.050", delta: "+5,00%", positivo: true, ajuda: null },
      { chave: "bova11", rotulo: "BOVA11", valor: "R$ 990", delta: "-1,00%", positivo: false, ajuda: null },
    ],
    grafico: {
      datas: ["2026-11-03", "2026-11-04"], marcadores: true,
      series: [
        { chave: "carteira20", rotulo: "Carteira 20", cor: "#00C896", largura: 2.8, traco: "solid", valores: [0, 0.05] },
        { chave: "bova11", rotulo: "BOVA11", cor: "#4A9EFF", largura: 1.8, traco: "solid", valores: [0, -0.01] },
      ],
    },
    legenda: "Legenda do desempenho.",
    avisos: ["⚠️ Aviso do desempenho."],
  },
  medicao: {
    estado: "publicada", alerta: null, vazio: null, regras: ["Regra sintética."],
    curvas: [
      { chave: "aportes", rotulo: "Por aportes", nominal: tabela("Aportes nominal"), real: tabela("Aportes real"), legenda: "Legenda aportes." },
      { chave: "teorica", rotulo: "Teórica", nominal: tabela("Teórica nominal"), real: tabela("Teórica real"), legenda: "Legenda teórica." },
    ],
    ajuda_curva: "Ajuda da curva.", rotulo_real: "Em reais de hoje (IPCA)", ipca_pendente: "IPCA de 11/2026 pendente.",
    posicoes: { titulo: "Posições dos aportes", colunas: ["Ticker", "Cotas"], linhas: [["TCK003", 10]] },
    avisos: [],
  },
  expectativa: {
    resumo: "Expectativa: retorno sintético acima do índice.", nota_rank_ic: "Nota do Rank-IC.", contra_o_indice: null,
    criterio: ["Critério sintético."],
    tabela: { colunas: ["Período", "Rank-IC"], linhas: [["2015-2020", "0,05"]] }, ajuda_rank_ic: "Ajuda do Rank-IC.",
  },
  historico: { colunas: ["Seq", "Evento"], linhas: [[1, "Revisão"]], legenda: "Legenda do histórico." },
}

function mockar(corpo: unknown, status = 200) {
  const fn = vi.fn(async (_u: string) => new Response(JSON.stringify(corpo), { status }))
  vi.stubGlobal("fetch", fn)
  return fn
}

describe("AbaCarteira20B3", () => {
  it("monta cabeçalho, cadeia, cards e a carteira vigente com as cores das métricas", async () => {
    const fn = mockar(ok)
    render(<AbaCarteira20B3 />)
    expect(await screen.findByRole("heading", { name: "📒 Carteira 20" })).toBeTruthy()
    expect(new URL(fn.mock.calls[0][0]).pathname).toBe("/api/empresas-b3/carteira20")
    expect(screen.getByTestId("cadeia").dataset.tom).toBe("positivo")
    expect(screen.getByText("Aviso sintético.", { exact: false })).toBeTruthy()
    expect(screen.getByTestId("topo-0").textContent).toContain("Formação 30/10/2026")
    expect(screen.getByTestId("topo-0").getAttribute("title")).toBe("Ajuda A")

    const itens = within(screen.getByRole("list", { name: "Ações da carteira vigente" })).getAllByRole("listitem")
    expect(itens).toHaveLength(2)
    const primeiro = screen.getByTestId("ativo-TCK003")
    expect(primeiro.textContent).toContain("#1")
    expect(primeiro.textContent).toContain("Alfa Energia SA")
    expect(within(primeiro).getByText("+5,00%").dataset.tom).toBe("positivo")
    expect(within(screen.getByTestId("ativo-TCK013")).getByText("-2,00%").dataset.tom).toBe("negativo")
    expect(within(screen.getByTestId("ativo-TCK013")).getByText("N/D").dataset.tom).toBe("neutro")
    expect(screen.getByText("Correção sintética.")).toBeTruthy()
  })

  it("desempenho pinta o delta pelo sinal e mostra os avisos sem dobrar o emoji", async () => {
    mockar(ok)
    render(<AbaCarteira20B3 />)
    const secao = await screen.findByRole("region", { name: "Desempenho" })
    expect(within(secao).getByText("Período curto: não é veredito.", { exact: false })).toBeTruthy()
    expect(within(screen.getByTestId("desempenho-carteira20")).getByText("+5,00%").dataset.tom).toBe("positivo")
    expect(within(screen.getByTestId("desempenho-bova11")).getByText("-1,00%").dataset.tom).toBe("negativo")
    expect(within(secao).getByText("⚠️ Aviso do desempenho.")).toBeTruthy()
    expect(within(secao).getByRole("img", { name: /Retorno líquido/ })).toBeTruthy()
    expect(within(screen.getByRole("list", { name: "Legenda do gráfico" })).getAllByRole("listitem").map((li) => li.textContent))
      .toEqual(["Carteira 20", "BOVA11"])
  })

  it("medição troca a curva e reais/nominal; posições só na curva por aportes", async () => {
    mockar(ok)
    render(<AbaCarteira20B3 />)
    const secao = await screen.findByRole("region", { name: "Medição mensal do protocolo" })
    expect(within(secao).getByRole("table", { name: "Medição — Por aportes" }).textContent).toContain("Aportes nominal")
    expect(within(secao).getByText("Posições dos aportes")).toBeTruthy()
    expect(within(secao).queryByText("IPCA de 11/2026 pendente.")).toBeNull()
    expect(within(secao).getAllByText("—").length).toBeGreaterThan(0)

    fireEvent.click(within(secao).getByRole("checkbox", { name: "Em reais de hoje (IPCA)" }))
    expect(within(secao).getByRole("table", { name: "Medição — Por aportes" }).textContent).toContain("Aportes real")
    expect(within(secao).getByText("IPCA de 11/2026 pendente.")).toBeTruthy()

    fireEvent.click(within(secao).getByRole("radio", { name: "Teórica" }))
    expect(within(secao).getByRole("radio", { name: "Teórica" }).getAttribute("aria-checked")).toBe("true")
    expect(within(secao).getByRole("table", { name: "Medição — Teórica" }).textContent).toContain("Teórica real")
    expect(within(secao).queryByText("Posições dos aportes")).toBeNull()
    expect(within(secao).getByText("Regra sintética.")).toBeTruthy()
  })

  it("expectativa em negrito, ajuda do Rank-IC no cabeçalho e histórico", async () => {
    mockar(ok)
    render(<AbaCarteira20B3 />)
    const secao = await screen.findByRole("region", { name: "Expectativa" })
    expect(within(secao).getByText("Expectativa:").tagName).toBe("STRONG")
    expect(within(secao).getByRole("columnheader", { name: "Rank-IC" }).getAttribute("title")).toBe("Ajuda do Rank-IC.")
    expect(within(secao).getByText("Critério sintético.")).toBeTruthy()
    const hist = screen.getByRole("region", { name: "Histórico" })
    expect(within(hist).getByRole("table", { name: "Histórico" }).textContent).toContain("Revisão")
  })

  it("cadeia quebrada aparece em vermelho com os erros", async () => {
    mockar({ ...ok, cadeia: { integra: false, erros: ["Hash sintético não confere."], texto: "Cadeia quebrada" } })
    render(<AbaCarteira20B3 />)
    await screen.findByRole("heading", { name: "📒 Carteira 20" })
    expect(screen.getByTestId("cadeia").dataset.tom).toBe("negativo")
    expect(within(screen.getByRole("list", { name: "Erros da cadeia" })).getByText("⚠️ Hash sintético não confere.")).toBeTruthy()
  })

  it("sem revisão vigente e desempenho/medição vazios mostram o aviso de espera", async () => {
    mockar({
      ...ok,
      carteira: null,
      desempenho: { ...ok.desempenho!, estado: "sem_revisao", cards: [], grafico: null, legenda: null, avisos: [], vazio: "Aguardando execução." },
      medicao: { ...ok.medicao!, estado: "vazio", curvas: null, vazio: "Medição ainda não publicada." },
      expectativa: null,
    })
    render(<AbaCarteira20B3 />)
    expect(await screen.findByText("📒 Sem revisão vigente.")).toBeTruthy()
    expect(screen.getByText("⏳ Aguardando execução.")).toBeTruthy()
    expect(screen.getByText("⏳ Medição ainda não publicada.")).toBeTruthy()
    expect(screen.queryByRole("region", { name: "Expectativa" })).toBeNull()
  })

  it("sem registro mostra só a mensagem", async () => {
    mockar({ estado: "sem_registro", titulo: ok.titulo, titulos, mensagem: "Nenhum registro sintético.", avisos: [] })
    render(<AbaCarteira20B3 />)
    expect(await screen.findByRole("status")).toBeTruthy()
    expect(screen.getByText("📒 Nenhum registro sintético.")).toBeTruthy()
    expect(screen.queryByRole("region", { name: "Desempenho" })).toBeNull()
  })
})
