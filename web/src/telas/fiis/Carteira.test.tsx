import { fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { TelaFiis } from "./Tela"
import type { AporteLiquidez, CarteiraSpec, DisponiveisFii, MontagemEstudo, MontagemLiquidez } from "./tipos"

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
  nota: "Nota da carteira sintética.", nota_integrada: "Mapa de correlação segue no Streamlit.",
  estudo: { metodo_nome: "Lista do estudo (10 fundos)", subtitulo: "Regra única.", texto_metodo: "Dez fundos **iguais**.",
            limites: ["Não provada."] },
  modos: ["Seleção integrada", "Diversificada por liquidez", "Lista do estudo (10 fundos)"], modo_padrao: "Seleção integrada",
  metodo_nome: "Diversificada por liquidez", texto_metodo: "Fila por **liquidez**.",
  o_que_nao_faz: "A regra não prevê retorno.",
  padrao: { n_alvo: 3, liquidez_mi: 1, historico: 12, teto_fundo: 10, teto_administrador: 30,
            teto_tipo: 70, teto_segmento: 35, teto_inquilino: 20, teto_devedor: 20 },
  tetos: [
    { campo: "teto_fundo", rotulo: "Por fundo" }, { campo: "teto_administrador", rotulo: "Administrador" },
    { campo: "teto_tipo", rotulo: "Tipo" }, { campo: "teto_segmento", rotulo: "Segmento" },
    { campo: "teto_inquilino", rotulo: "Inquilino" }, { campo: "teto_devedor", rotulo: "Devedor" },
  ],
  limites: { n_alvo: [1, 60], liquidez_mi: [0, 100], historico: [0, 240], teto: [1, 100], aporte: [0, 1e12] },
}

const fundo = (posicao: number, ticker: string, liquidez: number) => ({
  posicao, ticker, nome: `Fundo ${ticker}`, tipo: "tijolo", segmento: "Logística", administrador: "Adm Sintética",
  liquidez, origem_liquidez: "12 meses", peso: 1 / 3,
})

const montagem: MontagemLiquidez = {
  falha: null, detalhes: ["Vitrine de 2 dias."], avisos: [], nota_salvar: "A lista fica fixa (teste).", gravacao: null,
  data_formacao: "2026-12-12", snapshot_as_of: "2026-12-10",
  resultado: {
    status: "completa", medida: "liq_12m", medida_rotulo: "liquidez média de 12 meses",
    carteira: [fundo(1, "SINT0011", 9e6), fundo(2, "SINT0111", 5e6), fundo(3, "SINT0211", 2.5e6)],
    pesos: { SINT0011: 1 / 3, SINT0111: 1 / 3, SINT0211: 1 / 3 },
    controles: [
      { chave: "fundo", rotulo: "Por fundo", teto: 0.1, situacao: "ativo", cobertura: 1, cobertura_carteira: 1, motivo: null },
      { chave: "gestora", rotulo: "Gestora", teto: null, situacao: "sem dados", cobertura: null, cobertura_carteira: null,
        motivo: "Sem campo de gestora." },
    ],
    pulados_por_teto: [{ ticker: "SINT0311", motivo: "Teto de segmento.", liquidez: 3e6 }],
    excluidos: [{ ticker: "FORA9911", motivo: "Liquidez abaixo do mínimo." }],
    n_elegiveis: 4, n_universo: 5,
  },
  textos: {
    cabecalho: "Fila ordenada por **liquidez** · 4 de 5 fundos.", aviso_medida: null, status: "completa",
    rotulo_status: "Carteira completa", texto_status: "3 fundos com o mesmo peso.", lista_status: [],
    outros_avisos: [], revisao: "Próxima revisão da lista: **12/12/2027**.", proxima_revisao: "2027-12-12",
    sem_dados: "Sem dados: Gestora.",
  },
}

const aporte: AporteLiquidez = {
  motivo: null, avisos: ["Nenhuma posição encontrada."], aviso_cotacao: null, mantidos_fora: null,
  compras: [{ ticker: "SINT0011", valor: 1000, posicao_atual: 0, preco_da_posicao: "sem posição",
              peso_atual: 0, peso_depois: 1 / 3, peso_alvo: 1 / 3 }],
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

// O modo padrão da aba é a Seleção integrada; os testes daqui trocam para a liquidez. A spec
// da integrada responde vazia de campos: só o seletor importa aqui (CarteiraIntegrada.test.tsx
// cobre o modo integrado).
const specIntegradaMinima = {
  carteira: [], pvp: { chave: "pvp_abaixo_1", rotulo: "P/VP abaixo de 1" }, patrimoniais_titulo: "Filtros",
  patrimoniais: [], patrimoniais_legenda: "", incerteza: { chave: "incerteza_pct", rotulo: "Incerteza (%)",
  min: 0, max: 100, passo: 1, padrao: 10 }, macro: [], macro_texto: { aviso: null, legenda: "", detalhe: "" },
  titulo_carteira: "Critérios", titulo_macro: "Macro", macro_modo_rotulo: "Postura", macro_modos: [],
  macro_modo_padrao: "moderate", macro_modo_ajuda: "", nota_fora_da_web: "", nota_demora: "",
}

const listaEstudo: MontagemEstudo = {
  falha: null, detalhes: [], avisos: [], nota_salvar: "Nota do estudo.",
  gravacao: { execucao: "exec-estudo", motivos: ["Regra não provada."], textos: {
    titulo: "Salvar", texto: "Texto.", ciente: "Estou ciente", botao: "Salvar carteira-modelo", ajuda_ciente: "Marque." } },
  resultado: { pesos: { ZZZZ11: 0.1 }, carteira: [{ posicao: 1, ticker: "ZZZZ11", nome: "Fundo Zeta", tipo: "Papel",
    segmento: null, dy_12m: 0.123, pvp: 0.95, meses_com_renda: 12, peso: 0.1 }] },
  textos: { cabecalho: "1 de 9 fundos passaram na peneira.", status: "incompleta", rotulo_status: "Lista incompleta",
            texto_status: "O resto vai para um fundo de índice.", lista_status: [], revisao: "Próxima revisão: 31/03." },
}

const rota = (u: URL, m: MontagemLiquidez = montagem): Resposta => {
  // Histórico da carteira-modelo (HistoricoCarteiraPadrao.test.tsx cobre o bloco): sem versão arquivada.
  if (u.pathname.endsWith("/carteira-padrao/fii/versoes")) return { corpo: { titulo: "Histórico", versoes: [], textos: { versao: "", confirmar: "", botao: "" } } }
  // Nota "onde este portfólio entra no patrimônio" (ProgressoDivisao.test.tsx cobre o bloco).
  if (u.pathname.endsWith("/divisao/criacao/fii")) return { corpo: { texto: "", estudo: null, etfs: [], aviso: null, limite: "" } }
  if (u.pathname.endsWith("/carteira/integrada")) return { corpo: specIntegradaMinima }
  if (u.pathname.endsWith("/carteira/liquidez")) return { corpo: spec }
  if (u.pathname.endsWith("/estudo/montar")) return { corpo: listaEstudo }
  if (u.pathname.endsWith("/montar")) return { corpo: m }
  if (u.pathname.endsWith("/aporte")) return { corpo: aporte }
  return { corpo: disponiveis }
}

async function renderLiquidez() {
  render(<TelaFiis />)
  await abrirOpcoes()
  fireEvent.click(await screen.findByRole("radio", { name: "Diversificada por liquidez" }))
}

/** O botão já aparece enquanto os critérios carregam, mas só monta depois deles. */
async function botaoMontar() {
  const botao = await screen.findByRole<HTMLButtonElement>("button", { name: "Gerar portfólio" })
  await waitFor(() => expect(botao.disabled).toBe(false))
  return botao
}

async function abrirOpcoes() {
  fireEvent.click(await screen.findByRole("button", { name: "Opções", expanded: false }))
}

describe("Carteira-modelo por liquidez (FIIs)", () => {
  it("abre na aba da URL com o método, os critérios padrão e nada montado", async () => {
    const chamadas = mockar((u) => rota(u))
    await renderLiquidez()
    expect(await screen.findByRole("heading", { name: "Diversificada por liquidez" })).toBeTruthy()
    expect(screen.getByRole("tab", { name: "💼 Carteira-modelo" }).getAttribute("aria-selected")).toBe("true")
    expect(screen.queryByText("Selo X")).toBeNull()
    expect(screen.getByText("A regra não prevê retorno.")).toBeTruthy()
    expect((screen.getByLabelText("Quantidade-alvo de fundos") as HTMLInputElement).value).toBe("3")
    expect((screen.getByLabelText("Segmento") as HTMLInputElement).value).toBe("35")
    expect(screen.queryByText(/Ajuste os critérios acima e clique/)).toBeNull()
    expect(chamadas().some((u) => u.pathname.endsWith("/montar"))).toBe(false)  // só monta no clique
  })

  it("globo e botões aparecem antes dos critérios, e o clique em Opções não se perde", async () => {
    vi.stubGlobal("WebGL2RenderingContext", class {})
    const contexto = vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue({ getExtension: () => null } as never)
    const globoFii = { disponivel: true, gerado_em: "2026-01-01", fonte: "Fonte de teste",
      lugares: [["Alfa", 1, 2]], setores: ["S"], empresas: [["AAAA11", "Alfa", 0, 0]], sem_lugar: [] }
    let liberar: (r: Resposta) => void = () => {}
    mockar((u) => u.pathname === "/api/globo/fiis" ? { corpo: globoFii } : u.pathname.endsWith("/carteira/liquidez") ? new Promise<Resposta>((ok) => { liberar = ok }) : rota(u))
    render(<TelaFiis />)
    const globo = await screen.findByTestId("globo-de-teste")
    expect((screen.getByRole("button", { name: "Gerar portfólio" }) as HTMLButtonElement).disabled).toBe(true)
    const opcoes = screen.getByRole("button", { name: "Opções" })
    fireEvent.click(opcoes)
    expect(screen.queryByRole("radio")).toBeNull()
    liberar({ corpo: rota(new URL("http://localhost/api/fiis/carteira/liquidez")).corpo })
    expect(await screen.findByRole("radio", { name: "Diversificada por liquidez" })).toBeTruthy()
    expect(screen.getByRole("button", { name: "Opções", expanded: true })).toBe(opcoes)
    expect(screen.getByTestId("globo-de-teste")).toBe(globo)
    contexto.mockRestore()
  })

  it("montar envia os critérios e mostra status, carteira, controles, pulados e excluídos", async () => {
    const chamadas = mockar((u) => rota(u))
    await renderLiquidez()
    fireEvent.change(await screen.findByLabelText("Liquidez mínima (R$ milhões por dia)"), { target: { value: "2.5" } })
    fireEvent.click(await botaoMontar())
    expect(await screen.findByText("Resultado")).toBeTruthy()
    const pedido = chamadas().find((u) => u.pathname.endsWith("/montar"))!
    expect(pedido.searchParams.get("liquidez_mi")).toBe("2.5")
    expect(pedido.searchParams.get("acompanhamento")).toMatch(/^[a-f0-9-]{36}$/)
    expect(pedido.searchParams.get("n_alvo")).toBe("3")
    expect(pedido.searchParams.get("teto_devedor")).toBe("20")
    const status = screen.getByTestId("status-carteira")
    expect(within(status).getByText("Carteira completa")).toBeTruthy()
    const carteira = screen.getByRole("table", { name: "Carteira por liquidez" })
    expect(within(carteira).getByText("SINT0011")).toBeTruthy()
    expect(within(carteira).getByText("9,00")).toBeTruthy()
    expect(within(carteira).getAllByText("33,3%")).toHaveLength(3)
    const controles = screen.getByRole("table", { name: "Controles de concentração" })
    expect(within(controles).getByText("10%")).toBeTruthy()
    expect(within(controles).getAllByText("—").length).toBeGreaterThan(0)
    expect(screen.getByText("Sem dados: Gestora.")).toBeTruthy()
    expect(screen.getByText("Pulados por teto (1)")).toBeTruthy()
    expect(screen.queryByText(/Fora dos critérios operacionais/)).toBeNull()  // só quando nenhum fundo passa
    expect(screen.getByText("A lista fica fixa (teste).")).toBeTruthy()
    expect(screen.queryByTestId("salvar-carteira-fii")).toBeNull()  // sem `gravacao`, sem botão
  })

  it("carteira sem motivos de publicação salva sem a caixa de ciência", async () => {
    const comGravacao: MontagemLiquidez = { ...montagem, gravacao: {
      execucao: "44444444-4444-4444-8444-444444444444", motivos: [],
      textos: { titulo: "Publicação (teste)", texto: "Texto da publicação.",
                ciente: "Entendo e salvo mesmo assim.",
                botao: "💾 Salvar carteira-modelo", ajuda_ciente: "Marque a confirmação." } } }
    const chamadas = mockar((u) => rota(u, comGravacao))
    await renderLiquidez()
    fireEvent.click(await botaoMontar())
    const bloco = await screen.findByTestId("salvar-carteira-fii")
    expect(within(bloco).getByText("Publicação (teste)")).toBeTruthy()
    expect(within(bloco).queryByRole("checkbox")).toBeNull()
    expect(within(bloco).queryByText("Marque a confirmação.")).toBeNull()
    const botao = within(bloco).getByRole("button", { name: "💾 Salvar carteira-modelo" }) as HTMLButtonElement
    expect(botao.disabled).toBe(false)
    expect(chamadas().some((u) => u.pathname.endsWith("/salvar"))).toBe(false)  // só grava no clique
  })

  it("critério alterado depois de montar avisa que a carteira ainda é a anterior", async () => {
    mockar((u) => rota(u))
    await renderLiquidez()
    fireEvent.click(await botaoMontar())
    await screen.findByText("Resultado")
    expect(screen.queryByText(/Os critérios mudaram/)).toBeNull()
    await abrirOpcoes()
    fireEvent.change(screen.getByLabelText("Por fundo"), { target: { value: "15" } })
    expect(screen.getByText(/Os critérios mudaram/)).toBeTruthy()
  })

  it("critério vazio desliga o botão", async () => {
    mockar((u) => rota(u))
    await renderLiquidez()
    const botao = await botaoMontar()
    fireEvent.change(screen.getByLabelText("Histórico mínimo (meses)"), { target: { value: "" } })
    expect((botao as HTMLButtonElement).disabled).toBe(true)
  })

  it("botão fica desligado enquanto monta; a montagem seguinte substitui a anterior", async () => {
    let liberarVelha: (r: Resposta) => void = () => {}
    const velha: MontagemLiquidez = { ...montagem, textos: { ...montagem.textos!, rotulo_status: "Status velho" } }
    let n = 0
    mockar((u) => {
      if (!u.pathname.endsWith("/montar")) return rota(u)
      n += 1
      if (n === 1) return new Promise<Resposta>((ok) => { liberarVelha = ok })
      return { corpo: montagem }
    })
    await renderLiquidez()
    const botao = await botaoMontar()
    fireEvent.click(botao)
    await abrirOpcoes()
    fireEvent.change(screen.getByLabelText("Por fundo"), { target: { value: "15" } })
    expect((botao as HTMLButtonElement).disabled).toBe(true)
    liberarVelha({ corpo: velha })
    expect(await screen.findByText("Status velho")).toBeTruthy()
    fireEvent.click(botao)
    expect(await screen.findByText("Carteira completa")).toBeTruthy()
    expect(screen.queryByText("Status velho")).toBeNull()
  })

  it("falha de leitura da vitrine vira cartão de alerta, sem resultado", async () => {
    const falha: MontagemLiquidez = {
      ...montagem, resultado: null, textos: null, detalhes: ["Causa técnica sintética."],
      falha: { titulo: "Não foi possível ler a vitrine", texto: "Tente de novo mais tarde." },
    }
    mockar((u) => rota(u, falha))
    await renderLiquidez()
    fireEvent.click(await botaoMontar())
    const alerta = await screen.findByRole("alert")
    expect(within(alerta).getByText("Não foi possível ler a vitrine")).toBeTruthy()
    expect(screen.queryByText("Resultado")).toBeNull()
    expect(screen.getByText("Causa técnica sintética.")).toBeTruthy()
  })

  it("carteira inviável mostra os motivos e o rodapé, sem tabela nem aporte", async () => {
    const inviavel: MontagemLiquidez = {
      ...montagem,
      resultado: { ...montagem.resultado!, status: "inviavel", carteira: [], pesos: {} },
      textos: { ...montagem.textos!, status: "inviavel", rotulo_status: "Carteira inviável",
                texto_status: "Nenhum peso foi gerado.", lista_status: ["Só 2 fundos elegíveis."],
                rodape_status: "Para montar, mude os critérios.", revisao: null },
    }
    mockar((u) => rota(u, inviavel))
    await renderLiquidez()
    fireEvent.click(await botaoMontar())
    const status = await screen.findByTestId("status-carteira")
    expect(within(status).getByText("Carteira inviável")).toBeTruthy()
    expect(screen.getByText("Fora dos critérios operacionais (1)")).toBeTruthy()
    expect(within(status).getByText("Só 2 fundos elegíveis.")).toBeTruthy()
    expect(within(status).getByText("Para montar, mude os critérios.")).toBeTruthy()
    expect(screen.queryByRole("table", { name: "Carteira por liquidez" })).toBeNull()
    expect(screen.queryByRole("button", { name: "Sugerir aporte" })).toBeNull()
  })

  it("aporte envia a lista-alvo da montagem e o valor, e mostra as compras", async () => {
    const chamadas = mockar((u) => rota(u))
    await renderLiquidez()
    fireEvent.click(await botaoMontar())
    await screen.findByText("Resultado")
    fireEvent.change(screen.getByLabelText("Valor do aporte (R$)"), { target: { value: "1000" } })
    fireEvent.click(screen.getByRole("button", { name: "Sugerir aporte" }))
    const tabela = await screen.findByRole("table", { name: "Sugestão de aporte" })
    expect(within(tabela).getByText("sem posição")).toBeTruthy()
    expect(screen.getByText("Nenhuma posição encontrada.")).toBeTruthy()
    const pedido = chamadas().find((u) => u.pathname.endsWith("/aporte"))!
    expect(pedido.searchParams.get("tickers")).toBe("SINT0011,SINT0111,SINT0211")
    expect(pedido.searchParams.get("pesos")?.split(",")).toHaveLength(3)
    expect(pedido.searchParams.get("valor")).toBe("1000")
  })

  it("carteira montada, critérios e aporte sobrevivem à troca de aba", async () => {
    mockar((u) => rota(u))
    await renderLiquidez()
    await botaoMontar()
    fireEvent.change(screen.getByLabelText("Histórico mínimo (meses)"), { target: { value: "24" } })
    fireEvent.click(await botaoMontar())
    await screen.findByRole("table", { name: "Carteira por liquidez" })
    fireEvent.change(screen.getByLabelText("Valor do aporte (R$)"), { target: { value: "1000" } })
    fireEvent.click(screen.getByRole("button", { name: "Sugerir aporte" }))
    await screen.findByRole("table", { name: "Sugestão de aporte" })

    fireEvent.click(screen.getByRole("tab", { name: "📋 FIIs Disponíveis" }))
    await waitFor(() => expect(screen.queryByRole("table", { name: "Carteira por liquidez" })).toBeNull())
    fireEvent.click(screen.getByRole("tab", { name: "💼 Carteira-modelo" }))

    expect(await screen.findByRole("table", { name: "Carteira por liquidez" })).toBeTruthy()
    expect(screen.getByRole("table", { name: "Sugestão de aporte" })).toBeTruthy()
    await abrirOpcoes()
    expect((screen.getByLabelText("Histórico mínimo (meses)") as HTMLInputElement).value).toBe("24")
    expect((screen.getByLabelText("Valor do aporte (R$)") as HTMLInputElement).value).toBe("1000")
    expect(screen.queryByText(/critérios mudaram/)).toBeNull()
  })

  it("montar de novo zera a sugestão de aporte da lista anterior", async () => {
    mockar((u) => rota(u))
    await renderLiquidez()
    fireEvent.click(await botaoMontar())
    await screen.findByText("Resultado")
    fireEvent.change(screen.getByLabelText("Valor do aporte (R$)"), { target: { value: "1000" } })
    fireEvent.click(screen.getByRole("button", { name: "Sugerir aporte" }))
    await screen.findByRole("table", { name: "Sugestão de aporte" })
    fireEvent.click(await botaoMontar())
    await screen.findByRole("table", { name: "Carteira por liquidez" })
    expect(screen.queryByRole("table", { name: "Sugestão de aporte" })).toBeNull()
    expect((screen.getByLabelText("Valor do aporte (R$)") as HTMLInputElement).value).toBe("0")
  })

  it("parâmetro recusado pela API (422) aparece como alerta", async () => {
    mockar((u) => (u.pathname.endsWith("/montar")
      ? { corpo: { detail: "Teto por fundo fora do limite." }, status: 422 } : rota(u)))
    await renderLiquidez()
    fireEvent.click(await botaoMontar())
    expect(await screen.findByText("Teto por fundo fora do limite.")).toBeTruthy()
  })
})

describe("Carteira-modelo de FIIs: lista do estudo", () => {
  const abrirEstudo = async () => {
    render(<TelaFiis />)
    await abrirOpcoes()
    fireEvent.click(await screen.findByRole("radio", { name: "Lista do estudo (10 fundos)" }))
  }

  it("explica a regra e os limites, sem critério para ajustar", async () => {
    mockar((u) => rota(u))
    await abrirEstudo()
    expect(await screen.findByText("Regra única.")).toBeInTheDocument()
    expect(screen.getByText("Não provada.")).toBeInTheDocument()
    expect(screen.queryByRole("spinbutton")).toBeNull()
  })

  it("monta a lista, mostra os fundos e oferece salvar e aporte", async () => {
    mockar((u) => rota(u))
    await abrirEstudo()
    fireEvent.click(await botaoMontar())
    const tabela = await screen.findByRole("table", { name: "Lista do estudo" })
    expect(within(tabela).getByText("ZZZZ11")).toBeInTheDocument()
    expect(within(tabela).getByText("12,3%")).toBeInTheDocument()
    expect(within(tabela).getByText("sem dado")).toBeInTheDocument()
    expect(screen.getByTestId("status-carteira")).toHaveTextContent("Lista incompleta. O resto vai para um fundo de índice.")
    expect(screen.getByLabelText("Estou ciente")).toBeInTheDocument()  // o motivo fica fora da tela; a ciência, não
    expect(screen.getByText("Não provada.")).toBeInTheDocument()
    expect(screen.getByText("Próxima revisão: 31/03.")).toBeInTheDocument()
  })

  it("a lista de um modo não aparece no outro", async () => {
    mockar((u) => rota(u))
    await abrirEstudo()
    fireEvent.click(await botaoMontar())
    await screen.findByRole("table", { name: "Lista do estudo" })
    await abrirOpcoes()
    fireEvent.click(await screen.findByRole("radio", { name: "Diversificada por liquidez" }))
    expect(screen.queryByRole("table", { name: "Lista do estudo" })).toBeNull()
  })
})
