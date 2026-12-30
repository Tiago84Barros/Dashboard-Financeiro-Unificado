import { fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { AbaCriacaoB3 } from "./Criacao"
import type { CriacaoSpecB3, EstadoCriacaoB3, LiderB3, ResultadoCriacaoB3 } from "./tipos"

vi.mock("@/kit/globo/GloboCena", () => ({ default: () => <div data-testid="globo-de-teste" /> }))

vi.mock("recharts", async (original) => {
  const { comContainerFixo } = await import("@/test/recharts")
  return comContainerFixo(await original<typeof import("recharts")>())
})

// Dados 100% sintéticos (repositório público): nada aqui é ticker, carteira ou número real.
const estadoPadrao: EstadoCriacaoB3 = {
  perfil: { ativo: "Perfil Alfa", selo: "Perfil Alfa", tom: "positivo", alertas: [], personalizado: null },
  aprovacao: { legendas: ["Legenda **econômica** de teste."], detalhes: [] },
}

const spec: CriacaoSpecB3 = {
  titulo: "🚀 Criação de Portfólio",
  metadados: [{ rotulo: "Mercado", valor: "B3 · Brasil" }],
  avisos: ["Aviso de teste."],
  detalhes: ["Detalhe de teste."],
  vazio: null,
  grupos: ["Grupo Um", "Grupo Dois"],
  parametros: [
    { chave: "aporte", rotulo: "Aporte", tipo: "numero", padrao: 1000, ajuda: "Ajuda do aporte", grupo: "Grupo Um",
      min: 100, max: 5000, passo: 100, inteiro: false },
    { chave: "pb3_criterio_aprov2", rotulo: "Critério", tipo: "opcao", padrao: "Opção A", ajuda: null, grupo: "Grupo Um",
      opcoes: [{ valor: "Opção A", rotulo: "Opção A" }, { valor: "Opção B", rotulo: "Opção B" }] },
    { chave: "diversificar", rotulo: "Diversificar", tipo: "booleano", padrao: false, ajuda: null, grupo: "Grupo Dois" },
    { chave: "limite", rotulo: "Limite", tipo: "numero", padrao: 0.5, ajuda: null, grupo: "Grupo Dois",
      min: 0.4, max: 0.9, passo: 0.05, deslizante: true, depende_de: "diversificar" },
    { chave: "auditoria", rotulo: "Mostrar auditoria", tipo: "booleano", padrao: true, ajuda: null, grupo: null },
  ],
  gate_quali: { chave: "gate", rotulo: "Parecer da IA", ajuda: "Ajuda do parecer", grupo: "Grupo Dois",
                disponivel: false, aviso: "Parecer da IA fica desligado na web." },
  filtro_nf: { chave: "pb3_filtro_nf", rotulo: "🧪 Filtro de teste", ajuda: "Ajuda do filtro", grupo: "Grupo Dois",
               medicao: "Medição **gravada** de teste." },
  comparacao: {
    titulo: "Estratégias de teste lado a lado", nota: "Isto não prova ganho futuro.",
    colunas: [{ chave: "Estratégia", rotulo: "Estratégia", casas: null, ajuda: null },
              { chave: "Situação", rotulo: "Situação", casas: null, ajuda: "Ajuda da situação" }],
    linhas: [{ "Estratégia": "Rota de teste", "Situação": "Aceitável, não provada" },
             { "Estratégia": "Outra de teste", "Situação": "Não passou no teste" }],
  },
  perfis: [
    { nome: "Perfil Alfa", resumo: "Resumo alfa.", valores: { aporte: 1000, pb3_criterio_aprov2: "Opção A" },
      evidencias: ["Evidência **alfa**."], ressalva: null },
    { nome: "Perfil Beta", resumo: "Resumo beta.", valores: { aporte: 2000, pb3_criterio_aprov2: "Opção B" },
      evidencias: ["Evidência beta."], ressalva: "Ressalva beta." },
  ],
  valores: { aporte: 1000, pb3_criterio_aprov2: "Opção A", diversificar: false, limite: 0.5, auditoria: true },
  ...estadoPadrao,
  textos: {
    intro: "Introdução **B3** de teste.", titulo_parametros: "⚙️ Parâmetros avançados",
    legenda_parametros: "Legenda dos parâmetros.", titulo_aprovacao: "Como os segmentos são aprovados",
    rotulo_botao: "Gerar portfólio", titulo_perfil: "Perfil de configuração", ajuda_perfil: "Ajuda do perfil.",
    rotulo_aplicar: "Aplicar perfil", nota_streamlit: "Salvar continua no Streamlit.",
    nota_demora: "Pode levar alguns minutos.", sem_execucao: "Nenhuma geração ainda.",
    estrategias: [
      { chave: "rota_valor", rotulo: "Rota padrão" }, { chave: "nota_fatores", rotulo: "Nota e fatores" },
      { chave: "lider", rotulo: "Líder" },
    ],
    ajuda_estrategia: "Ajuda das estratégias.",
  },
}

type Resposta = { ok: boolean; status?: number; corpo: unknown }
let rotas: Record<string, Resposta | ((url: string) => Resposta)>
let chamadas: string[]
let corpos: { caminho: string; corpo: unknown }[]

beforeEach(() => {
  chamadas = []
  corpos = []
  rotas = {
    "/api/empresas-b3/criacao/perfil": { ok: true, corpo: estadoPadrao },
    "/api/empresas-b3/criacao": { ok: true, corpo: spec },
    // Histórico da carteira-modelo (HistoricoCarteiraPadrao.test.tsx cobre o bloco): sem versão arquivada.
    "/api/configuracoes/carteira-padrao/b3/versoes": { ok: true, corpo: { titulo: "Histórico", versoes: [], textos: { versao: "", confirmar: "", botao: "" } } },
  }
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    const u = new URL(url)
    chamadas.push(`${u.pathname}${u.search}`)
    if (init?.method === "POST") corpos.push({ caminho: u.pathname, corpo: JSON.parse(String(init.body)) })
    const rota = rotas[u.pathname]
    const r = typeof rota === "function" ? rota(`${u.pathname}${u.search}`) : rota
    if (!r) return { ok: false, status: 404, json: async () => ({ detail: "não encontrado" }) }
    return { ok: r.ok, status: r.status ?? 200, json: async () => r.corpo }
  }))
})
afterEach(() => { vi.unstubAllGlobals() })

const consulta = (url: string) => Object.fromEntries(new URLSearchParams(url.split("?")[1] ?? ""))

async function abrirOpcoes() {
  fireEvent.click(await screen.findByRole("button", { name: "Opções", expanded: false }))
}

describe("AbaCriacaoB3", () => {
  it("o globo aparece antes dos controles e não é remontado quando eles chegam", async () => {
    vi.stubGlobal("WebGL2RenderingContext", class {})
    const contexto = vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue({ getExtension: () => null } as never)
    rotas["/api/globo/b3"] = { ok: true, corpo: { disponivel: true, gerado_em: "2026-01-01", fonte: "Fonte de teste",
      lugares: [["Alfa", 1, 2]], setores: ["S"], empresas: [["AAAA3", "Alfa", 0, 0]], sem_lugar: [] } }
    const base = vi.mocked(fetch).getMockImplementation()!
    let entregar = () => {}
    const espera = new Promise<void>((ok) => { entregar = ok })
    vi.mocked(fetch).mockImplementation(async (...args) => {
      if (String(args[0]).endsWith("/api/empresas-b3/criacao")) await espera
      return base(...args)
    })
    render(<AbaCriacaoB3 />)
    const globo = await screen.findByTestId("globo-de-teste")
    expect(screen.queryByRole("button", { name: "Gerar portfólio" })).not.toBeInTheDocument()
    entregar()
    expect(await screen.findByRole("button", { name: "Gerar portfólio" })).toBeEnabled()
    expect(screen.getByTestId("globo-de-teste")).toBe(globo)
    contexto.mockRestore()
  })

  it("mostra os textos, o perfil e os controles agrupados, sem pedir o selo de novo", async () => {
    render(<AbaCriacaoB3 />)
    expect(await screen.findByRole("button", { name: "Gerar portfólio" })).toBeEnabled()
    expect(screen.queryByTestId("selo-perfil")).toBeNull()
    expect(chamadas.some(u => u.includes("/b3/versoes"))).toBe(false)
    await abrirOpcoes()
    expect(await screen.findByRole("heading", { name: spec.titulo })).toBeInTheDocument()
    expect(screen.queryByText(/Introdução/)).toBeNull()
    expect(screen.queryByText("B3 · Brasil")).toBeNull()
    expect(screen.queryByText(spec.textos.ajuda_perfil)).toBeNull()
    expect(screen.getByText(/Aviso de teste/)).toBeInTheDocument()
    expect(screen.getByTestId("selo-perfil")).toHaveTextContent("Em uso · Perfil Alfa")
    fireEvent.click(screen.getByText(spec.textos.titulo_parametros))
    const um = screen.getByRole("group", { name: "Grupo Um" })
    expect(within(um).getByLabelText("Aporte")).toHaveValue(1000)
    expect(within(um).getByLabelText("Critério")).toHaveValue("Opção A")
    expect(within(screen.getByRole("group", { name: "Grupo Dois" })).getByLabelText("Diversificar")).not.toBeChecked()
    expect(screen.getByLabelText("Mostrar auditoria")).toBeChecked()
    expect(chamadas.filter((u) => u.includes("/criacao/perfil"))).toEqual([])
  })

  it("começa recolhido e mantém os ajustes ao reabrir os parâmetros avançados", async () => {
    render(<AbaCriacaoB3 />)
    await abrirOpcoes()
    const resumo = await screen.findByText(spec.textos.titulo_parametros)
    expect(screen.getByLabelText("Aporte")).not.toBeVisible()
    expect(screen.getByLabelText("Mostrar auditoria")).not.toBeVisible()
    expect(screen.getByRole("button", { name: "Gerar portfólio" })).toBeVisible()
    fireEvent.click(resumo)
    expect(screen.getByLabelText("Aporte")).toBeVisible()
    fireEvent.change(screen.getByLabelText("Aporte"), { target: { value: "2500" } })
    fireEvent.click(resumo)
    expect(screen.getByLabelText("Aporte")).not.toBeVisible()
    fireEvent.click(resumo)
    expect(screen.getByLabelText("Aporte")).toHaveValue(2500)
  })

  it("deixa o parecer da IA desligado e diz por quê", async () => {
    render(<AbaCriacaoB3 />)
    await abrirOpcoes()
    const caixa = await screen.findByLabelText("Parecer da IA")
    expect(caixa).toBeDisabled()
    expect(caixa).not.toBeChecked()
    expect(screen.getByText("Parecer da IA fica desligado na web.")).toBeInTheDocument()
  })

  it("mostra o controle dependente só com o pai ligado", async () => {
    render(<AbaCriacaoB3 />)
    await abrirOpcoes()
    expect(screen.queryByLabelText(/Limite/)).not.toBeInTheDocument()
    fireEvent.click(await screen.findByLabelText("Diversificar"))
    const limite = screen.getByLabelText(/Limite/)
    expect(limite).toHaveAttribute("type", "range")
    expect(limite).toHaveValue("0.5")
  })

  it("aplica o perfil e pergunta à API o selo e o quadro de aprovação", async () => {
    rotas["/api/empresas-b3/criacao/perfil"] = (url) => ({
      ok: true,
      corpo: {
        perfil: { ...estadoPadrao.perfil, ativo: "Perfil Beta",
                  selo: consulta(url).pb3_criterio_aprov2 === "Opção B" ? "Perfil Beta" : "?", tom: "info" },
        aprovacao: { legendas: ["Legenda estatística de teste."], detalhes: ["Detalhe estatístico de teste."] },
      },
    })
    render(<AbaCriacaoB3 />)
    await abrirOpcoes()
    fireEvent.change(await screen.findByLabelText("Perfil de configuração"), { target: { value: "Perfil Beta" } })
    expect(screen.getByText("Ressalva beta.")).toBeInTheDocument()
    fireEvent.click(screen.getByRole("button", { name: "Aplicar perfil" }))
    expect(screen.getByLabelText("Aporte")).toHaveValue(2000)
    await waitFor(() => expect(screen.getByTestId("selo-perfil")).toHaveTextContent("Perfil Beta"))
    expect(screen.getByText("Legenda estatística de teste.")).toBeInTheDocument()
    expect(screen.getByText("Detalhe estatístico de teste.")).toBeInTheDocument()
    const pedido = chamadas.find((u) => u.includes("/criacao/perfil")) ?? ""
    expect(consulta(pedido)).toEqual({ aporte: "2000", pb3_criterio_aprov2: "Opção B", diversificar: "false", limite: "0.5", auditoria: "true" })
  })

  it("mostra alertas e o texto de personalizado que a API devolve", async () => {
    rotas["/api/empresas-b3/criacao/perfil"] = {
      ok: true,
      corpo: { perfil: { ativo: "", selo: "Personalizada", tom: "alerta", alertas: ["Alerta de **custo** medido."],
                         personalizado: "Nenhum perfil medido corresponde." },
               aprovacao: estadoPadrao.aprovacao },
    }
    render(<AbaCriacaoB3 />)
    await abrirOpcoes()
    fireEvent.change(await screen.findByLabelText("Aporte"), { target: { value: "3000" } })
    await waitFor(() => expect(screen.getByTestId("selo-perfil")).toHaveTextContent("Personalizada"))
    expect(screen.getByText("Nenhum perfil medido corresponde.")).toBeInTheDocument()
    expect(screen.getByText("custo").tagName).toBe("STRONG")
  })

  it("mostra o erro da API sem perder os controles", async () => {
    rotas["/api/empresas-b3/criacao/perfil"] = { ok: false, status: 422, corpo: { detail: "valor fora da faixa" } }
    render(<AbaCriacaoB3 />)
    await abrirOpcoes()
    fireEvent.change(await screen.findByLabelText("Aporte"), { target: { value: "99999" } })
    expect(await screen.findByRole("alert")).toHaveTextContent("valor fora da faixa")
    expect(screen.getByLabelText("Aporte")).toHaveValue(99999)
  })

  it("mostra o quadro de aprovação, o botão de gerar ligado e nenhum botão de salvar", async () => {
    render(<AbaCriacaoB3 />)
    await screen.findByRole("heading", { name: spec.titulo })
    await abrirOpcoes()
    expect(screen.getByText("econômica").tagName).toBe("STRONG")
    expect(screen.getByRole("button", { name: "Gerar portfólio" })).toBeEnabled()
    expect(screen.queryByText(spec.textos.nota_streamlit)).toBeNull()
    expect(screen.queryByText("Nenhuma geração ainda.")).toBeNull()
    expect(screen.queryByRole("button", { name: /salvar/i })).not.toBeInTheDocument()
    expect(chamadas.filter((u) => u.includes("/criacao/rodar"))).toEqual([])
  })

  it("mostra o vazio sem controles", async () => {
    rotas["/api/empresas-b3/criacao"] = { ok: true, corpo: { ...spec, vazio: "Sem dados de teste." } }
    render(<AbaCriacaoB3 />)
    expect(await screen.findByText("Sem dados de teste.")).toBeInTheDocument()
    expect(screen.queryByLabelText("Aporte")).not.toBeInTheDocument()
  })
})

const painel = {
  ano: 2026,
  empresas: [{ ticker: "AAAA3", nome: "Alfa", setor: "Energia", segmento: "Redes", peso: 1, logo: "", motivos: ["Motivo A."] }],
  pizza: [{ nome: "Energia", valor: 100 }],
  conviccao: [{ nome: "AAAA3", valor: 75 }],
  dominancia: [{ ticker: "AAAA3", setor: "Energia", segmento: "Redes", anos: [2024, 2025] }],
  setores: [{ nome: "Energia", valor: 1 }], segmentos: [{ nome: "Redes", valor: 1 }],
  benchmark: [{ ticker: "AAAA3", setor: "Energia", segmento: "Redes", rank: 1, selic: 5, iguais: null }],
  qualidade: [{ ticker: "AAAA3", roic: 0.12, dy: null, div_growth: null, rec_growth: null, lucro_growth: null,
    debt_label: "Dívida", debt_ratio: null, ret_12m: null, price_growth_5y: null, vol_12m: null, max_drop_5y: null }],
}

const rotaValor = {
  painel,
  titulo: "Carteira padrão: rota de valor", legenda: "Legenda da rota.", avisos: ["Aviso da medição."],
  cartoes: [
    { titulo: "Cartão Um", valor: "+1,0 p.p.", delta: "IC de teste", positivo: true, ajuda: "Ajuda um." },
    { titulo: "Cartão Dois", valor: "2", delta: null, positivo: null, ajuda: "" },
  ],
  leitura: "Leitura de teste.", ressalva: "Ressalva **de teste**.",
  renda: [{ Safra: 2020, "Renda (R$)": 1234.4, "Retorno (%)": 5.25 }],
  rodape: "Rodapé de teste.", previa: null, safra: "Safra de teste.", vazio: null,
  tabela: {
    colunas: [
      { chave: "Ticker", rotulo: "Ticker", casas: null, ajuda: null },
      { chave: "Nota da rota", rotulo: "Nota da rota", casas: 1, ajuda: "Ajuda da nota." },
      { chave: "Por quê", rotulo: "Por quê", casas: null, ajuda: "Ajuda do porquê." },
    ],
    linhas: [
      { Ticker: "AAAA3", "Nota da rota": 7.25, "Por quê": "Motivo A." },
      { Ticker: "BBBB4", "Nota da rota": null, "Por quê": "Motivo B." },
    ],
  },
}

const notaFatores = {
  titulo: "Carteira nota e fatores de teste", legenda: "Legenda da nota.", avisos: ["Aviso da nota."],
  cartoes: [{ titulo: "Cartão NF", valor: "+2,0 pp", delta: "IC NF", positivo: false, ajuda: "Ajuda NF." }],
  leitura: "Leitura NF.", acumulado: { cartoes: [{ titulo: "Acumulado NF", valor: "+10%", delta: null, positivo: null, ajuda: "" }], legenda: "Legenda acumulada." },
  rodape: "Rodapé NF.", previa: "Prévia **NF**.", safra: "Safra NF.", vazio: null,
  tabela: {
    colunas: [
      { chave: "Ticker", rotulo: "Ticker", casas: null, ajuda: null },
      { chave: "Sinal", rotulo: "Sinal", casas: 1, ajuda: "Ajuda do sinal." },
    ],
    linhas: [{ Ticker: "CCCC11", Sinal: 81.25 }],
  },
}

const topo = (nome: string, com_grafico = true) => ({
  medido: true, aviso: null, legenda: `Legenda do topo ${nome}.`,
  cartoes: [{ titulo: `Cartão ${nome}`, valor: "+3,0 p.p.", delta: null, positivo: true, ajuda: "" }],
  tabela: {
    colunas: [
      { chave: "Safra", rotulo: "Safra", casas: 0, ajuda: null },
      { chave: "Retorno (%)", rotulo: "Retorno (%)", casas: 1, ajuda: "Ajuda do retorno." },
    ],
    linhas: [{ Safra: 2021, "Retorno (%)": 4.25 }],
  },
  rodape: [`Rodapé ${nome}.`], detalhe: `Detalhe ${nome}.`, com_grafico,
  detalhe_peso: null, aviso_peso: null,
})

const safras = {
  titulo: "🗂️ Desempenho safra a safra", vazio: null, aviso_base: null,
  topo_lider: topo("líder"), topo_rota: topo("rota"),
  grafico: {
    rotulo_ano: "Ano a ano", rotulo_acumulado: "Acumulado (R$ 1)",
    barras: {
      medidas: true, legenda: "Legenda das barras.", ordem: ["Série A", "Série B"],
      cores: { "Série A": "#111111", "Série B": "#222222" },
      pontos: [{ safra: 2021, serie: "Série A", valor: 4.2 }, { safra: 2021, serie: "Série B", valor: 1.5 }],
    },
    acumulado: {
      pontos: [{ data: "2022-04", serie: "Série A", valor: 1.04 }], ordem: ["Série A"], cores: { "Série A": "#111111" },
      legenda_linha: "Legenda da linha.", legenda: "Legenda do acumulado.",
      cartoes: [{ titulo: "Acumulado A", valor: "R$ 1,04", delta: null, positivo: null, ajuda: "" }],
    },
    avisos: ["Aviso do gráfico."],
  },
  expectativa: {
    titulo: "🎯 O que esperar da safra vigente",
    cartoes: [
      { titulo: "Ordena?", valor: "Sim, de teste", delta: "Rank-IC médio +0.050", positivo: true, ajuda: "Ajuda do ordena." },
      { titulo: "Supera? (excesso A s/ Selic)", valor: "Incerto", delta: null, positivo: null, ajuda: "" },
      { titulo: "Fragilidade", valor: "Baixa", delta: null, positivo: null, ajuda: "" },
      { titulo: "Supera o mercado? (A s/ equal-weight)", valor: "Não", delta: null, positivo: false, ajuda: "" },
    ],
    legenda: "**Ordena** e **Supera** de teste.", fonte: "Fonte de teste.", leitura: "Leitura do IC de teste.",
    ic_medio: 0.05, explicacao: "**O que é.** Explicação de teste.",
    detalhes: [{ codigo: "portfolio_b3.safras_nota_independencia", texto: "Nota de independência de teste." }],
  },
}

const lider: LiderB3 = {
  titulo: "📋 Empresas líderes para o próximo ano (2027)", legenda: "Legenda da líder.", ano: 2027,
  avisos: ["Aviso da líder."],
  cartoes: [
    { ticker: "AAAA3", nome: "EMPRESA TESTE", logo: "https://exemplo.test/AAAA3.png", setor: "Setor A", segmento: "Segmento A", peso: 0.25,
      peso_fundamental: 0.2, impacto_macro: 100, motivos: ["Motivo um.", "Motivo dois."] },
    { ticker: "BBBB4", nome: "EMPRESA TESTE B", setor: null, segmento: null, peso: null,
      peso_fundamental: null, impacto_macro: null, motivos: ["Líder do segmento"] },
  ],
  macro: { contexto: "O ajuste macro não é previsão.", modo: "moderate", trajetoria: null },
  filtro_nf: null,
  liquidez: {
    titulo: "💧 Negociabilidade de teste", legenda: "Legenda da liquidez.", rodape: "Rodapé da liquidez.",
    cartoes: [
      { titulo: "Saiu · CCCC3", valor: "R$ 50 mil/dia", delta: null, positivo: false, ajuda: "" },
      { titulo: "Entrou · CCCC4", valor: "R$ 1.000 mil/dia", delta: "20× mais negociável", positivo: true, ajuda: "" },
    ],
  },
  correlacao: {
    titulo: "🔗 Correlação de teste", legenda: "Legenda da correlação.", aviso: null,
    cartoes: [{ titulo: "Correlação média da seleção", valor: "0.40", delta: "-0.20 vs 0.60 antes", positivo: true, ajuda: "Ajuda." }],
    detalhes: ["Detalhe da correlação."], trocas: ["🔁 AAAA3 herda a vaga de CCCC3 (Segmento A) — correlação 0.91"],
    sem_trocas: null, pares: { titulo: "⚠️ Pares de teste (1)", legenda: "Legenda dos pares.", linhas: ["• AAAA3 × BBBB4: ρ = 0.82"] },
  },
  vazio: null,
  salvar: {
    execucao: "f".repeat(32), pode_salvar: true, motivo: null, titulo: "💾 Salvar como portfólio padrão",
    legenda: "Legenda do salvar.", rotulo: "Salvar portfólio padrão",
    cartoes: [
      { titulo: "Empresas selecionadas", valor: "2", delta: null, positivo: null, ajuda: "" },
      { titulo: "Segmentos aprovados", valor: "3", delta: null, positivo: null, ajuda: "" },
      { titulo: "Score médio", valor: "1.23", delta: null, positivo: null, ajuda: "" },
    ],
  },
}

const resultado: ResultadoCriacaoB3 = {
  avisos: ["Aviso da geração."], detalhes: ["Detalhe da geração."], erro: null, vazio: null,
  n_segmentos: 3, rota_valor: rotaValor, nota_fatores: notaFatores, lider, safras, execucao: "abc123", gerado_em: "2026-01-02T03:04:05",
}

describe("AbaCriacaoB3 — Gerar portfólio", () => {
  it("oferece salvar a carteira da estratégia exibida", async () => {
    const bloco = (id: string) => ({ ...lider.salvar!, execucao: id.repeat(32), titulo: id, cartoes: [] })
    rotas["/api/empresas-b3/criacao/rodar"] = { ok: true, corpo: {
      ...resultado, rota_valor: { ...rotaValor, salvar: bloco("a") },
      nota_fatores: { ...notaFatores, salvar: bloco("b") },
    } }
    render(<AbaCriacaoB3 />)
    fireEvent.click(await screen.findByRole("button", { name: "Gerar portfólio" }))
    expect(await screen.findByRole("group", { name: "a" })).toBeVisible()
    fireEvent.click(screen.getByRole("radio", { name: "Nota e fatores" }))
    expect(screen.getByRole("group", { name: "b" })).toBeVisible()
    expect(screen.getByRole("button", { name: "Salvar portfólio padrão" })).toBeEnabled()
  })

  it("mostra a lista do estudo com botão de salvar próprio, só na rota de valor", async () => {
    const estudo = {
      titulo: "Lista do estudo", legenda: "Legenda do estudo.", lista: "Safra 2026: **2** empresas.",
      limites: ["Aceitável, não provada."], sem_volume: null,
      tabela: { colunas: [{ chave: "Ticker", rotulo: "Ticker", casas: null, ajuda: null }],
                linhas: [{ Ticker: "ZZZZ3" }, { Ticker: "YYYY4" }] },
      salvar: { ...lider.salvar!, execucao: "e".repeat(32), titulo: "Salvar estudo", rotulo: "Salvar a lista do estudo", cartoes: [] },
    }
    rotas["/api/empresas-b3/criacao/rodar"] = { ok: true, corpo: {
      ...resultado, rota_valor: { ...rotaValor, estudo } } }
    render(<AbaCriacaoB3 />)
    fireEvent.click(await screen.findByRole("button", { name: "Gerar portfólio" }))
    const secao = await screen.findByRole("region", { name: "Lista do estudo" })
    expect(within(secao).getByText("ZZZZ3")).toBeInTheDocument()
    expect(within(secao).getByText("Aceitável, não provada.")).toBeInTheDocument()
    expect(within(secao).getByRole("button", { name: "Salvar a lista do estudo" })).toBeEnabled()
    fireEvent.click(screen.getByRole("radio", { name: "Nota e fatores" }))
    expect(screen.queryByRole("region", { name: "Lista do estudo" })).toBeNull()
  })

  it("mostra as estratégias lado a lado depois do seletor, e some sem medição", async () => {
    rotas["/api/empresas-b3/criacao/rodar"] = { ok: true, corpo: resultado }
    const { unmount } = render(<AbaCriacaoB3 />)
    fireEvent.click(await screen.findByRole("button", { name: "Gerar portfólio" }))
    const quadro = await screen.findByRole("region", { name: "Estratégias de teste lado a lado" })
    expect(within(quadro).getByText("Aceitável, não provada")).toBeInTheDocument()
    expect(within(quadro).getByText("Não passou no teste")).toBeInTheDocument()
    expect(within(quadro).getByText("Isto não prova ganho futuro.")).toBeInTheDocument()
    unmount()
    rotas["/api/empresas-b3/criacao"] = { ok: true, corpo: { ...spec, comparacao: null } }
    render(<AbaCriacaoB3 />)
    fireEvent.click(await screen.findByRole("button", { name: "Gerar portfólio" }))
    await screen.findByTestId("resultado-b3")
    expect(screen.queryByRole("region", { name: "Estratégias de teste lado a lado" })).toBeNull()
  })

  it("roda com os controles atuais e mostra o resultado e a rota de valor", async () => {
    rotas["/api/empresas-b3/criacao/rodar"] = { ok: true, corpo: resultado }
    render(<AbaCriacaoB3 />)
    fireEvent.click(await screen.findByRole("button", { name: "Gerar portfólio" }))
    const secao = await screen.findByTestId("resultado-b3")
    const pedido = chamadas.find((u) => u.includes("/criacao/rodar")) ?? ""
    expect(consulta(pedido)).toEqual({ acompanhamento: expect.stringMatching(/^[a-f0-9-]{36}$/), aporte: "1000", pb3_criterio_aprov2: "Opção A", diversificar: "false", limite: "0.5", auditoria: "true" })
    expect(within(secao).getByText(/Aviso da geração/)).toBeInTheDocument()
    expect(within(secao).queryByText(/Segmentos avaliados/)).toBeNull()
    expect(within(secao).queryByText(spec.textos.ajuda_estrategia)).toBeNull()
    expect(within(secao).queryByTitle(spec.textos.ajuda_estrategia)).toBeNull()
    expect(within(secao).getByText("Carteira padrão: rota de valor")).toBeInTheDocument()
    expect(within(secao).getByTestId("kpi-rota-0")).toHaveTextContent("+1,0 p.p.")
    expect(within(secao).getByTestId("kpi-rota-0")).toHaveTextContent("IC de teste")
    expect(within(secao).getByText("de teste").tagName).toBe("STRONG")
    for (const texto of [rotaValor.legenda, rotaValor.leitura, rotaValor.rodape, rotaValor.safra]) {
      expect(within(secao).queryByText(texto)).toBeNull()
    }
    expect(within(secao).queryByText("Ticker")).toBeNull()
    expect(within(secao).getByText("AAAA3")).toBeVisible()
    expect(within(secao).getByText("Motivo A.")).toBeVisible()
    expect(within(secao).getByText("1.234")).toBeInTheDocument()
    expect(within(secao).getByText("5,3")).toBeInTheDocument()
    expect(screen.queryByText("Nenhuma geração ainda.")).not.toBeInTheDocument()
  })

  it("troca de estratégia sem nova chamada", async () => {
    rotas["/api/empresas-b3/criacao/rodar"] = { ok: true, corpo: resultado }
    render(<AbaCriacaoB3 />)
    fireEvent.click(await screen.findByRole("button", { name: "Gerar portfólio" }))
    const secao = await screen.findByTestId("resultado-b3")
    const pedidos = chamadas.filter((u) => u.includes("/criacao/rodar")).length
    expect(within(secao).getByRole("radio", { name: "Rota padrão" })).toBeChecked()
    expect(within(secao).getByRole("radio", { name: "Líder" })).toBeEnabled()
    expect(within(secao).queryByText(/só no modo antigo/)).not.toBeInTheDocument()
    expect(within(secao).queryByText("Carteira nota e fatores de teste")).not.toBeInTheDocument()
    fireEvent.click(within(secao).getByRole("radio", { name: "Nota e fatores" }))
    expect(within(secao).queryByText("Carteira padrão: rota de valor")).not.toBeInTheDocument()
    expect(within(secao).getByText("Carteira nota e fatores de teste")).toBeInTheDocument()
    expect(within(secao).getByText(/Aviso da nota/)).toBeInTheDocument()
    expect(within(secao).getByTestId("kpi-nf-0")).toHaveTextContent("+2,0 pp")
    expect(within(secao).getByTestId("kpi-nf-acum-0")).toHaveTextContent("+10%")
    expect(within(secao).queryByText("Legenda acumulada.")).not.toBeInTheDocument()
    expect(within(secao).getByText("NF").tagName).toBe("STRONG")
    expect(within(secao).getByText("Safra NF.")).toBeInTheDocument()
    const tabelaNf = within(secao).getByRole("table", { name: "Carteira nota e fatores de teste" })
    expect(within(tabelaNf).getByText("CCCC11")).toBeInTheDocument()
    expect(within(tabelaNf).getByText("81,3")).toBeInTheDocument()
    expect(chamadas.filter((u) => u.includes("/criacao/rodar")).length).toBe(pedidos)
  })

  it("mostra a líder: cartões, negociabilidade e correlação", async () => {
    rotas["/api/empresas-b3/criacao/rodar"] = { ok: true, corpo: resultado }
    render(<AbaCriacaoB3 />)
    fireEvent.click(await screen.findByRole("button", { name: "Gerar portfólio" }))
    const secao = await screen.findByTestId("resultado-b3")
    const pedidos = chamadas.filter((u) => u.includes("/criacao/rodar")).length
    fireEvent.click(within(secao).getByRole("radio", { name: "Líder" }))
    expect(within(secao).queryByText("Carteira padrão: rota de valor")).not.toBeInTheDocument()
    expect(within(secao).getByText(lider.titulo)).toBeInTheDocument()
    expect(within(secao).getByText(/Aviso da líder/)).toBeInTheDocument()
    const a = within(secao).getByTestId("lider-AAAA3")
    expect(a).toHaveTextContent("EMPRESA TESTE")
    expect(a).toHaveTextContent("25,0%")
    expect(a).toHaveTextContent("Setor A · Segmento A")
    expect(a).toHaveTextContent("• Motivo dois.")
    expect(a).toHaveTextContent("Para compra em 2027")
    expect(a.querySelector("img")).toHaveAttribute("src", "https://exemplo.test/AAAA3.png")
    expect(within(secao).getByTestId("lider-BBBB4").querySelector("img")).toBeNull()
    expect(within(secao).getByTestId("lider-BBBB4")).toHaveTextContent("• Líder do segmento")
    expect(within(secao).getByTestId("kpi-liq-1")).toHaveTextContent("20× mais negociável")
    expect(within(secao).getByText("Rodapé da liquidez.")).toBeInTheDocument()
    expect(within(secao).getByTestId("kpi-corr-0")).toHaveTextContent("-0.20 vs 0.60 antes")
    expect(within(secao).getByText(/herda a vaga de CCCC3/)).toBeInTheDocument()
    expect(within(secao).getByText("⚠️ Pares de teste (1)")).toBeInTheDocument()
    expect(within(secao).getByText("Detalhe da correlação.")).toBeInTheDocument()
    expect(chamadas.filter((u) => u.includes("/criacao/rodar")).length).toBe(pedidos)
  })

  it("mostra o vazio da líder e a correlação não aplicada", async () => {
    rotas["/api/empresas-b3/criacao/rodar"] = {
      ok: true,
      corpo: {
        ...resultado,
        lider: {
          ...lider, cartoes: [], liquidez: null, vazio: "Nenhuma líder de teste.", salvar: null, macro: null,
          correlacao: { titulo: "🔗 Correlação de teste", legenda: null, aviso: "Não aplicada de teste.", cartoes: [],
                        detalhes: [], trocas: [], sem_trocas: null, pares: null },
        },
      },
    }
    render(<AbaCriacaoB3 />)
    fireEvent.click(await screen.findByRole("button", { name: "Gerar portfólio" }))
    const secao = await screen.findByTestId("resultado-b3")
    fireEvent.click(within(secao).getByRole("radio", { name: "Líder" }))
    expect(within(secao).getByText("Nenhuma líder de teste.")).toBeInTheDocument()
    expect(within(secao).getByText(/Não aplicada de teste/)).toBeInTheDocument()
    expect(within(secao).queryByText("💧 Negociabilidade de teste")).not.toBeInTheDocument()
    expect(within(secao).queryByTestId("lider-AAAA3")).not.toBeInTheDocument()
    expect(within(secao).queryByTestId("salvar-carteira-b3")).not.toBeInTheDocument()
    expect(within(secao).queryByTestId("lider-macro")).not.toBeInTheDocument()
  })

  it("mostra o ajuste da economia na líder e o peso antes dele", async () => {
    rotas["/api/empresas-b3/criacao/rodar"] = { ok: true, corpo: resultado }
    render(<AbaCriacaoB3 />)
    fireEvent.click(await screen.findByRole("button", { name: "Gerar portfólio" }))
    const secao = await screen.findByTestId("resultado-b3")
    fireEvent.click(within(secao).getByRole("radio", { name: "Líder" }))
    expect(within(secao).getByTestId("lider-macro")).toHaveTextContent("O ajuste macro não é previsão.")
    expect(within(secao).getByTestId("lider-fundamental-AAAA3")).toHaveTextContent("Sem o ajuste da economia: 20")
    expect(within(secao).queryByTestId("lider-fundamental-BBBB4")).not.toBeInTheDocument()
  })

  it("a caixa do filtro nota + fatores vai na consulta e começa desligada", async () => {
    rotas["/api/empresas-b3/criacao/rodar"] = { ok: true, corpo: resultado }
    render(<AbaCriacaoB3 />)
    await abrirOpcoes()
    fireEvent.click(await screen.findByText(spec.textos.titulo_parametros))
    const caixa = await screen.findByRole("checkbox", { name: "🧪 Filtro de teste" })
    expect(caixa).not.toBeChecked()
    expect(screen.getByTestId("filtro-nf-medicao")).toHaveTextContent("Medição gravada de teste.")
    fireEvent.click(caixa)
    expect(caixa).toBeChecked()
    fireEvent.click(screen.getByRole("button", { name: "Gerar portfólio" }))
    await screen.findByTestId("resultado-b3")
    const pedido = chamadas.filter((u) => u.includes("/criacao/rodar")).at(-1) ?? ""
    expect(consulta(pedido).pb3_filtro_nf).toBe("true")
  })

  it("com o filtro por IA ligado, Gerar vai pelo POST com token e mostra vetos e o parecer de cada cartão", async () => {
    rotas["/api/empresas-b3/criacao"] = { ok: true, corpo: { ...spec, gate_quali: { ...spec.gate_quali, disponivel: true } } }
    rotas["/api/chat/token"] = { ok: true, corpo: { cabecalho: "X-Token", token: "t" } }
    const quali: NonNullable<LiderB3["quali"]> = {
      titulo: "🧠 Filtro de teste", legenda: "Legenda do filtro por IA.",
      aviso_nao_avaliados: "1 ativo ficou sem parecer.", sem_veto: null,
      vetados: [{ ticker: "CCCC3", segmento: "Segmento A", motivo: "Motivo do veto." }],
      substituicoes: [{ sai: "CCCC3", entra: "AAAA3", segmento: "Segmento A" }],
      titulo_ressalvas: "⚠️ Aprovadas com ressalva (1)", ressalvas: [{ ticker: "BBBB4", motivo: "Ressalva de teste." }],
      nao_avaliados: ["DDDD3"],
    }
    const comQuali: ResultadoCriacaoB3 = {
      ...resultado,
      lider: { ...lider, quali, cartoes: [
        { ...lider.cartoes[0], quali: { classificacao: "aprovar", motivo: "Ok." } },
        { ...lider.cartoes[1], quali: { classificacao: "aprovar_com_ressalvas", motivo: "Ressalva de teste." } },
      ] },
    }
    rotas["/api/chat/empresas-b3/criacao/rodar-com-portao"] = { ok: true, corpo: comQuali }
    render(<AbaCriacaoB3 />)
    await abrirOpcoes()
    const caixa = await screen.findByLabelText("Parecer da IA")
    expect(caixa).toBeEnabled()
    expect(caixa).not.toBeChecked()
    fireEvent.click(caixa)
    expect(caixa).toBeChecked()
    fireEvent.click(screen.getByRole("button", { name: "Gerar portfólio" }))
    const secao = await screen.findByTestId("resultado-b3")
    expect(chamadas.some((u) => u.startsWith("/api/empresas-b3/criacao/rodar"))).toBe(false)
    expect(corpos).toEqual([{
      caminho: "/api/chat/empresas-b3/criacao/rodar-com-portao",
      corpo: { controles: { aporte: "1000", pb3_criterio_aprov2: "Opção A", diversificar: "false", limite: "0.5", auditoria: "true" }, acompanhamento: expect.any(String) },
    }])
    fireEvent.click(within(secao).getByRole("radio", { name: "Líder" }))
    const q = within(secao).getByTestId("lider-quali")
    expect(q).toHaveTextContent("Legenda do filtro por IA.")
    expect(q).toHaveTextContent("1 ativo ficou sem parecer.")
    expect(q).toHaveTextContent("❌ CCCC3 (Segmento A) — vetada: Motivo do veto.")
    expect(q).toHaveTextContent("🔁 AAAA3 herda a vaga de CCCC3 (Segmento A)")
    expect(within(q).getByText("⚠️ Aprovadas com ressalva (1)")).toBeInTheDocument()
    expect(q).toHaveTextContent("BBBB4: Ressalva de teste.")
    expect(within(secao).getByTestId("lider-quali-AAAA3")).toHaveTextContent("Parecer da IA: aprovada")
    expect(within(secao).getByTestId("lider-quali-BBBB4")).toHaveTextContent("Parecer da IA: aprovada com ressalva")
  })

  it("sem o filtro por IA, a líder não mostra a seção nem o parecer por cartão", async () => {
    rotas["/api/empresas-b3/criacao"] = { ok: true, corpo: { ...spec, gate_quali: { ...spec.gate_quali, disponivel: true } } }
    rotas["/api/empresas-b3/criacao/rodar"] = { ok: true, corpo: resultado }
    render(<AbaCriacaoB3 />)
    fireEvent.click(await screen.findByRole("button", { name: "Gerar portfólio" }))
    const secao = await screen.findByTestId("resultado-b3")
    expect(corpos).toEqual([])
    fireEvent.click(within(secao).getByRole("radio", { name: "Líder" }))
    expect(within(secao).queryByTestId("lider-quali")).not.toBeInTheDocument()
    expect(within(secao).queryByTestId("lider-quali-AAAA3")).not.toBeInTheDocument()
  })

  it("mostra quem o filtro tirou da líder e quem entrou", async () => {
    const filtro = {
      medicao: "Medição da rodada.", titulo: "🧪 Filtro trocou 2", sem_trocas: null,
      trocas: [
        { sai: "CCCC3", entra: "DDDD3", segmento: "Segmento A" },
        { sai: "EEEE3", entra: null, segmento: null },
      ],
    }
    rotas["/api/empresas-b3/criacao/rodar"] = { ok: true, corpo: { ...resultado, lider: { ...lider, filtro_nf: filtro } } }
    render(<AbaCriacaoB3 />)
    fireEvent.click(await screen.findByRole("button", { name: "Gerar portfólio" }))
    const secao = await screen.findByTestId("resultado-b3")
    fireEvent.click(within(secao).getByRole("radio", { name: "Líder" }))
    const bloco = within(secao).getByTestId("lider-filtro-nf")
    expect(within(bloco).getByText("🧪 Filtro trocou 2")).toBeInTheDocument()
    expect(within(bloco).getByText("CCCC3 → DDDD3 · Segmento A")).toBeInTheDocument()
    expect(within(bloco).getByText("EEEE3 → ninguém (o segmento perde a vaga)")).toBeInTheDocument()
    expect(within(bloco).getByText("Medição da rodada.")).toBeInTheDocument()
  })

  it("sem trocas, a líder diz que ninguém estava entre os piores", async () => {
    const filtro = { medicao: "Medição.", titulo: null, sem_trocas: "Nenhuma líder entre os piores.", trocas: [] }
    rotas["/api/empresas-b3/criacao/rodar"] = { ok: true, corpo: { ...resultado, lider: { ...lider, filtro_nf: filtro } } }
    render(<AbaCriacaoB3 />)
    fireEvent.click(await screen.findByRole("button", { name: "Gerar portfólio" }))
    const secao = await screen.findByTestId("resultado-b3")
    fireEvent.click(within(secao).getByRole("radio", { name: "Líder" }))
    expect(within(secao).getByTestId("lider-filtro-nf")).toHaveTextContent("Nenhuma líder entre os piores.")
  })

  it("a trajetória macro da líder pede a carteira mostrada pelo id da geração", async () => {
    const execucao = "0123456789abcdef0123456789abcdef"
    const macro = { contexto: "O ajuste macro não é previsão.", modo: "moderate",
                    trajetoria: { titulo: "🕰️ Trajetória de teste", legenda: "Legenda.", botao: "Calcular trajetória", execucao } }
    rotas["/api/empresas-b3/criacao/rodar"] = { ok: true, corpo: { ...resultado, lider: { ...lider, macro } } }
    rotas["/api/empresas-b3/criacao/trajetoria"] = { ok: true, corpo: {
      titulo: "🕰️ Trajetória de teste", legenda: "Legenda.", detalhes: [], botao: "Calcular trajetória",
      rotulo_ano: "Data de corte", colunas: [{ chave: "ativo", rotulo: "Ativo" }, { chave: "peso_contextual", rotulo: "Peso contextual" }],
      anos: [2026], por_ano: { 2026: [{ ativo: "AAAA3", peso_fundamental: 0.5, peso_contextual: 0.55, delta_peso: 0.05,
                                        impacto_macro: 1, cobertura: 1 }] },
      avisos: [], erro: null,
    } }
    render(<AbaCriacaoB3 />)
    fireEvent.click(await screen.findByRole("button", { name: "Gerar portfólio" }))
    const secao = await screen.findByTestId("resultado-b3")
    fireEvent.click(within(secao).getByRole("radio", { name: "Líder" }))
    const bloco = within(secao).getByTestId("trajetoria-macro")
    expect(within(bloco).getByText("🕰️ Trajetória de teste")).toBeInTheDocument()
    expect(chamadas.filter((u) => u.includes("/criacao/trajetoria"))).toEqual([])
    fireEvent.click(within(bloco).getByRole("button", { name: "Calcular trajetória" }))
    expect(await within(bloco).findByText("AAAA3")).toBeInTheDocument()
    expect(chamadas.filter((u) => u.includes("/criacao/trajetoria"))).toEqual([expect.stringMatching(
      new RegExp(`^/api/empresas-b3/criacao/trajetoria\\?execucao=${execucao}&acompanhamento=[0-9a-f-]{36}$`))])
  })

  it("sem a camada macro, a líder não mostra o peso antes do ajuste", async () => {
    rotas["/api/empresas-b3/criacao/rodar"] = { ok: true, corpo: { ...resultado, lider: { ...lider, macro: null } } }
    render(<AbaCriacaoB3 />)
    fireEvent.click(await screen.findByRole("button", { name: "Gerar portfólio" }))
    const secao = await screen.findByTestId("resultado-b3")
    fireEvent.click(within(secao).getByRole("radio", { name: "Líder" }))
    expect(within(secao).getByTestId("lider-AAAA3")).toBeInTheDocument()
    expect(within(secao).queryByTestId("lider-macro")).not.toBeInTheDocument()
    expect(within(secao).queryByTestId("lider-fundamental-AAAA3")).not.toBeInTheDocument()
  })

  it("salva a líder com o id da geração e relê o histórico", async () => {
    rotas["/api/empresas-b3/criacao/rodar"] = { ok: true, corpo: resultado }
    rotas["/api/chat/token"] = { ok: true, corpo: { cabecalho: "X-Teste", token: "t" } }
    const corpos: unknown[] = []
    const fetchBase = vi.mocked(fetch).getMockImplementation()!
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      if (new URL(url).pathname === "/api/configuracoes/carteira-padrao/b3/salvar") {
        corpos.push(JSON.parse(String(init?.body)))
        chamadas.push("/api/configuracoes/carteira-padrao/b3/salvar")
        return { ok: true, status: 200, json: async () => ({ id: "x", mensagem: "Salvo (teste)." }) }
      }
      return fetchBase(url, init)
    }))
    render(<AbaCriacaoB3 />)
    fireEvent.click(await screen.findByRole("button", { name: "Gerar portfólio" }))
    const secao = await screen.findByTestId("resultado-b3")
    expect(within(secao).queryByTestId("salvar-carteira-b3")).not.toBeInTheDocument()
    fireEvent.click(within(secao).getByRole("radio", { name: "Líder" }))
    const bloco = within(secao).getByTestId("salvar-carteira-b3")
    expect(within(bloco).getByText("💾 Salvar como portfólio padrão")).toBeInTheDocument()
    expect(within(bloco).getByTestId("kpi-salvar-2")).toHaveTextContent("1.23")
    const lidas = () => chamadas.filter((u) => u.includes("/b3/versoes")).length
    await abrirOpcoes()
    const lidasAntes = lidas()
    fireEvent.click(within(bloco).getByRole("button", { name: "Salvar portfólio padrão" }))
    expect(await within(bloco).findByRole("status")).toHaveTextContent("Salvo (teste).")
    expect(corpos).toEqual([{ execucao: "f".repeat(32) }])
    await waitFor(() => expect(lidas()).toBeGreaterThan(lidasAntes))
    expect(chamadas.filter((u) => u.includes("/criacao/rodar")).length).toBe(1)
  })

  it("desliga o salvar com o motivo da API", async () => {
    rotas["/api/empresas-b3/criacao/rodar"] = {
      ok: true,
      corpo: { ...resultado, lider: { ...lider, salvar: { ...lider.salvar!, pode_salvar: false, motivo: "Motivo de teste." } } },
    }
    render(<AbaCriacaoB3 />)
    fireEvent.click(await screen.findByRole("button", { name: "Gerar portfólio" }))
    const secao = await screen.findByTestId("resultado-b3")
    fireEvent.click(within(secao).getByRole("radio", { name: "Líder" }))
    const bloco = within(secao).getByTestId("salvar-carteira-b3")
    expect(within(bloco).getByRole("button", { name: "Salvar portfólio padrão" })).toBeDisabled()
    expect(within(bloco).getByText("Motivo de teste.")).toBeInTheDocument()
    expect(chamadas.filter((u) => u.includes("/b3/salvar"))).toEqual([])
  })

  it("mostra o vazio da nota e fatores que a API devolve", async () => {
    rotas["/api/empresas-b3/criacao/rodar"] = {
      ok: true, corpo: { ...resultado, nota_fatores: { ...notaFatores, tabela: null, vazio: "Sem lista de teste." } },
    }
    render(<AbaCriacaoB3 />)
    fireEvent.click(await screen.findByRole("button", { name: "Gerar portfólio" }))
    const secao = await screen.findByTestId("resultado-b3")
    fireEvent.click(within(secao).getByRole("radio", { name: "Nota e fatores" }))
    expect(within(secao).getByText("Sem lista de teste.")).toBeInTheDocument()
  })

  it("mostra o aviso de espera e trava o botão enquanto roda", async () => {
    let soltar: (r: Resposta) => void = () => {}
    const pendente = new Promise<Resposta>((res) => { soltar = res })
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      const u = new URL(url)
      chamadas.push(`${u.pathname}${u.search}`)
      const r = u.pathname === "/api/empresas-b3/criacao/rodar" ? await pendente : rotas[u.pathname] as Resposta
      return { ok: r.ok, status: r.status ?? 200, json: async () => r.corpo }
    }))
    render(<AbaCriacaoB3 />)
    const botao = await screen.findByRole("button", { name: "Gerar portfólio" })
    fireEvent.click(botao)
    expect(await screen.findByRole("status")).toHaveTextContent("Pode levar alguns minutos.")
    expect(screen.getByRole("progressbar")).not.toHaveAttribute("aria-valuenow")
    expect(botao).toBeDisabled()
    soltar({ ok: true, corpo: { ...resultado, rota_valor: null } })
    expect(await screen.findByTestId("resultado-b3")).toBeInTheDocument()
    expect(screen.queryByRole("progressbar")).toBeNull()
    expect(botao).toBeEnabled()
  })

  it("mostra o erro da geração e o vazio que a API devolve", async () => {
    rotas["/api/empresas-b3/criacao/rodar"] = {
      ok: true, corpo: { ...resultado, erro: "Falhou de teste.", vazio: null, rota_valor: null, avisos: [] },
    }
    render(<AbaCriacaoB3 />)
    fireEvent.click(await screen.findByRole("button", { name: "Gerar portfólio" }))
    expect(await screen.findByRole("alert")).toHaveTextContent("Falhou de teste.")
    expect(screen.queryByText(/Segmentos avaliados/)).not.toBeInTheDocument()
  })

  it("mostra a falha da chamada como alerta", async () => {
    rotas["/api/empresas-b3/criacao/rodar"] = { ok: false, status: 422, corpo: { detail: "parâmetro inválido" } }
    render(<AbaCriacaoB3 />)
    fireEvent.click(await screen.findByRole("button", { name: "Gerar portfólio" }))
    expect(await screen.findByRole("alert")).toHaveTextContent("parâmetro inválido")
  })

  it("descarta o resultado quando os controles mudam", async () => {
    rotas["/api/empresas-b3/criacao/rodar"] = { ok: true, corpo: resultado }
    render(<AbaCriacaoB3 />)
    fireEvent.click(await screen.findByRole("button", { name: "Gerar portfólio" }))
    await screen.findByTestId("resultado-b3")
    await abrirOpcoes()
    fireEvent.change(screen.getByLabelText("Aporte"), { target: { value: "2000" } })
    expect(screen.queryByTestId("resultado-b3")).not.toBeInTheDocument()
    expect(screen.queryByText("Nenhuma geração ainda.")).toBeNull()
  })

  it("mostra a composição da rota e os cinco patches recolhidos no lugar do desempenho", async () => {
    rotas["/api/empresas-b3/criacao/rodar"] = { ok: true, corpo: resultado }
    render(<AbaCriacaoB3 />)
    fireEvent.click(await screen.findByRole("button", { name: "Gerar portfólio" }))
    const bloco = within(await screen.findByTestId("resultado-b3"))
    expect(bloco.queryByTestId("secao-safras")).toBeNull()
    expect(bloco.getByTestId("fatia-Energia")).toHaveTextContent("100,0%")
    const patches = bloco.getAllByText(/^Patch [1-5] —/)
    expect(patches).toHaveLength(5)
    for (const patch of patches) {
      expect(patch.closest("details")).not.toHaveAttribute("open")
      fireEvent.click(patch)
    }
    expect(await bloco.findByText("75,0")).toBeVisible()
    expect(await bloco.findByText("2024, 2025")).toBeVisible()
    expect(await bloco.findByText("Empresas por setor")).toBeVisible()
    expect(await bloco.findByText(/Alfa vs. pesos iguais: N\/D/)).toBeVisible()
    expect(await bloco.findByText("12,0%")).toBeVisible()
    fireEvent.click(bloco.getByRole("radio", { name: "Nota e fatores" }))
    expect(bloco.queryByTestId("fatia-Energia")).toBeNull()
    expect(bloco.queryByText("AAAA3")).toBeNull()
  })

  it("mostra o que esperar da safra vigente como a API manda", async () => {
    rotas["/api/empresas-b3/criacao/rodar"] = { ok: true, corpo: resultado }
    render(<AbaCriacaoB3 />)
    fireEvent.click(await screen.findByRole("button", { name: "Gerar portfólio" }))
    const bloco = within(await screen.findByTestId("expectativa-safras"))
    expect(bloco.getByText("🎯 O que esperar da safra vigente")).toBeInTheDocument()
    expect(bloco.getByTestId("kpi-expectativa-0")).toHaveTextContent("Sim, de teste")
    expect(bloco.getByTestId("kpi-expectativa-0")).toHaveTextContent("Rank-IC médio +0.050")
    expect(bloco.getByTestId("kpi-expectativa-3")).toHaveTextContent("Supera o mercado? (A s/ equal-weight)")
    expect(bloco.queryByText("Ordena")).toBeNull()
    expect(bloco.queryByText("Fonte de teste.")).toBeNull()
    expect(bloco.queryByText(/Leitura do IC de teste/)).toBeNull()
    expect(bloco.queryByText(/O que é Rank-IC/)).not.toBeInTheDocument()
    expect(bloco.queryByText("Explicação de teste.")).not.toBeInTheDocument()
    expect(bloco.getByText("Nota de independência de teste.")).toBeInTheDocument()
  })

  it("sem leitura do IC não mostra a bússola", async () => {
    rotas["/api/empresas-b3/criacao/rodar"] = {
      ok: true, corpo: { ...resultado, safras: { ...safras, expectativa: { ...safras.expectativa, leitura: null, detalhes: [] } } },
    }
    render(<AbaCriacaoB3 />)
    fireEvent.click(await screen.findByRole("button", { name: "Gerar portfólio" }))
    const bloco = within(await screen.findByTestId("expectativa-safras"))
    expect(bloco.queryByText(/🧭/)).not.toBeInTheDocument()
    expect(bloco.queryByText("Detalhe técnico")).not.toBeInTheDocument()
  })
})
