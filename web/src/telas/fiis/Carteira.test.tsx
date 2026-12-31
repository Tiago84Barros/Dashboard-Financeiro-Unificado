import { fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { TelaFiis } from "./Tela"
import type { AporteLiquidez, CarteiraSpec, DisponiveisFii, MontagemEstudo } from "./tipos"

vi.mock("@/kit/globo/GloboCena", () => ({ default: () => <div data-testid="globo-de-teste" /> }))

// Dados 100% sintéticos (repositório público): códigos, nomes e números inventados.
beforeEach(() => { window.location.hash = "#/fiis?aba=carteira" })
afterEach(() => { vi.unstubAllGlobals() })

const disponiveis: DisponiveisFii = {
  titulo: "Seleção de FIIs", subtitulo: "Subtítulo sintético.", nota: "Nota sintética.",
  metadados: [{ rotulo: "Validação", valor: "Selo X" }], legenda: "Legenda.",
  avisos: [], detalhes: [], vazio: null, aprovado: null, filtros: { categorias: [], tipos: [] },
  contagem: "0 FII.", total: 0, mostradas: 0, restantes: 0, limite: 24, pagina: 24, grupos: [],
  rodape: "Rodapé.", aviso_escala: "Escala.",
}

const spec: CarteiraSpec = {
  estudo: { metodo_nome: "Carteira de FIIs (10 fundos)", subtitulo: "Carteira de FIIs: até 10 fundos" },
  limites: { aporte: [0, 1e12] },
  detalhes: ["Regra **única** (registro).", "Regra não provada; IC 95% do estudo."],
}

const carteira: MontagemEstudo = {
  falha: null, detalhes: ["Regra não provada; IC 95% do estudo."], avisos: [], nota_salvar: "A carteira fica fixa (teste).",
  gravacao: { execucao: "44444444-4444-4444-8444-444444444444", motivos: ["Regra não provada."], textos: {
    titulo: "Publicação (teste)", texto: "Texto.", ciente: "Estou ciente", botao: "💾 Salvar carteira-modelo",
    ajuda_ciente: "Marque." } },
  resultado: {
    pesos: { SINT0011: 0.6, SINT0111: 0.4 },
    carteira: [
      { posicao: 1, ticker: "SINT0011", nome: "Fundo Um", tipo: "Papel", segmento: null, dy_12m: 0.123, pvp: 0.95,
        meses_com_renda: 12, peso: 0.6 },
      { posicao: 2, ticker: "SINT0111", nome: "Fundo Dois", tipo: "Tijolo", segmento: "Logística", dy_12m: 0.1,
        pvp: 0.9, meses_com_renda: 12, peso: 0.4 },
    ],
  },
  textos: { cabecalho: "2 de 9 fundos passaram na regra.", status: "incompleta", rotulo_status: "Carteira incompleta",
            texto_status: "O resto vai para um fundo de índice.", lista_status: [], revisao: "Próxima revisão: 31/03." },
}

const aporte: AporteLiquidez = {
  motivo: null, avisos: ["Nenhuma posição encontrada."], aviso_cotacao: null, mantidos_fora: null,
  compras: [{ ticker: "SINT0011", valor: 1000, posicao_atual: 0, preco_da_posicao: "sem posição",
              peso_atual: 0, peso_depois: 0.6, peso_alvo: 0.6 }],
}

type Resposta = { corpo: unknown; status?: number }

function mockar(resposta: (u: URL) => Resposta | Promise<Resposta>) {
  const fn = vi.fn(async (entrada: string) => {
    const r = await resposta(new URL(entrada))
    return new Response(JSON.stringify(r.corpo), { status: r.status ?? 200 })
  })
  vi.stubGlobal("fetch", fn)
  return () => fn.mock.calls.map(([u]) => new URL(u))
}

const rota = (u: URL, m: MontagemEstudo = carteira): Resposta => {
  // Histórico da carteira-modelo (HistoricoCarteiraPadrao.test.tsx cobre o bloco): sem versão arquivada.
  if (u.pathname.endsWith("/carteira-padrao/fii/versoes")) return { corpo: { titulo: "Histórico", versoes: [], textos: { versao: "", confirmar: "", botao: "" } } }
  // Nota "onde este portfólio entra no patrimônio" (ProgressoDivisao.test.tsx cobre o bloco).
  if (u.pathname.endsWith("/divisao/criacao/fii")) return { corpo: { texto: "", estudo: null, etfs: [], aviso: null, detalhes: [] } }
  if (u.pathname.endsWith("/carteira/liquidez")) return { corpo: spec }
  if (u.pathname.endsWith("/estudo/montar")) return { corpo: m }
  if (u.pathname.endsWith("/aporte")) return { corpo: aporte }
  return { corpo: disponiveis }
}

const gerar = () => fireEvent.click(screen.getByRole("button", { name: "Gerar portfólio" }))

/** O texto à vista: tudo, menos o que está recolhido em "Detalhe técnico". */
const aVista = () => {
  const copia = document.body.cloneNode(true) as HTMLElement
  copia.querySelectorAll("details").forEach((d) => d.remove())
  return copia.textContent ?? ""
}

async function renderTela() {
  render(<TelaFiis />)
  await screen.findByRole("button", { name: "Gerar portfólio" })
  await screen.findByRole("heading", { name: "Carteira de FIIs: até 10 fundos" })
}

describe("Carteira de FIIs: uma carteira só", () => {
  it("não tem seletor de método nem critério para ajustar, e não fala em estudo", async () => {
    const chamadas = mockar((u) => rota(u))
    await renderTela()
    fireEvent.click(screen.getByRole("button", { name: "Opções", expanded: false }))
    expect(screen.queryByRole("radio")).toBeNull()
    expect(screen.queryByRole("spinbutton")).toBeNull()
    expect(screen.queryByText(/Método de criação|Seleção integrada|liquidez/i)).toBeNull()
    expect(aVista()).not.toMatch(/não provada|estudo|\bIC\b/i)
    expect(chamadas().some((u) => u.pathname.endsWith("/montar"))).toBe(false)  // só monta no clique
  })

  it("o texto técnico fica recolhido em Detalhe técnico, dentro de Opções", async () => {
    mockar((u) => rota(u))
    await renderTela()
    expect(screen.queryByText("Detalhe técnico")).toBeNull()
    fireEvent.click(screen.getByRole("button", { name: "Opções" }))
    const bloco = screen.getByText("Detalhe técnico").closest("details")!
    expect(bloco.open).toBe(false)
    expect(within(bloco).getByText(/IC 95%/)).toBeInTheDocument()
  })

  it("monta, mostra os fundos, um botão de salvar e o aporte", async () => {
    const chamadas = mockar((u) => rota(u))
    await renderTela()
    gerar()
    const tabela = await screen.findByRole("table", { name: "Carteira de FIIs" })
    const pedido = chamadas().find((u) => u.pathname.endsWith("/montar"))!
    expect(pedido.searchParams.get("acompanhamento")).toMatch(/^[a-f0-9-]{36}$/)
    expect(within(tabela).getByText("SINT0011")).toBeInTheDocument()
    expect(within(tabela).getByText("12,3%")).toBeInTheDocument()
    expect(within(tabela).getByText("sem dado")).toBeInTheDocument()
    expect(screen.getByTestId("status-carteira")).toHaveTextContent("Carteira incompleta. O resto vai para um fundo de índice.")
    expect(screen.getAllByRole("button", { name: "💾 Salvar carteira-modelo" })).toHaveLength(1)
    expect(screen.getByLabelText("Estou ciente")).toBeInTheDocument()
    expect(screen.getByText("Próxima revisão: 31/03.")).toBeInTheDocument()
    expect(aVista()).not.toMatch(/não provada|estudo|\bIC\b/i)
    expect(chamadas().some((u) => u.pathname.endsWith("/salvar"))).toBe(false)

    fireEvent.change(screen.getByLabelText("Valor do aporte (R$)"), { target: { value: "1000" } })
    fireEvent.click(screen.getByRole("button", { name: "Sugerir aporte" }))
    await screen.findByRole("table", { name: "Sugestão de aporte" })
    const aportar = chamadas().find((u) => u.pathname.endsWith("/aporte"))!
    expect(aportar.searchParams.get("tickers")).toBe("SINT0011,SINT0111")
    expect(aportar.searchParams.get("pesos")).toBe("0.6,0.4")
  })

  it("globo e botão de gerar aparecem sem esperar a especificação", async () => {
    vi.stubGlobal("WebGL2RenderingContext", class {})
    const contexto = vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue({ getExtension: () => null } as never)
    const globoFii = { disponivel: true, gerado_em: "2026-01-01", fonte: "Fonte de teste",
      lugares: [["Alfa", 1, 2]], setores: ["S"], empresas: [["AAAA11", "Alfa", 0, 0]], sem_lugar: [] }
    mockar((u) => u.pathname === "/api/globo/fiis" ? { corpo: globoFii }
      : u.pathname.endsWith("/carteira/liquidez") ? new Promise<Resposta>(() => {}) : rota(u))
    render(<TelaFiis />)
    expect(await screen.findByTestId("globo-de-teste")).toBeInTheDocument()
    expect((screen.getByRole("button", { name: "Gerar portfólio" }) as HTMLButtonElement).disabled).toBe(false)
    contexto.mockRestore()
  })

  it("carteira montada e aporte sobrevivem à troca de aba; montar de novo zera o aporte", async () => {
    mockar((u) => rota(u))
    await renderTela()
    gerar()
    await screen.findByRole("table", { name: "Carteira de FIIs" })
    fireEvent.change(screen.getByLabelText("Valor do aporte (R$)"), { target: { value: "1000" } })
    fireEvent.click(screen.getByRole("button", { name: "Sugerir aporte" }))
    await screen.findByRole("table", { name: "Sugestão de aporte" })

    fireEvent.click(screen.getByRole("tab", { name: "📋 FIIs Disponíveis" }))
    await waitFor(() => expect(screen.queryByRole("table", { name: "Carteira de FIIs" })).toBeNull())
    fireEvent.click(screen.getByRole("tab", { name: "💼 Carteira-modelo" }))
    expect(await screen.findByRole("table", { name: "Carteira de FIIs" })).toBeInTheDocument()
    expect(screen.getByRole("table", { name: "Sugestão de aporte" })).toBeInTheDocument()

    gerar()
    await screen.findByRole("table", { name: "Carteira de FIIs" })
    expect(screen.queryByRole("table", { name: "Sugestão de aporte" })).toBeNull()
  })

  it("falha de leitura da vitrine vira cartão de alerta, sem resultado", async () => {
    const falha: MontagemEstudo = { ...carteira, resultado: null, textos: null, gravacao: null,
      detalhes: ["Causa técnica sintética."],
      falha: { titulo: "Não foi possível ler a vitrine", texto: "Tente de novo mais tarde." } }
    mockar((u) => rota(u, falha))
    await renderTela()
    gerar()
    const alerta = await screen.findByRole("alert")
    expect(within(alerta).getByText("Não foi possível ler a vitrine")).toBeInTheDocument()
    expect(screen.queryByText("Resultado")).toBeNull()
    expect(screen.queryByRole("button", { name: "💾 Salvar carteira-modelo" })).toBeNull()
  })

  it("erro da montagem aparece como alerta", async () => {
    mockar((u) => (u.pathname.endsWith("/montar") ? { corpo: { detail: "Falha sintética." }, status: 422 } : rota(u)))
    await renderTela()
    gerar()
    expect(await screen.findByText("Falha sintética.")).toBeInTheDocument()
  })
})
