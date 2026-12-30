import { fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { formatarCelula, impactoCenario } from "./formatoIntegrada"
import { TelaFiis } from "./Tela"
import type { CarteiraSpec, DisponiveisFii, MontagemIntegrada, SpecIntegrada } from "./tipos"

// Dados 100% sintéticos (repositório público): códigos, nomes e números inventados.
beforeEach(() => { window.location.hash = "#/fiis?aba=carteira" })
afterEach(() => { vi.unstubAllGlobals() })

const CONVERSA = "fii_portfolio:" + "a".repeat(24)
const disponiveis: DisponiveisFii = {
  titulo: "Seleção de FIIs", subtitulo: "Subtítulo sintético.", nota: "Nota sintética.",
  metadados: [], legenda: "Legenda.", avisos: [], detalhes: [], vazio: null, aprovado: null,
  filtros: { categorias: [], tipos: [] }, contagem: "0 FII.", total: 0, mostradas: 0, restantes: 0,
  limite: 24, pagina: 24, grupos: [], rodape: "Rodapé.", aviso_escala: "Escala.",
}

const specCarteira: CarteiraSpec = {
  nota: "Nota da carteira sintética.", nota_integrada: "Mapa de correlação segue no Streamlit.",
  estudo: { metodo_nome: "Lista do estudo (10 fundos)", subtitulo: "Regra única.", texto_metodo: "Dez fundos **iguais**.",
            limites: ["Não provada."] },
  modos: ["Seleção integrada", "Diversificada por liquidez"], modo_padrao: "Seleção integrada",
  metodo_nome: "Diversificada por liquidez", texto_metodo: "Fila por liquidez.", o_que_nao_faz: "Nada.",
  padrao: { n_alvo: 3 }, tetos: [],
  limites: { n_alvo: [1, 60], liquidez_mi: [0, 100], historico: [0, 240], teto: [1, 100], aporte: [0, 1e12] },
}

const campo = (chave: string, rotulo: string, padrao: number, extra = {}) =>
  ({ chave, rotulo, min: 0, max: 100, passo: 1, padrao, ...extra })

const spec: SpecIntegrada = {
  carteira: [campo("n_ativos", "Número de FIIs", 8, { inteiro: true }), campo("max_fii_pct", "Peso máximo por FII (%)", 15)],
  pvp: { chave: "pvp_abaixo_1", rotulo: "Só P/VP abaixo de 1" },
  patrimoniais_titulo: "Filtros patrimoniais",
  patrimoniais: [{ chave: "regioes", rotulo: "Mais de uma região" }, { chave: "imoveis", rotulo: "Mais de um imóvel" }],
  patrimoniais_legenda: "Legenda patrimonial sintética.",
  incerteza: campo("incerteza_pct", "Incerteza (%)", 10),
  macro: [campo("selic", "Selic (%)", 11.5, { passo: 0.25 })],
  macro_texto: { aviso: null, legenda: "Legenda macro sintética.", detalhe: "Detalhe macro sintético." },
  titulo_carteira: "Critérios da carteira", titulo_macro: "Cenário macro",
  macro_modo_rotulo: "Postura macro",
  macro_modos: [{ valor: "moderate", rotulo: "Moderada" }, { valor: "strong", rotulo: "Forte" }],
  macro_modo_padrao: "moderate", macro_modo_ajuda: "Ajuda da postura.",
  nota_fora_da_web: "O download segue no Streamlit.", nota_demora: "A montagem leva alguns segundos.",
}

const card = (label: string, value: string, accent = "#00C896") => ({ label, value, sub: null, sub_color: "#999", accent })

const montagem: MontagemIntegrada = {
  falha: null, erro: null, avisos: ["Aviso sintético."], detalhes: ["Detalhe técnico sintético."],
  cedida: null, exclusao: null, aviso_estritos: null,
  portao: {
    titulo: "Portão de qualidade", aberto: false, legenda: "Legenda do portão.",
    linhas: [{ tipo: "indisponivel", texto: "SINT0211: avaliação indisponível.", detalhe: "Causa sintética." }],
  },
  factibilidade: null, revisao: null, concentracao: null,
  alocacao: [card("Alocado em FIIs", "100%"), card("Capital não alocado", "0%", "#F6C90E")],
  gate: null, kpis: [card("Yield médio", "9,0%")],
  publicavel: { ok: true, texto: "Carteira publicável." },
  macro: { legenda: "Macro: premissa do usuário.", info: null },
  tabela: {
    colunas: [
      { chave: "Ticker", formato: null, ajuda: null }, { chave: "Peso", formato: "percent", ajuda: "Peso na carteira." },
      { chave: "Score", formato: "score", ajuda: null }, { chave: "Ajuste macro", formato: "sinal1", ajuda: null },
      { chave: "P/VP", formato: "dec2", ajuda: null }, { chave: "Liquidez/dia", formato: "reais0", ajuda: null },
    ],
    linhas: [
      { Ticker: "SINT0011", Peso: 0.125, Score: 72.34, "Ajuste macro": 1.26, "P/VP": 0.9, "Liquidez/dia": 2500000 },
      { Ticker: "SINT0111", Peso: 0.1, Score: 61, "Ajuste macro": -0.5, "P/VP": null, "Liquidez/dia": 900000 },
    ],
  },
  nota_parcial: null,
  cenarios: { titulo: "Cenários", texto: "Impacto estimado.", itens: [{ nome: "Selic +2", impacto: -0.031 }, { nome: "Selic -1", impacto: 0.012 }] },
  composicao: { titulo: "Composição", linhas: [{ tipo: "tijolo", valor: 60, texto: "60%" }, { tipo: "papel", valor: 40, texto: "40%" }] },
  criterio: { titulo_secao: "Critério", titulo: "Como os pesos saem", texto: "Texto do critério." },
  explicacoes: [
    {
      ticker: "SINT0011", posicao: "1º", meta: "tijolo · 12,5%", cor: "#00C896", aberto: true,
      fatos: ["Fato sintético."], fortes: [], operacao: [], estrutura: [], mercado: [],
      papel: "Âncora de renda.", ressalvas: ["Ressalva sintética."], evidencia: "Evidência sintética.",
    },
  ],
  nota_fora_da_web: "O download segue no Streamlit.",
  selecao: [{ ticker: "SINT0011", peso: 0.125 }, { ticker: "SINT0111", peso: 0.1 }],
  conversa: CONVERSA,
  gravacao: null,
  correlacao: {
    titulo: "Correlação entre os FIIs selecionados",
    escala: { claro: [[0, "#4A9EFF"], [0.5, "#E2E8F0"], [1, "#FC5C7D"]], escuro: [[0, "#4A9EFF"], [0.5, "#E2E8F0"], [1, "#FC5C7D"]] },
    vazio: null, ativos: ["SINT0011", "SINT0111"], valores: [[1, 0.4237], [0.4237, 1]],
    legenda: "Correlação dos retornos totais mensais. Média entre os pares: **0.42**. Azul indica menor correlação; rosa indica maior correlação.",
    detalhe: "Detalhe sintético da correlação.",
  },
  diagnosticos: {
    retrospectiva: {
      titulo: "Retrospectiva da seleção vs. mercado",
      cards: [
        { label: "Seleção atual", value: "9,9% a.a.", sub: "Vol. 4,2% · 24 meses", sub_color: "#4A5568", accent: "#00C896" },
        { label: "IFIX", value: "7,7% a.a.", sub: "Vol. 3,1%", sub_color: "#4A5568", accent: "#9CA3AF" },
        { label: "Mercado (mediana)", value: "6,6% a.a.", sub: "Universo FII", sub_color: "#4A5568", accent: "#9CA3AF" },
        { label: "vs. IFIX", value: "+2,2 p.p.", sub: "Retrospectivo, não preditivo", sub_color: "#4A5568", accent: "#00C896" },
      ],
    },
    curva: {
      titulo: "Risco × número de fundos", vazio: null,
      eixo_x: "Nº de fundos na carteira", eixo_y: "Volatilidade anual (%)",
      pontos: [{ n: 1, vol: 6.4 }, { n: 2, vol: 4.9 }],
      referencia: { valor: 3.1, rotulo: "Vol. IFIX 3.1%" },
    },
  },
}

const validacaoMinima = {
  titulo: "Validação sintética", cards: [], saida_de_campo: null, liquido: null, coortes: [],
  bloqueada: false, bloqueada_texto: null, bloqueios: null, gates_atendidos: null, alerta: null,
  retrospectiva: { titulo: "Retrospectiva sintética", sem_carteira: "Monte a carteira primeiro." },
}
const retroVazia = {
  titulo: "Retrospectiva sintética", legenda: "Legenda da retrospectiva.", detalhes: [], bench_nome: "IFIX (XFIX11)",
  sem_serie: "Sem série sintética.", avisos: [], kpis: [], serie: [], legenda_grafico: null,
}

type Resposta = { corpo: unknown; status?: number }

// Nota "onde este portfólio entra no patrimônio" (ProgressoDivisao.test.tsx cobre o bloco).
const NOTA_DIVISAO = { texto: "", estudo: null, etfs: [], aviso: null, limite: "" }

const VERSAO = "22222222-2222-4222-8222-222222222222"
const TEXTOS_HISTORICO = { versao: "Versão arquivada", confirmar: "Confirmo a restauração.", botao: "Restaurar versão selecionada" }
const historicoComVersao = {
  titulo: "Histórico (teste)", textos: TEXTOS_HISTORICO,
  versoes: [{ id: VERSAO, rotulo: "01/11/2026 10:30 · 8 ativos", portao: null }],
}

const chatInfo = {
  titulo: "💬 Tire dúvidas sintéticas", intro: "Introdução sintética do chat.",
  tem_posicoes: true, disponivel: true, mensagem_indisponivel: "Indisponível.", sugestoes: ["Por que este peso?"],
  placeholder: "Pergunte sobre a seleção…", espera: "Consultando…", lembradas: 0, aviso_memoria: null,
}
let posts: { caminho: string; corpo: unknown }[] = []

function mockar(resposta: (u: URL) => Resposta | Promise<Resposta>) {
  posts = []
  const fn = vi.fn(async (entrada: string, init?: RequestInit) => {
    const u = new URL(entrada, "http://localhost")
    if (u.pathname === "/api/chat/token") return new Response(JSON.stringify({ cabecalho: "X-Token", token: "t" }))
    if (init?.method === "POST") {
      posts.push({ caminho: u.pathname, corpo: init.body ? JSON.parse(String(init.body)) : null })
      if (u.pathname.endsWith("/carteira-padrao/fii/salvar")) {
        return new Response(JSON.stringify({ id: VERSAO, mensagem: "Carteira salva (teste)." }))
      }
      if (u.pathname.endsWith("/carteira-padrao/fii/restaurar")) {
        return new Response(JSON.stringify({ id: VERSAO, mensagem: "Versão restaurada (teste)." }))
      }
      return new Response(JSON.stringify(u.pathname.endsWith("/limpar") ? { ok: true }
        : { resposta: "Resposta sintética.", aviso_ancoragem: null, aviso_memoria: null, lembradas: 2 }))
    }
    const r = await resposta(u)
    return new Response(JSON.stringify(r.corpo), { status: r.status ?? 200 })
  })
  vi.stubGlobal("fetch", fn)
  return () => fn.mock.calls.map(([u]) => new URL(u, "http://localhost"))
}

const rota = (u: URL, m: MontagemIntegrada = montagem): Resposta => {
  // Histórico da carteira-modelo (HistoricoCarteiraPadrao.test.tsx cobre o bloco): sem versão arquivada.
  if (u.pathname.endsWith("/carteira-padrao/fii/versoes")) return { corpo: { titulo: "Histórico", versoes: [], textos: { versao: "", confirmar: "", botao: "" } } }
  if (u.pathname.endsWith("/divisao/criacao/fii")) return { corpo: NOTA_DIVISAO }
  if (u.pathname === "/api/chat/carteira-fii") return { corpo: chatInfo }
  if (u.pathname.endsWith("/integrada/montar")) return { corpo: m }
  if (u.pathname.endsWith("/carteira/integrada")) return { corpo: spec }
  if (u.pathname.endsWith("/carteira/liquidez")) return { corpo: specCarteira }
  if (u.pathname.endsWith("/retrospectiva/selecao")) return { corpo: retroVazia }
  if (u.pathname.endsWith("/fiis/retrospectiva")) return { corpo: validacaoMinima }
  return { corpo: disponiveis }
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

describe("Carteira-modelo, Seleção integrada (FIIs)", () => {
  it("restaurar outra versão da carteira-modelo desmonta a seleção integrada", async () => {
    mockar((u) => u.pathname.endsWith("/carteira-padrao/fii/versoes") ? { corpo: historicoComVersao } : rota(u))
    render(<TelaFiis />)
    fireEvent.click(await botaoMontar())
    await screen.findByRole("list", { name: "Carteira integrada" })
    await abrirOpcoes()
    fireEvent.click(await screen.findByLabelText(TEXTOS_HISTORICO.confirmar))
    fireEvent.click(screen.getByRole("button", { name: TEXTOS_HISTORICO.botao }))
    await waitFor(() => expect(screen.queryByRole("list", { name: "Carteira integrada" })).toBeNull())
    expect(posts.map((p) => p.caminho)).toContain("/api/configuracoes/carteira-padrao/fii/restaurar")
    expect(screen.queryByText(/Ajuste os critérios acima e clique/)).toBeNull()
  })

  it("salvar a carteira montada manda só o id e a ciência, e relê o histórico", async () => {
    const EXECUCAO = "33333333-3333-4333-8333-333333333333"
    const comGravacao: MontagemIntegrada = { ...montagem, gravacao: {
      execucao: EXECUCAO, motivos: ["Gate sintético reprovado."],
      textos: { titulo: "Publicação (teste)", texto: "Texto da publicação.",
                ciente: "Entendo e salvo mesmo assim.",
                botao: "💾 Salvar carteira-modelo", ajuda_ciente: "Marque a confirmação." } } }
    const chamadas = mockar((u) => rota(u, comGravacao))
    render(<TelaFiis />)
    fireEvent.click(await botaoMontar())
    const bloco = await screen.findByTestId("salvar-carteira-fii")
    const botao = within(bloco).getByRole("button", { name: "💾 Salvar carteira-modelo" }) as HTMLButtonElement
    expect(botao.disabled).toBe(true)  // com motivos, só salva com a ciência
    expect(within(bloco).queryByText("Gate sintético reprovado.")).toBeNull()  // motivos fora da tela
    expect(within(bloco).getByText("Marque a confirmação.")).toBeTruthy()
    expect(within(bloco).queryByText(/No banco hoje|Nada salvo ainda/)).toBeNull()
    await abrirOpcoes()
    const versoesAntes = chamadas().filter((u) => u.pathname.endsWith("/carteira-padrao/fii/versoes")).length
    fireEvent.click(within(bloco).getByLabelText("Entendo e salvo mesmo assim."))
    expect(botao.disabled).toBe(false)
    fireEvent.click(botao)
    expect(await within(bloco).findByRole("status")).toBeTruthy()
    expect(within(bloco).getByText("Carteira salva (teste).")).toBeTruthy()
    expect(posts).toEqual([{ caminho: "/api/configuracoes/carteira-padrao/fii/salvar",
                             corpo: { execucao: EXECUCAO, ciente: true } }])
    await waitFor(() => expect(chamadas().filter((u) => u.pathname.endsWith("/carteira-padrao/fii/versoes")).length)
      .toBeGreaterThan(versoesAntes))
    // A carteira montada continua na tela: salvar não desmonta.
    expect(screen.getByRole("list", { name: "Carteira integrada" })).toBeTruthy()
  })

  it("abre no modo integrado com os critérios padrão e nada montado", async () => {
    const chamadas = mockar((u) => rota(u))
    render(<TelaFiis />)
    await botaoMontar()
    expect(screen.queryByRole("radio")).toBeNull()
    expect(screen.queryByLabelText("Número de FIIs")).toBeNull()
    await abrirOpcoes()
    expect((screen.getByRole("radio", { name: "Seleção integrada" }) as HTMLInputElement).checked).toBe(true)
    expect(screen.getByText("Mapa de correlação segue no Streamlit.")).toBeTruthy()
    expect((screen.getByLabelText("Número de FIIs") as HTMLInputElement).value).toBe("8")
    expect((screen.getByLabelText("Selic (%)") as HTMLInputElement).value).toBe("11.5")
    expect((screen.getByLabelText("Só P/VP abaixo de 1") as HTMLInputElement).checked).toBe(false)
    expect((screen.getByLabelText("Postura macro") as HTMLSelectElement).value).toBe("moderate")
    expect(screen.queryByText(/Ajuste os critérios acima e clique/)).toBeNull()
    expect(chamadas().some((u) => u.pathname.endsWith("/montar"))).toBe(false)  // só monta no clique
  })

  it("montar envia números, caixas marcadas e a postura macro", async () => {
    const chamadas = mockar((u) => rota(u))
    render(<TelaFiis />)
    await abrirOpcoes()
    fireEvent.change(await screen.findByLabelText("Número de FIIs"), { target: { value: "10" } })
    fireEvent.click(screen.getByLabelText("Mais de um imóvel"))
    fireEvent.change(screen.getByLabelText("Postura macro"), { target: { value: "strong" } })
    fireEvent.click(await botaoMontar())
    await screen.findByRole("list", { name: "Carteira integrada" })
    const pedido = chamadas().find((u) => u.pathname.endsWith("/integrada/montar"))!
    expect(pedido.searchParams.get("n_ativos")).toBe("10")
    expect(pedido.searchParams.get("acompanhamento")).toMatch(/^[a-f0-9-]{36}$/)
    expect(pedido.searchParams.get("selic")).toBe("11.5")
    expect(pedido.searchParams.get("imoveis")).toBe("true")
    expect(pedido.searchParams.get("regioes")).toBe("false")
    expect(pedido.searchParams.get("pvp_abaixo_1")).toBe("false")
    expect(pedido.searchParams.get("macro_mode")).toBe("strong")
  })

  it("mostra cards dos fundos com detalhes ao clicar, cenários, composição e explicações", async () => {
    mockar((u) => rota(u))
    render(<TelaFiis />)
    fireEvent.click(await botaoMontar())
    const tabela = await screen.findByRole("list", { name: "Carteira integrada" })
    expect(within(tabela).getByText("12,50%")).toBeTruthy()
    expect(within(tabela).getByText("72,3")).toBeTruthy()
    expect(within(tabela).queryByText("+1,3")).toBeNull()
    expect(within(tabela).queryByText("R$ 2.500.000")).toBeNull()
    fireEvent.click(within(tabela).getByRole("button", { name: "Ver detalhes de SINT0011" }))
    fireEvent.click(within(tabela).getByRole("button", { name: "Ver detalhes de SINT0111" }))
    expect(within(tabela).getByText("+1,3")).toBeTruthy()
    expect(within(tabela).getByText("-0,5")).toBeTruthy()
    expect(within(within(tabela).getByTestId("fundo-SINT0111")).getAllByText("—").length).toBeGreaterThan(0)
    expect(within(tabela).getByText("R$ 2.500.000")).toBeTruthy()
    expect(within(screen.getByTestId("cards-alocacao")).getByText("Capital não alocado")).toBeTruthy()
    expect(within(screen.getByTestId("cards-kpis")).getByText("9,0%")).toBeTruthy()
    expect(screen.getByText("Carteira publicável.")).toBeTruthy()
    expect(screen.getByText("Aviso sintético.", { exact: false })).toBeTruthy()
    expect(within(screen.getByTestId("cenario-Selic +2")).getByText("-3,1%")).toBeTruthy()
    expect(within(screen.getByTestId("cenario-Selic -1")).getByText("+1,2%")).toBeTruthy()
    const explicacao = screen.getByTestId("explicacao-SINT0011")
    expect(explicacao.hasAttribute("open")).toBe(true)
    expect(within(explicacao).getByText("Sem destaque quantitativo adicional.")).toBeTruthy()
    expect(within(explicacao).getByText("Âncora de renda.")).toBeTruthy()
    expect(screen.getByText("SINT0211: avaliação indisponível.")).toBeTruthy()
    expect(screen.getByText("Como os pesos saem")).toBeTruthy()
    expect(screen.getByText("Detalhe técnico sintético.")).toBeTruthy()
    const correlacao = screen.getByTestId("fii-correlacao")
    expect(within(correlacao).getByText("Correlação entre os FIIs selecionados")).toBeTruthy()
    expect(within(correlacao).getAllByText("0,42")).toHaveLength(2)
    expect(within(correlacao).getByText("0.42")).toBeTruthy()
    expect(within(correlacao).getByText("Detalhe sintético da correlação.")).toBeTruthy()
  })

  it("correlação sem janela comum mostra só a lacuna, sem mapa", async () => {
    const semJanela: MontagemIntegrada = {
      ...montagem,
      correlacao: { ...montagem.correlacao!, vazio: "Sem janela comum sintética.", ativos: [], valores: [], legenda: null, detalhe: null },
    }
    mockar((u) => rota(u, semJanela))
    render(<TelaFiis />)
    fireEvent.click(await botaoMontar())
    const correlacao = await screen.findByTestId("fii-correlacao")
    expect(within(correlacao).getByText("Sem janela comum sintética.", { exact: false })).toBeTruthy()
    expect(within(correlacao).queryByRole("table")).toBeNull()
  })

  it("diagnósticos mostram a retrospectiva vs. mercado e a curva de risco", async () => {
    mockar((u) => rota(u))
    render(<TelaFiis />)
    fireEvent.click(await botaoMontar())
    const diag = await screen.findByTestId("fii-diagnosticos")
    expect(within(diag).getByText("Retrospectiva da seleção vs. mercado")).toBeTruthy()
    const cards = within(diag).getByTestId("cards-retrospectiva-mercado")
    expect(within(cards).getByText("+2,2 p.p.")).toBeTruthy()
    expect(within(cards).getByText("Mercado (mediana)")).toBeTruthy()
    const curva = within(diag).getByTestId("fii-curva-risco")
    expect(within(curva).getByText("Risco × número de fundos")).toBeTruthy()
    expect(within(curva).getByRole("img", { name: "Risco × número de fundos" })).toBeTruthy()
  })

  it("curva de risco sem histórico mostra só a lacuna, sem gráfico", async () => {
    const semHistorico: MontagemIntegrada = {
      ...montagem,
      diagnosticos: {
        retrospectiva: null,
        curva: { ...montagem.diagnosticos!.curva, vazio: "Sem histórico sintético.", pontos: [], referencia: null },
      },
    }
    mockar((u) => rota(u, semHistorico))
    render(<TelaFiis />)
    fireEvent.click(await botaoMontar())
    const curva = await screen.findByTestId("fii-curva-risco")
    expect(within(curva).getByText("Sem histórico sintético.", { exact: false })).toBeTruthy()
    expect(within(curva).queryByRole("img")).toBeNull()
    expect(screen.queryByText("Retrospectiva da seleção vs. mercado")).toBeNull()
  })

  it("critério alterado depois de montar avisa que a carteira ainda é a anterior", async () => {
    mockar((u) => rota(u))
    render(<TelaFiis />)
    fireEvent.click(await botaoMontar())
    await screen.findByRole("list", { name: "Carteira integrada" })
    expect(screen.queryByText(/Os critérios mudaram/)).toBeNull()
    await abrirOpcoes()
    fireEvent.click(screen.getByLabelText("Mais de uma região"))
    expect(screen.getByText(/Os critérios mudaram/)).toBeTruthy()
  })

  it("critério vazio desliga o botão", async () => {
    mockar((u) => rota(u))
    render(<TelaFiis />)
    const botao = await botaoMontar()
    await abrirOpcoes()
    fireEvent.change(screen.getByLabelText("Peso máximo por FII (%)"), { target: { value: "" } })
    expect((botao as HTMLButtonElement).disabled).toBe(true)
  })

  it("falha da montagem vira alerta, sem tabela", async () => {
    const falha: MontagemIntegrada = {
      ...montagem, tabela: null, cenarios: null, composicao: null, explicacoes: null, alocacao: null, kpis: null,
      falha: { titulo: "Não foi possível montar", texto: "Tente de novo mais tarde." },
    }
    mockar((u) => rota(u, falha))
    render(<TelaFiis />)
    fireEvent.click(await botaoMontar())
    const alerta = await screen.findByRole("alert")
    expect(within(alerta).getByText("Não foi possível montar")).toBeTruthy()
    expect(screen.queryByRole("list", { name: "Carteira integrada" })).toBeNull()
  })

  it("parâmetro recusado pela API (422) aparece como alerta", async () => {
    mockar((u) => (u.pathname.endsWith("/integrada/montar")
      ? { corpo: { detail: "Número de FIIs fora do limite." }, status: 422 } : rota(u)))
    render(<TelaFiis />)
    fireEvent.click(await botaoMontar())
    expect(await screen.findByText("Número de FIIs fora do limite.")).toBeTruthy()
  })

  it("modo escolhido e carteira montada sobrevivem à troca de aba", async () => {
    mockar((u) => rota(u))
    render(<TelaFiis />)
    await abrirOpcoes()
    fireEvent.change(await screen.findByLabelText("Número de FIIs"), { target: { value: "12" } })
    fireEvent.click(await botaoMontar())
    await screen.findByRole("list", { name: "Carteira integrada" })

    fireEvent.click(screen.getByRole("tab", { name: "📋 FIIs Disponíveis" }))
    await waitFor(() => expect(screen.queryByRole("list", { name: "Carteira integrada" })).toBeNull())
    fireEvent.click(screen.getByRole("tab", { name: "💼 Carteira-modelo" }))

    expect(await screen.findByRole("list", { name: "Carteira integrada" })).toBeTruthy()
    await abrirOpcoes()
    expect((screen.getByLabelText("Número de FIIs") as HTMLInputElement).value).toBe("12")
    expect(screen.queryByText(/critérios mudaram/)).toBeNull()
  })

  it("a Retrospectiva recebe a seleção da carteira montada", async () => {
    const chamadas = mockar((u) => rota(u))
    render(<TelaFiis />)
    fireEvent.click(await botaoMontar())
    await screen.findByRole("list", { name: "Carteira integrada" })
    fireEvent.click(screen.getByRole("tab", { name: "📈 Retrospectiva" }))
    expect(await screen.findByText("Sem série sintética.")).toBeTruthy()
    const pedido = chamadas().find((u) => u.pathname.endsWith("/retrospectiva/selecao"))!
    expect(pedido.searchParams.get("tickers")).toBe("SINT0011,SINT0111")
    expect(pedido.searchParams.get("pesos")).toBe("0.125,0.1")
  })

  it("depois de montar, o chat conversa com os critérios da montagem", async () => {
    const chamadas = mockar((u) => rota(u))
    render(<TelaFiis />)
    expect(screen.queryByText(chatInfo.titulo)).toBeNull()  // sem carteira, sem chat
    await abrirOpcoes()
    fireEvent.change(await screen.findByLabelText("Número de FIIs"), { target: { value: "10" } })
    fireEvent.click(await botaoMontar())
    const secao = (await screen.findByText(chatInfo.titulo)).closest("section")!
    const leitura = chamadas().find((u) => u.pathname === "/api/chat/carteira-fii")!
    expect(leitura.searchParams.get("n_ativos")).toBe("10")
    expect(leitura.searchParams.get("macro_mode")).toBe("moderate")
    expect(leitura.searchParams.get("conversa")).toBe(CONVERSA)

    // Critério mexido depois da montagem não muda a conversa: ela é sobre a carteira mostrada.
    await abrirOpcoes()
    fireEvent.change(screen.getByLabelText("Número de FIIs"), { target: { value: "12" } })
    const caixa = within(secao).getByRole("textbox", { name: "Sua pergunta" })
    fireEvent.change(caixa, { target: { value: "Por que SINT0011?" } })
    fireEvent.submit(caixa.closest("form")!)
    expect(await within(secao).findByText("Resposta sintética.")).toBeTruthy()
    expect(posts).toHaveLength(1)
    expect(posts[0].caminho).toBe("/api/chat/carteira-fii/mensagem")
    const corpo = posts[0].corpo as { pergunta: string; criterios: Record<string, unknown>; conversa: string }
    expect(corpo.pergunta).toBe("Por que SINT0011?")
    expect(corpo.conversa).toBe(CONVERSA)
    expect(corpo.criterios.n_ativos).toBe(10)
    expect(corpo.criterios.imoveis).toBe(false)
    expect(corpo.criterios.macro_mode).toBe("moderate")

    fireEvent.click(within(secao).getByRole("button", { name: /Limpar/ }))
    await waitFor(() => expect(posts).toHaveLength(2))
    // Limpar manda só a conversa mostrada: não depende de remontar a seleção.
    expect(posts[1]).toEqual({ caminho: "/api/chat/carteira-fii/limpar", corpo: { conversa: CONVERSA } })
  })

  it("chat sem provedor mostra a mensagem do servidor", async () => {
    mockar((u) => (u.pathname === "/api/chat/carteira-fii"
      ? { corpo: { ...chatInfo, disponivel: false } } : rota(u)))
    render(<TelaFiis />)
    fireEvent.click(await botaoMontar())
    expect(await screen.findByText("Indisponível.")).toBeTruthy()
    expect(screen.queryByRole("textbox", { name: "Sua pergunta" })).toBeNull()
  })

  it("montagem sem seleção (falha ou recusa) não abre chat", async () => {
    const falha: MontagemIntegrada = { ...montagem, tabela: null, explicacoes: null, selecao: null, conversa: null,
      falha: { titulo: "Não foi possível montar", texto: "Tente de novo mais tarde." } }
    const chamadas = mockar((u) => rota(u, falha))
    render(<TelaFiis />)
    fireEvent.click(await botaoMontar())
    await screen.findByText("Não foi possível montar")
    expect(chamadas().some((u) => u.pathname.startsWith("/api/chat/"))).toBe(false)
  })

  it("cartões da composição para revisão mostram o logo, ou a inicial sem ele", async () => {
    const base = { categoria: "Tijolo", peso: "10%", score: "70", score_valor: 70, tom: "neutro" as const,
      situacao: null, aprovado: true, grupo: null }
    const m: MontagemIntegrada = { ...montagem, revisao: {
      titulo: "Composição de teste", legenda: "Legenda.", kpis: [], alocado: 0.2, livre: 0.8,
      cards: [{ ...base, ticker: "AAAA11", logo: "https://exemplo.test/AAAA11.png" }, { ...base, ticker: "BBBB11" }],
      tabela: [], sem_ativo: null, metas_titulo: "Metas", metas: [], motivos: [],
      exportacao: { nome: "teste.json", conteudo: {} } as never } }
    mockar((u) => rota(u, m))
    render(<TelaFiis />)
    fireEvent.click(await botaoMontar())
    expect((await screen.findByTestId("revisao-AAAA11")).querySelector("img")!.getAttribute("src")).toBe("https://exemplo.test/AAAA11.png")
    expect(screen.getByTestId("revisao-BBBB11").querySelector("img")).toBeNull()
  })

  it("com os critérios da integrada fora do ar, a liquidez continua disponível", async () => {
    mockar((u) => u.pathname.endsWith("/carteira/integrada") ? { ok: false, status: 503, corpo: { detail: "Fora do ar." } } : rota(u))
    render(<TelaFiis />)
    expect(await screen.findByText(/Fora do ar/)).toBeTruthy()
    await abrirOpcoes()
    fireEvent.click(screen.getByRole("radio", { name: "Diversificada por liquidez" }))
    await waitFor(() => expect((screen.getByRole("button", { name: "Gerar portfólio" }) as HTMLButtonElement).disabled).toBe(false))
  })

  it("trocar para a liquidez e voltar mantém a montagem integrada", async () => {
    mockar((u) => rota(u))
    render(<TelaFiis />)
    fireEvent.click(await botaoMontar())
    await screen.findByRole("list", { name: "Carteira integrada" })
    await abrirOpcoes()
    fireEvent.click(screen.getByRole("radio", { name: "Diversificada por liquidez" }))
    expect(await screen.findByRole("button", { name: "Gerar portfólio" })).toBeTruthy()
    expect(screen.queryByRole("list", { name: "Carteira integrada" })).toBeNull()
    fireEvent.click(screen.getByRole("radio", { name: "Seleção integrada" }))
    expect(await screen.findByRole("list", { name: "Carteira integrada" })).toBeTruthy()
  })
})

describe("formatarCelula (formato da tabela integrada)", () => {
  it("segue o st.column_config de cada coluna", () => {
    expect(formatarCelula("percent", 0.05)).toBe("5,00%")
    expect(formatarCelula("barra_pct", 0.875)).toBe("87,50%")
    expect(formatarCelula("score", 55.56)).toBe("55,6")
    expect(formatarCelula("sinal1", 0)).toBe("+0,0")
    expect(formatarCelula("sinal1", -2.04)).toBe("-2,0")
    expect(formatarCelula("dec2", 1.234)).toBe("1,23")
    expect(formatarCelula("inteiro", 7)).toBe("7")
    expect(formatarCelula(null, "texto")).toBe("texto")
  })

  it("vazio, nulo e não finito viram travessão", () => {
    expect(formatarCelula("percent", null)).toBe("—")
    expect(formatarCelula("score", undefined)).toBe("—")
    expect(formatarCelula(null, "")).toBe("—")
    expect(formatarCelula("dec2", Number.NaN)).toBe("—")
  })

  it("impacto do cenário tem sinal e uma casa", () => {
    expect(impactoCenario(0.012)).toBe("+1,2%")
    expect(impactoCenario(-0.031)).toBe("-3,1%")
    expect(impactoCenario(0)).toBe("+0,0%")
  })
})
