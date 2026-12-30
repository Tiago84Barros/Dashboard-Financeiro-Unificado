import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { AbaCriacao } from "./Criacao"
import type { CriacaoResultado, CriacaoSpec, EstadoPerfil } from "./tipos"
import { validacaoSintetica } from "./validacaoFixture"

vi.mock("recharts", async (original) => {
  const { comContainerFixo } = await import("@/test/recharts")
  return comContainerFixo(await original())
})

// Dados 100% sintéticos (repositório público): tickers e números inventados.
const perfilPadrao: EstadoPerfil = { ativo: "Equilibrado", selo: "Equilibrado", tom: "positivo", alertas: [], personalizado: null }

vi.mock("@/kit/globo/GloboCena", () => ({ default: () => <div data-testid="globo-de-teste" /> }))

const spec: CriacaoSpec = {
  estudo: {
    titulo: "📚 Carteira do estudo (teste)", legenda: "Legenda do estudo.",
    colunas: { ticker: "Fundo", nome: "O que reúne", carteira_pct: "Parte da carteira", patrimonio_pct: "Parte do patrimônio total" },
    tabela: [{ ticker: "FND1", nome: "Fundo de teste um", carteira_pct: 70, patrimonio_pct: 28 },
             { ticker: "FND2", nome: "Fundo de teste dois", carteira_pct: 30, patrimonio_pct: 12 }],
    limites: ["Regra não provada (teste)."],
    salvar: { botao: "💾 Salvar os fundos do estudo", ajuda: "Grava os fundos do estudo." },
  },
  titulo: "🚀 Criação de Portfólio — EUA",
  metadados: [{ rotulo: "Universo", valor: "Vitrine EUA" }],
  avisos: ["Vitrine com lacuna de teste."],
  detalhes: ["Leitura: ok."],
  vazio: null,
  parametros: [
    { chave: "modo", rotulo: "Modo", tipo: "opcao", padrao: "a", ajuda: "Ajuda do modo",
      opcoes: [{ valor: "a", rotulo: "Modo A" }, { valor: "b", rotulo: "Modo B" }] },
    { chave: "n", rotulo: "Número de empresas", tipo: "numero", padrao: 10, ajuda: null, min: 1, max: 30, passo: 1, inteiro: true },
    { chave: "teto", rotulo: "Usar teto", tipo: "booleano", padrao: false, ajuda: null },
    { chave: "teto_valor", rotulo: "Teto por empresa", tipo: "numero", padrao: 0.2, ajuda: null, depende_de: "teto" },
    { chave: "historico", rotulo: "Usar histórico", tipo: "booleano", padrao: false, ajuda: null, exige_historico: true },
  ],
  perfis: [
    { nome: "Equilibrado", resumo: "Resumo equilibrado.", valores: { modo: "a", n: 10 }, evidencias: ["Evidência **um**."], ressalva: null },
    { nome: "Concentrado", resumo: "Resumo concentrado.", valores: { modo: "b", n: 5 }, evidencias: [], ressalva: "Ressalva de teste." },
  ],
  valores: { modo: "a", n: 10, teto: false, teto_valor: 0.2, historico: false },
  perfil: perfilPadrao,
  historico_disponivel: false,
  textos: {
    intro: "Introdução de teste.", duas_etapas: "Duas etapas de teste.", universo_acoes: "Só **ações**.",
    sem_execucao: "Ajuste e rode.", parametros_alterados: "Parâmetros mudaram desde a última execução.",
    titulo_perfil: "Perfil de configuração", ajuda_perfil: "Ajuda do perfil.", titulo_evidencias: "Por que estes valores",
    legenda_parametros: "Legenda dos parâmetros.", legenda_tetos: "Legenda dos tetos.",
    titulos: { composicao: "Composição de Entrada",
               selecionadas: "Empresas Selecionadas", piso: "Piso de qualidade",
               resumo: "Resumo do Portfólio",
               dispersao: "Relação entre Score e Cobertura", validacao: "Validação histórica", metodologia: "Metodologia" },
    rotulos_dispersao: { coverage: "Cobertura (%)", entry_score: "Score de entrada" },
    metodologia: "Texto da **metodologia**.",
    nota_streamlit: "Salvar continua no Streamlit.", nota_demora: "Pode levar alguns minutos.", macro_ajuda: "Ajuda macro.",
    salvar_botao: "💾 Salvar como carteira padrão", salvar_ajuda: "Grava a carteira desta execução.",
  },
}

const EXECUCAO = "e".repeat(32)
const SALVA_AGORA = "Esta é a carteira padrão salva (teste)."

const resultado: CriacaoResultado = {
  valores: spec.valores, assinatura: {}, vazio: null, erro: null,
  avisos: ["Aviso do resultado."], detalhes: ["Detalhe do resultado."],
  revisao: {
    titulo: "Revisão da carteira", legenda: "Legenda da revisão.",
    kpis: [{ id: "alocado", rotulo: "Alocado", valor: "100,0%", detalhe: "do capital", tom: "positivo" }],
    alocado: 1, livre: 0,
    cards: [{ ticker: "USAA", categoria: "Tecnologia", peso: "60,0%", score: "Score 80", score_valor: 80, tom: "positivo",
              situacao: "Indústria aprovada", aprovado: true, grupo: "Software" },
            { ticker: "USBB", categoria: "Saúde", peso: "40,0%", score: "Score 70", score_valor: 70, tom: "info",
              situacao: null, aprovado: null, grupo: null }],
    tabela: [{ Ativo: "USAA", "Peso do capital total": "60,0%" }, { Ativo: "USBB", "Peso do capital total": "40,0%" }],
    sem_ativo: null,
    metas: [{ Categoria: "Tecnologia", "Meta mínima": "10%", "Meta máxima": "60%", "Alocação obtida": "60%" }],
    alocacao: { ativos: [{ nome: "USAA", valor: 0.6 }, { nome: "USBB", valor: 0.4 }], setores: [{ nome: "Tecnologia", valor: 1 }] },
    exportacao: { rotulo: "Baixar composição para revisão", arquivo: "us_review_composicao.json",
                  conteudo: { status: "proposta_para_revisao", can_publish: false, items: [{ ticker: "USAA", weight: 0.6 }] } },
  },
  macro: { contexto: "Impactos macro são contexto histórico.",
           trajetoria: { titulo: "🕰️ Trajetória sintética", legenda: "Legenda da trajetória.", botao: "Calcular trajetória" } },
  composicao: [{ id: "verificadas", rotulo: "Indústrias verificadas", valor: "3", ajuda: "Ajuda da composição", alerta: true }],
  sem_carteira: null,
  selecionadas: { legenda: "Legenda das selecionadas.", cards: [{ logo: "https://exemplo.test/uscc.png", symbol: "USCC", nome: "Gamma Corp", setor: "Tecnologia",
    industria: "Software", peso: "50,0%", score: "75", capital: "US$ 500", impacto_macro: "Neutro", giro: "Alto" }] },
  piso: { legenda: "Legenda do piso.", reprovados: [{ ticker: "USBC", industria: "Software", motivo: "ROE negativo" }],
          substituicoes: [{ entrou: "USCC", saiu: "USBC", industria: "Software" }], sem_substituto: null, afrouxado: null, preservada: null },
  portao: { titulo: "Portão da Inteligência", aberto: true, legenda: "Legenda do portão.",
            linhas: [{ tipo: "vetado", texto: "**USBC** vetada pela Inteligência." }] },
  resumo: { kpis: [{ id: "n", rotulo: "Empresas", valor: "2" }], bloqueio_publicacao: "Publicação bloqueada no teste." },
  alocacao: { ativos: [{ nome: "USCC", valor: 1 }], setores: [{ nome: "Tecnologia", valor: 1 }] },
  dispersao: [{ x: 90, y: 75, nome: "USCC", setor: "Tecnologia", peso: 1 }],
  validacao: { disponivel: true, texto: null, aviso: null },
  execucao: EXECUCAO,
}

type Resposta = { ok: boolean; status?: number; corpo: unknown }
let rotas: Record<string, Resposta | ((url: string) => Resposta | Promise<Resposta>)>
let chamadas: string[]

beforeEach(() => {
  vi.stubGlobal("matchMedia", (q: string) => ({ matches: false, media: q, addEventListener() {}, removeEventListener() {} }))
  chamadas = []
  rotas = {
    "/api/empresas-americanas/criacao/perfil": { ok: true, corpo: perfilPadrao },
    "/api/empresas-americanas/criacao/rodar": { ok: true, corpo: resultado },
    "/api/empresas-americanas/criacao/validacao": { ok: true, corpo: validacaoSintetica() },
    "/api/empresas-americanas/criacao": { ok: true, corpo: spec },
    // Histórico da carteira-modelo (HistoricoCarteiraPadrao.test.tsx cobre o bloco): sem versão arquivada.
    "/api/configuracoes/carteira-padrao/us/versoes": { ok: true, corpo: { titulo: "Histórico", versoes: [], textos: { versao: "", confirmar: "", botao: "" } } },
  }
  vi.stubGlobal("fetch", vi.fn(async (url: string) => {
    const u = new URL(url)
    chamadas.push(`${u.pathname}${u.search}`)
    const caminho = u.pathname
    const rota = rotas[caminho]
    const r = typeof rota === "function" ? await rota(`${u.pathname}${u.search}`) : rota
    if (!r) return { ok: false, status: 404, json: async () => ({ detail: "não encontrado" }) }
    return { ok: r.ok, status: r.status ?? 200, json: async () => r.corpo }
  }))
})
afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals() })

const consulta = (url: string) => Object.fromEntries(new URLSearchParams(url.split("?")[1] ?? ""))

async function abrirOpcoes() {
  fireEvent.click(await screen.findByRole("button", { name: "Opções", expanded: false }))
}

describe("AbaCriacao", () => {
  it("o globo aparece antes dos controles e não é remontado quando eles chegam", async () => {
    vi.stubGlobal("WebGL2RenderingContext", class {})
    const contexto = vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue({ getExtension: () => null } as never)
    let entregar = () => {}
    rotas["/api/empresas-americanas/criacao"] = () => new Promise<Resposta>((r) => { entregar = () => r({ ok: true, corpo: spec }) })
    rotas["/api/globo/eua"] = { ok: true, corpo: { disponivel: true, gerado_em: "2026-01-01", fonte: "Fonte de teste",
      lugares: [["Alfa", 1, 2]], setores: ["S"], empresas: [["USCC", "Gamma", 0, 0]], sem_lugar: [] } }
    render(<AbaCriacao />)
    const globo = await screen.findByTestId("globo-de-teste")
    expect(screen.getByRole("status")).toHaveTextContent("Carregando…")
    expect(screen.queryByRole("button", { name: "Gerar portfólio" })).not.toBeInTheDocument()
    entregar()
    expect(await screen.findByRole("button", { name: "Gerar portfólio" })).toBeEnabled()
    expect(screen.getByTestId("globo-de-teste")).toBe(globo)
    contexto.mockRestore()
  })

  it("falha ao ler os controles mostra o motivo e deixa tentar de novo", async () => {
    rotas["/api/empresas-americanas/criacao"] = { ok: false, status: 500, corpo: { detail: "Falhou." } }
    render(<AbaCriacao />)
    expect(await screen.findByRole("alert")).toHaveTextContent("Não foi possível carregar")
    rotas["/api/empresas-americanas/criacao"] = { ok: true, corpo: spec }
    fireEvent.click(screen.getByRole("button", { name: "Tentar de novo" }))
    expect(await screen.findByRole("button", { name: "Gerar portfólio" })).toBeInTheDocument()
  })

  it("os cinco cards da composição ficam na mesma linha", async () => {
    const kpis = ["a", "b", "c", "d", "e"].map((id) => ({ id, rotulo: id, valor: "1" }))
    rotas["/api/empresas-americanas/criacao/rodar"] = { ok: true, corpo: { ...resultado, composicao: kpis } }
    render(<AbaCriacao />)
    fireEvent.click(await screen.findByRole("button", { name: "Gerar portfólio" }))
    const card = await screen.findByTestId("kpi-composicao-a")
    expect(card.closest(".grid")).toHaveClass("lg:grid-cols-5")
  })

  it("restaurar outra versão da carteira-modelo apaga o resultado, que comparava com a versão antiga", async () => {
    const VERSAO = "22222222-2222-4222-8222-222222222222"
    const textos = { versao: "Versão arquivada", confirmar: "Confirmo a restauração.", botao: "Restaurar versão selecionada" }
    rotas["/api/configuracoes/carteira-padrao/us/versoes"] = { ok: true, corpo: {
      titulo: "Histórico (teste)", textos, versoes: [{ id: VERSAO, rotulo: "01/11/2026 10:30 · 8 ativos", portao: null }] } }
    rotas["/api/chat/token"] = { ok: true, corpo: { cabecalho: "X-Token", token: "t" } }
    rotas["/api/configuracoes/carteira-padrao/us/restaurar"] = { ok: true, corpo: { id: VERSAO, mensagem: "Versão restaurada (teste)." } }
    render(<AbaCriacao />)
    fireEvent.click(await screen.findByRole("button", { name: "Gerar portfólio" }))
    expect(await screen.findByRole("heading", { name: "Resumo do Portfólio" })).toBeInTheDocument()
    await abrirOpcoes()
    fireEvent.click(await screen.findByLabelText(textos.confirmar))
    fireEvent.click(screen.getByRole("button", { name: textos.botao }))
    await waitFor(() => expect(screen.queryByRole("heading", { name: "Resumo do Portfólio" })).not.toBeInTheDocument())
    expect(chamadas).toContain("/api/configuracoes/carteira-padrao/us/restaurar")
  })

  describe("💾 Salvar como carteira padrão", () => {
    const BOTAO = /Salvar como carteira padrão/
    const NOVA = "33333333-3333-4333-8333-333333333333"
    const liberado: CriacaoResultado = { ...resultado, resumo: { ...resultado.resumo!, bloqueio_publicacao: null } }
    let corpos: unknown[]
    let versoesLidas: number

    beforeEach(() => {
      corpos = []
      versoesLidas = 0
      rotas["/api/empresas-americanas/criacao/rodar"] = { ok: true, corpo: liberado }
      rotas["/api/chat/token"] = { ok: true, corpo: { cabecalho: "X-Token", token: "t" } }
      rotas["/api/configuracoes/carteira-padrao/us/salvar"] = { ok: true, corpo: { id: NOVA, mensagem: "Carteira salva (teste).", carteira_salva: SALVA_AGORA } }
      rotas["/api/configuracoes/carteira-padrao/us/versoes"] = () => {
        versoesLidas += 1
        return { ok: true, corpo: { titulo: "Histórico", versoes: [], textos: { versao: "", confirmar: "", botao: "" } } }
      }
      const base = vi.mocked(fetch)
      vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
        if (init?.method === "POST" && url.includes("/us/salvar")) corpos.push(JSON.parse(String(init.body)))
        return base(url, init)
      }))
    })

    it("grava os controles e o id da execução, e relê o histórico", async () => {
      render(<AbaCriacao />)
      await abrirOpcoes()
      fireEvent.change(await screen.findByLabelText("Número de empresas"), { target: { value: "12" } })
      fireEvent.click(screen.getByRole("button", { name: "Gerar portfólio" }))
      const botao = await screen.findByRole("button", { name: BOTAO })
      expect(botao).toBeEnabled()
      expect(botao).toHaveAttribute("title", spec.textos.salvar_ajuda)
      await abrirOpcoes()
      const lidasAntes = versoesLidas
      fireEvent.click(botao)
      expect(await within(screen.getByTestId("salvar-carteira-us")).findByRole("status")).toHaveTextContent("Carteira salva (teste).")
      expect(corpos).toEqual([{ controles: { modo: "a", n: "12", teto: "false", teto_valor: "0.2", historico: "false" },
                                execucao: EXECUCAO }])
      await waitFor(() => expect(versoesLidas).toBeGreaterThan(lidasAntes))
    })

    it("mostra a carteira do estudo e a salva sem rodar a criação", async () => {
      rotas["/api/configuracoes/carteira-padrao/us/salvar-estudo"] = { ok: true, corpo: { id: NOVA, mensagem: "Fundos salvos (teste).", carteira_salva: SALVA_AGORA } }
      render(<AbaCriacao />)
      const secao = await screen.findByRole("region", { name: spec.estudo.titulo })
      expect(within(secao).getByRole("row", { name: /FND1.*70%.*28%/ })).toBeInTheDocument()
      expect(within(secao).getByText("Regra não provada (teste).")).toBeInTheDocument()
      fireEvent.click(within(secao).getByRole("button", { name: spec.estudo.salvar.botao }))
      expect(await within(secao).findByRole("status")).toHaveTextContent("Fundos salvos (teste).")
      expect(corpos).toEqual([{}])
    })

    it("não aparece antes de rodar e fica travado com a publicação bloqueada", async () => {
      rotas["/api/empresas-americanas/criacao/rodar"] = { ok: true, corpo: resultado }
      render(<AbaCriacao />)
      await screen.findByRole("button", { name: "Gerar portfólio" })
      expect(screen.queryByRole("button", { name: BOTAO })).not.toBeInTheDocument()
      fireEvent.click(screen.getByRole("button", { name: "Gerar portfólio" }))
      expect(await screen.findByRole("button", { name: BOTAO })).toBeDisabled()
    })

    it("fica travado sem o id da execução", async () => {
      rotas["/api/empresas-americanas/criacao/rodar"] = { ok: true, corpo: { ...liberado, execucao: null } }
      render(<AbaCriacao />)
      fireEvent.click(await screen.findByRole("button", { name: "Gerar portfólio" }))
      expect(await screen.findByRole("button", { name: BOTAO })).toBeDisabled()
    })

    it("trava quando os controles mudam depois de rodar", async () => {
      render(<AbaCriacao />)
      fireEvent.click(await screen.findByRole("button", { name: "Gerar portfólio" }))
      const botao = await screen.findByRole("button", { name: BOTAO })
      await abrirOpcoes()
      fireEvent.change(screen.getByLabelText("Modo"), { target: { value: "b" } })
      expect(botao).toBeDisabled()
      fireEvent.change(screen.getByLabelText("Modo"), { target: { value: "a" } })
      expect(botao).toBeEnabled()
    })

    it("mostra o recado da API quando a gravação é recusada", async () => {
      rotas["/api/configuracoes/carteira-padrao/us/salvar"] = { ok: false, status: 422, corpo: { detail: "Rode de novo (teste)." } }
      render(<AbaCriacao />)
      fireEvent.click(await screen.findByRole("button", { name: "Gerar portfólio" }))
      fireEvent.click(await screen.findByRole("button", { name: BOTAO }))
      const bloco = screen.getByTestId("salvar-carteira-us")
      expect(await within(bloco).findByRole("alert")).toHaveTextContent("Rode de novo (teste).")
    })
  })

  it("abre com as ações principais e só carrega os controles e o histórico sob demanda", async () => {
    render(<AbaCriacao />)
    expect(await screen.findByText(spec.titulo)).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Gerar portfólio" })).toBeEnabled()
    expect(screen.queryByLabelText("Modo")).not.toBeInTheDocument()
    expect(screen.queryByTestId("selo-perfil")).not.toBeInTheDocument()
    expect(chamadas.some(url => url.endsWith("/versoes"))).toBe(false)
    expect(within(screen.getByRole("list", { name: "Avisos" })).getByText(/Vitrine com lacuna/)).toBeInTheDocument()
    await abrirOpcoes()
    for (const texto of ["Introdução de teste.", "Vitrine EUA", "Ajuste e rode.", "Salvar continua no Streamlit.",
                         spec.textos.titulos.metodologia, spec.textos.legenda_tetos, spec.textos.ajuda_perfil]) {
      expect(screen.queryByText(texto)).not.toBeInTheDocument()
    }
    expect(screen.getByTestId("selo-perfil")).toHaveTextContent("Equilibrado")
    expect(screen.getByLabelText("Modo")).toHaveValue("a")
    expect(screen.getByLabelText("Número de empresas")).toHaveValue(10)
    // Depende de "Usar teto" (desligado): fica escondido. Histórico indisponível: desabilitado.
    expect(screen.queryByLabelText("Teto por empresa")).not.toBeInTheDocument()
    expect(screen.getByLabelText("Usar histórico")).toBeDisabled()
    expect(screen.queryByRole("button", { name: /Salvar como carteira padrão/ })).not.toBeInTheDocument()
  })

  it("mostra o controle dependente quando o pai liga", async () => {
    render(<AbaCriacao />)
    await abrirOpcoes()
    fireEvent.click(await screen.findByLabelText("Usar teto"))
    expect(screen.getByLabelText("Teto por empresa")).toHaveValue(0.2)
  })

  it("aplica o perfil escolhido e pergunta o selo à API", async () => {
    rotas["/api/empresas-americanas/criacao/perfil"] = (url) => ({
      ok: true, corpo: { ...perfilPadrao, ativo: "Concentrado", selo: consulta(url).modo === "b" ? "Concentrado" : "?" },
    })
    render(<AbaCriacao />)
    await abrirOpcoes()
    fireEvent.change(await screen.findByLabelText("Perfil"), { target: { value: "Concentrado" } })
    expect(screen.getByText("Ressalva de teste.")).toBeInTheDocument()
    fireEvent.click(screen.getByRole("button", { name: "Aplicar perfil" }))
    expect(screen.getByLabelText("Modo")).toHaveValue("b")
    expect(screen.getByLabelText("Número de empresas")).toHaveValue(5)
    await waitFor(() => expect(screen.getByTestId("selo-perfil")).toHaveTextContent("Concentrado"))
    const pedido = chamadas.find((u) => u.includes("/criacao/perfil"))
    expect(consulta(pedido ?? "")).toMatchObject({ modo: "b", n: "5", teto: "false" })
  })

  it("roda com os controles na consulta e mostra todas as seções do resultado", async () => {
    render(<AbaCriacao />)
    await abrirOpcoes()
    fireEvent.change(await screen.findByLabelText("Número de empresas"), { target: { value: "12" } })
    fireEvent.click(screen.getByRole("button", { name: "Gerar portfólio" }))
    expect(await screen.findByText("Revisão da carteira")).toBeInTheDocument()
    const pedido = chamadas.find((u) => u.includes("/criacao/rodar"))
    expect(consulta(pedido ?? "")).toEqual({ acompanhamento: expect.stringMatching(/^[a-f0-9-]{36}$/), modo: "a", n: "12", teto: "false", teto_valor: "0.2", historico: "false" })

    expect(screen.getByTestId("revisao-USAA")).toHaveTextContent("60,0%")
    expect(screen.getByTestId("kpi-revisao-alocado")).toHaveTextContent("100,0%")
    expect(screen.getByRole("table", { name: "Composição em tabela" })).toBeInTheDocument()
    expect(screen.getByRole("table", { name: "Metas por categoria" })).toBeInTheDocument()
    expect(screen.getByRole("img", { name: "Revisão: alocação por setor" })).toBeInTheDocument()
    expect(screen.getByRole("button", { name: /Baixar composição para revisão/ })).toBeInTheDocument()
    expect(screen.getByText("Impactos macro são contexto histórico.")).toBeInTheDocument()
    expect(screen.getByTestId("kpi-composicao-verificadas")).toHaveTextContent("Ajuda da composição")
    expect(screen.getByTestId("selecionada-USCC")).toHaveTextContent("Gamma Corp")
    expect(screen.getByTestId("selecionada-USCC").querySelector("img")).toHaveAttribute("src", "https://exemplo.test/uscc.png")
    expect(screen.queryByRole("img", { name: /alocação por ativo/ })).not.toBeInTheDocument()
    expect(screen.queryByText("Por ativo")).not.toBeInTheDocument()
    expect(screen.getByText("ROE negativo", { exact: false })).toBeInTheDocument()
    expect(screen.getByText(/entra no lugar de/)).toBeInTheDocument()
    expect(screen.getByText("Portão da Inteligência").closest("details")).toHaveAttribute("open")
    expect(screen.getByTestId("kpi-resumo-n")).toHaveTextContent("2")
    expect(screen.getByText("Publicação bloqueada no teste.")).toBeInTheDocument()
    expect(screen.getByRole("img", { name: "Carteira: alocação por setor" })).toBeInTheDocument()
    expect(screen.getByRole("img", { name: "Relação entre Score e Cobertura" })).toBeInTheDocument()
    expect(await screen.findByText("🧪 Teste histórico sintético")).toBeInTheDocument()
    expect(screen.getByText(/Aviso do resultado/)).toBeInTheDocument()
    expect(screen.queryByText("Ajuste e rode.")).not.toBeInTheDocument()
  })

  it("avisa quando os controles mudam depois de rodar", async () => {
    render(<AbaCriacao />)
    fireEvent.click(await screen.findByRole("button", { name: "Gerar portfólio" }))
    await screen.findByText("Revisão da carteira")
    expect(screen.queryByText(spec.textos.parametros_alterados)).not.toBeInTheDocument()
    await abrirOpcoes()
    fireEvent.change(screen.getByLabelText("Modo"), { target: { value: "b" } })
    expect(screen.getByText(spec.textos.parametros_alterados)).toBeInTheDocument()
    fireEvent.change(screen.getByLabelText("Modo"), { target: { value: "a" } })
    expect(screen.queryByText(spec.textos.parametros_alterados)).not.toBeInTheDocument()
  })

  it("mostra a demora enquanto roda e o erro da API (422)", async () => {
    let soltar: (r: Resposta) => void = () => {}
    rotas["/api/empresas-americanas/criacao/rodar"] = () => new Promise<Resposta>((ok) => { soltar = ok })
    render(<AbaCriacao />)
    fireEvent.click(await screen.findByRole("button", { name: "Gerar portfólio" }))
    // Pelo texto: sob carga, outro status ("Carregando…") pode estar na tela junto.
    expect((await screen.findByText(/Pode levar alguns minutos\./)).closest('[role="status"]')).not.toBeNull()
    expect(screen.getByRole("progressbar")).not.toHaveAttribute("aria-valuenow")
    expect(screen.getByRole("button", { name: "Gerar portfólio" })).toBeDisabled()
    await act(async () => soltar({ ok: false, status: 422, corpo: { detail: "Parâmetro inválido: n." } }))
    expect(await screen.findByRole("alert")).toHaveTextContent("Parâmetro inválido: n.")
    expect(screen.queryByRole("progressbar")).toBeNull()
  })

  it("mostra só o aviso de vazio quando a vitrine não tem dados", async () => {
    rotas["/api/empresas-americanas/criacao"] = { ok: true, corpo: { ...spec, vazio: "Sem vitrine EUA." } }
    render(<AbaCriacao />)
    expect(await screen.findByText("Sem vitrine EUA.")).toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "Gerar portfólio" })).not.toBeInTheDocument()
  })
})
