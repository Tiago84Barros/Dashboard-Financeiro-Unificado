import { fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { mockarApi as mockarApiBase } from "@/test/investimentos"
import { editorAlocacaoVazio } from "@/test/portfolio_global"
import { TelaPortfolioGlobal } from "./Tela"
import type { AnalisePg, PortfolioGlobal, RecomendacoesPg } from "./tipos"

// O editor da alocação-alvo lê a rota própria (".../alocacao") ao lado da tela.
const mockarApi = (corpos: Record<string, unknown>, status: Record<string, number> = {}) =>
  mockarApiBase({ alocacao: editorAlocacaoVazio, ...corpos }, status)

beforeEach(() => { window.location.hash = "#/portfolio_global" })
afterEach(() => vi.unstubAllGlobals())

const chamadas = () => (fetch as unknown as { mock: { calls: [string][] } }).mock.calls.map(([u]) => new URL(u))
const abrirSecao = async (nome: RegExp) => {
  fireEvent.click(await screen.findByRole("tab", { name: nome }))
  await screen.findByRole("tabpanel", { name: nome })
}

const base = {
  titulo: "🌐 Portfólio Global",
  subtitulo: "As três carteiras lidas como um único patrimônio.",
  nota: "Na web, esta tela só lê.",
}

const analise: AnalisePg = {
  correlacao: {
    info: null,
    cartoes: [{ id: "correlacao_media", titulo: "Correlação média", valor: "0,42", cor: "#5B8DEF", ajuda: "Média par a par." }],
    titulo_pares: "Pares redundantes (correlação > 0,80)",
    pares: [{ ativo1: "AAAA3", ativo2: "BBBB4", correlacao: 0.87 }],
    sem_pares: null,
  },
  fatores: {
    info: null,
    linhas: [
      { fator: "Mercado brasileiro", beta: 0.912, erro_padrao: 0.05, r2: 0.71, n_obs: 36, significativo: "✅ Sim" },
      { fator: "Ouro", beta: -0.031, erro_padrao: 0.04, r2: 0.71, n_obs: 36, significativo: "⚠️ Não" },
    ],
    nota: "Beta **por fator**.",
  },
  risco: { info: null, cartoes: [{ id: "vol_anual", titulo: "Volatilidade anual", valor: "12,3%", cor: "#5B8DEF", ajuda: "×√12" }] },
  papeis: {
    info: null,
    sem_papel: { id: "sem_papel", titulo: "Sem papel algum", valor: "1", cor: "#FC5C7D", ajuda: "nenhum papel" },
    por_papel: [{ id: "renda", titulo: "Geração de renda", valor: "1", cor: "#5B8DEF" }],
    aviso_sem_papel: "1 ativo sem papel: BBBB4.",
    classes: [{
      id: "b3", titulo: "Empresas B3 · 50,0% do patrimônio · 2 ativos",
      cards: [
        { symbol: "AAAA3", rotulo: "1 papel", cumpre: true, procedencia: "Empresas B3 · 30,00% do patrimônio",
          linhas: [{ icone: "✅", titulo: "Geração de renda", detalhe: "payout estável", tom: "positivo" },
                   { icone: "❔", titulo: "Crescimento", detalhe: "sem LPA", tom: "alerta" }],
          justificativa: "Paga proventos regulares." },
        { symbol: "BBBB4", rotulo: "nenhum papel", cumpre: false, procedencia: "",
          linhas: [{ icone: "—", titulo: "Não cumpre", detalhe: "", tom: "neutro" }], justificativa: "" },
      ],
    }],
  },
}

const cheio: PortfolioGlobal = {
  ...base,
  info: null,
  avisos: ["P/L agregado: sem dado disponível"],
  detalhes: ["Qualidade Empresas B3: cobertura 100% · 2 ativos"],
  alocacao: {
    alvos: [{ id: "b3", titulo: "Empresas B3", valor: "50,0%" }, { id: "fii", titulo: "FIIs", valor: "25,0%" }],
    total: "R$ 100.000",
    renda_fixa: "10,0%",
  },
  leitura: {
    concentracao: [
      { id: "posicoes", titulo: "Posições efetivas", cor: "#5B8DEF", valor: "3,9", detalhe: "maior: AAAA3 · 30,0%", ajuda: "1/HHI" },
      { id: "setores", titulo: "Setores efetivos", cor: "#38BDF8", valor: "1,9", detalhe: "maior: Financeiro · 60,0%", ajuda: "1/HHI" },
      { id: "gini", titulo: "Desigualdade (Gini)", cor: "#F472B6", valor: "0,07", detalhe: null, ajuda: "0 = iguais" },
    ],
    top_n: [{ id: "top1", titulo: "Top 1", cor: "#F97316", valor: "30,0%", ajuda: "a maior" }],
    metricas: {
      cartoes: [{ id: "pl", titulo: "P/L agregado", valor: "—", cor: "#5B8DEF" }],
      nota: "Usa **earnings yield ponderado**.",
    },
    qualidade: { nota: "Escalas diferentes.", itens: [{ id: "b3", titulo: "Empresas B3", valor: "62,0", cor: "#A78BFA" }], vazio: null },
    composicao: {
      classes: [{
        id: "b3", titulo: "Empresas B3 · 50,0% do patrimônio · 2 ativos",
        ativos: [
          { symbol: "AAAA3", peso: "30,00%", peso_num: 0.3, apoio: "Alfa SA · Empresas B3 · Financeiro · R$ 30.000", logo: "https://exemplo.invalid/AAAA3.png" },
          { symbol: "BBBB4", peso: "20,00%", peso_num: 0.2, apoio: "Beta SA · Empresas B3 · Outros · R$ 20.000", logo: null },
        ],
      }],
      setores: [{ rotulo: "Financeiro", peso: 30, n_ativos: 1 }, { rotulo: "Outros", peso: 20, n_ativos: 1 }],
      paises: [{ rotulo: "BR", peso: 75, n_ativos: 3 }],
    },
    divisao: [
      { id: "classes", titulo: "Por classe", fatias: [{ nome: "Empresas B3", valor: 75 }, { nome: "FIIs", valor: 25 }] },
      { id: "setores", titulo: "Por setor", fatias: [{ nome: "Financeiro", valor: 60 }, { nome: "Demais (3)", valor: 40 }] },
      { id: "paises", titulo: "Por país", fatias: [{ nome: "BR", valor: 100 }] },
    ],
  },
  analise,
  black_litterman: null,
  recomendacoes: null,
  conversa: null,
  versao: null,
}

describe("TelaPortfolioGlobal", () => {
  it("lê a rota e mostra cabeçalho, alocação salva e as seções da leitura", async () => {
    mockarApi({ "portfolio-global": cheio })
    render(<TelaPortfolioGlobal />)
    expect(await screen.findByRole("heading", { name: "🌐 Portfólio Global" })).toBeInTheDocument()
    expect(chamadas().filter(u => u.pathname === "/api/portfolio-global")).toHaveLength(1)
    expect(screen.queryByText("Na web, esta tela só lê.")).toBeNull()
    await screen.findByTestId("alocacao")

    const aloc = screen.getByTestId("alocacao")
    expect(aloc).toHaveTextContent("Empresas B3: 50,0%")
    expect(aloc).toHaveTextContent("Renda fixa: 10,0%")
    expect(aloc).toHaveTextContent("Total de referência: R$ 100.000")

    const conc = screen.getByTestId("kpi-concentracao-posicoes")
    expect(conc).toHaveTextContent("3,9")
    expect(conc).toHaveTextContent("maior: AAAA3 · 30,0%")
    expect(conc).toHaveAttribute("title", "1/HHI")
    expect(screen.getByTestId("kpi-top-top1")).toHaveTextContent("30,0%")
    expect(screen.getByTestId("kpi-metricas-pl")).toHaveTextContent("—")
    expect(screen.queryByText(/earnings yield ponderado/)).toBeNull()
    expect(screen.queryByText("Escalas diferentes.")).toBeNull()
    expect(screen.getByTestId("kpi-qualidade-b3")).toHaveTextContent("62,0")
  })

  it("divisão: uma pizza por dimensão, com o número efetivo embaixo em vez de cartão", async () => {
    mockarApi({ "portfolio-global": cheio })
    render(<TelaPortfolioGlobal />)
    const classe = await screen.findByRole("region", { name: "Por classe" })
    expect(within(classe).getByRole("img", { name: "Patrimônio por classe" })).toBeInTheDocument()
    expect(within(classe).getByTestId("fatia-Empresas B3")).toHaveTextContent("75,0%")
    const setor = screen.getByRole("region", { name: "Por setor" })
    expect(within(setor).getByTestId("fatia-Demais (3)")).toHaveTextContent("40,0%")
    expect(within(setor).getByTestId("efetivo-setores")).toHaveTextContent("Setores efetivos: 1,9")
    expect(within(setor).getByTestId("efetivo-setores")).toHaveAttribute("title", "1/HHI")
    expect(screen.getByRole("region", { name: "Por país" })).toBeInTheDocument()
    expect(screen.queryByTestId("kpi-concentracao-setores")).toBeNull()
    expect(screen.getByTestId("kpi-concentracao-gini")).toHaveTextContent("0,07")
  })

  it("composição por ativo agrupa por classe, com logo quando há", async () => {
    mockarApi({ "portfolio-global": cheio })
    render(<TelaPortfolioGlobal />)
    const secao = await screen.findByRole("region", { name: "Empresas B3 · 50,0% do patrimônio · 2 ativos" })
    const a = within(secao).getByTestId("ativo-AAAA3")
    expect(a).toHaveTextContent("30,00%")
    expect(a).toHaveTextContent("Alfa SA · Empresas B3 · Financeiro · R$ 30.000")
    expect(a.querySelector("img")).toHaveAttribute("src", "https://exemplo.invalid/AAAA3.png")
    expect(within(secao).getByTestId("ativo-BBBB4").querySelector("img")).toBeNull()
  })

  it("abas Por setor e Por país mostram as tabelas da API", async () => {
    mockarApi({ "portfolio-global": cheio })
    render(<TelaPortfolioGlobal />)
    fireEvent.click(await screen.findByRole("tab", { name: "Por setor" }))
    const setor = await screen.findByRole("table", { name: "Por setor" })
    expect(within(setor).getByText("Financeiro")).toBeInTheDocument()
    expect(within(setor).getByText("Outros")).toBeInTheDocument()
    fireEvent.click(screen.getByRole("tab", { name: "Por país" }))
    expect(within(await screen.findByRole("table", { name: "Por país" })).getByText("BR")).toBeInTheDocument()
  })

  it("avisos da análise ficam fora da visão geral e aparecem em Risco e em Detalhes", async () => {
    mockarApi({ "portfolio-global": cheio })
    render(<TelaPortfolioGlobal />)
    await screen.findByRole("heading", { name: "🌐 Portfólio Global" })
    expect(screen.queryByText(/Dados que faltaram/)).not.toBeInTheDocument()
    await abrirSecao(/Risco e estratégia/)
    expect(screen.queryByText(/Dados que faltaram/)).not.toBeInTheDocument()
    await abrirSecao(/Detalhes/)
    expect(screen.queryByText(/Dados que faltaram/)).not.toBeInTheDocument()
    expect(screen.getByText("Detalhe técnico")).toBeInTheDocument()
    expect(screen.getByText("Qualidade Empresas B3: cobertura 100% · 2 ativos")).toBeInTheDocument()
  })

  it("sem alvo: mostra só a mensagem, sem seções nem alocação", async () => {
    mockarApi({ "portfolio-global": { ...base, info: "Defina a alocação-alvo.", avisos: [], detalhes: [],
                                      alocacao: { alvos: [], total: null, renda_fixa: null }, leitura: null, analise: null, black_litterman: null, recomendacoes: null } })
    render(<TelaPortfolioGlobal />)
    expect(await screen.findByText("Defina a alocação-alvo.")).toBeInTheDocument()
    expect(screen.queryByTestId("alocacao")).not.toBeInTheDocument()
    expect(screen.queryByText("Concentração")).not.toBeInTheDocument()
    expect(screen.queryByText(/Dados que faltaram/)).not.toBeInTheDocument()
    expect(screen.queryByText("Correlação, fatores e risco")).not.toBeInTheDocument()
  })

  it("qualidade sem score mostra o texto da API no lugar dos cartões", async () => {
    mockarApi({ "portfolio-global": { ...cheio, leitura: { ...cheio.leitura!, qualidade: { nota: "n", itens: [], vazio: "Sem score." } } } })
    render(<TelaPortfolioGlobal />)
    expect(await screen.findByText("Sem score.")).toBeInTheDocument()
    expect(screen.queryByTestId("qualidade")).not.toBeInTheDocument()
  })

  it("correlação: cartões e tabela de pares com 2 casas", async () => {
    mockarApi({ "portfolio-global": cheio })
    render(<TelaPortfolioGlobal />)
    await abrirSecao(/Risco e estratégia/)
    expect(await screen.findByRole("heading", { name: "Correlação, fatores e risco" })).toBeInTheDocument()
    const media = screen.getByTestId("kpi-correlacao-correlacao_media")
    expect(media).toHaveTextContent("0,42")
    expect(media.parentElement).toHaveAttribute("title", "Média par a par.")
    expect(screen.getByText("Pares redundantes (correlação > 0,80)")).toBeInTheDocument()
    const pares = screen.getByRole("table", { name: "Pares redundantes" })
    expect(within(pares).getByText("0,87")).toBeInTheDocument()
    expect(within(pares).getByText("BBBB4")).toBeInTheDocument()
  })

  it("fatores: tabela com as casas do Streamlit, marca de significância e nota", async () => {
    mockarApi({ "portfolio-global": cheio })
    render(<TelaPortfolioGlobal />)
    await abrirSecao(/Risco e estratégia/)
    const t = await screen.findByRole("table", { name: "Exposição a fatores" })
    expect(within(t).getByText("0,912")).toBeInTheDocument()
    expect(within(t).getByText("-0,031")).toBeInTheDocument()
    expect(within(t).getByText("⚠️ Não")).toBeInTheDocument()
    expect(screen.getByText(/marca o fator sem evidência.*pode ser só ruído da amostra/)).toBeInTheDocument()
  })

  it("fatores: sem fator marcado com ⚠️ a nota de ruído não aparece", async () => {
    const linhas = analise.fatores.linhas.map((l) => ({ ...l, significativo: "✅ Sim" }))
    mockarApi({ "portfolio-global": { ...cheio, analise: { ...analise, fatores: { ...analise.fatores, linhas } } } })
    render(<TelaPortfolioGlobal />)
    await abrirSecao(/Risco e estratégia/)
    await screen.findByRole("table", { name: "Exposição a fatores" })
    expect(screen.queryByText(/pode ser só ruído da amostra/)).not.toBeInTheDocument()
  })

  it("risco e papéis: cartões, aviso de sem papel e cards por classe", async () => {
    mockarApi({ "portfolio-global": cheio })
    render(<TelaPortfolioGlobal />)
    await abrirSecao(/Risco e estratégia/)
    expect(await screen.findByTestId("kpi-risco-vol_anual")).toHaveTextContent("12,3%")
    expect(screen.getByTestId("kpi-papeis-sem_papel")).toHaveTextContent("1")
    expect(screen.getByTestId("kpi-papeis-renda")).toHaveTextContent("Geração de renda")
    expect(screen.queryByText("1 ativo sem papel: BBBB4.")).not.toBeInTheDocument()
    const classe = screen.getByRole("region", { name: "Papéis — Empresas B3 · 50,0% do patrimônio · 2 ativos" })
    const a = within(classe).getByRole("article", { name: "Papel de AAAA3" })
    expect(a).toHaveTextContent("1 papel")
    expect(a).toHaveTextContent("Empresas B3 · 30,00% do patrimônio")
    expect(within(a).getByText("Ver detalhes")).toBeInTheDocument()
    expect(within(a).getByText("✅ Geração de renda")).not.toBeVisible()
    expect(within(a).getByText("Paga proventos regulares.")).not.toBeVisible()

    fireEvent.click(within(a).getByText("Ver detalhes"))

    expect(within(a).getByText("payout estável")).toBeVisible()
    expect(within(a).getByText("Paga proventos regulares.")).toBeVisible()
    expect(within(a).getByText("✅ Geração de renda").getAttribute("style")).toContain("var(--cor-positivo)")
    expect(within(a).getByText("❔ Crescimento").getAttribute("style")).toContain("var(--cor-alerta)")
    expect(within(classe).getByRole("article", { name: "Papel de BBBB4" })).toHaveTextContent("nenhum papel")
  })

  it("seção sem série mostra a mensagem da API no lugar do conteúdo", async () => {
    const msg = "Esta análise não está disponível no momento."
    mockarApi({ "portfolio-global": { ...cheio, analise: {
      ...analise,
      correlacao: { ...analise.correlacao, info: msg, cartoes: [], pares: [] },
      fatores: { info: msg, linhas: [], nota: null },
      risco: { info: msg, cartoes: [] },
    } } })
    render(<TelaPortfolioGlobal />)
    await abrirSecao(/Risco e estratégia/)
    expect(await screen.findAllByText(msg)).toHaveLength(3)
    expect(screen.queryByTestId("correlacao")).not.toBeInTheDocument()
    expect(screen.queryByRole("table", { name: "Exposição a fatores" })).not.toBeInTheDocument()
    expect(screen.queryByTestId("risco")).not.toBeInTheDocument()
    expect(screen.getByTestId("kpi-papeis-sem_papel")).toBeInTheDocument()
  })

  it("sem par redundante: mostra o texto da API no lugar da tabela", async () => {
    mockarApi({ "portfolio-global": { ...cheio, analise: {
      ...analise, correlacao: { ...analise.correlacao, pares: [], sem_pares: "Nenhum par acima do limiar." } } } })
    render(<TelaPortfolioGlobal />)
    await abrirSecao(/Risco e estratégia/)
    expect(await screen.findByText("Nenhum par acima do limiar.")).toBeInTheDocument()
    expect(screen.queryByRole("table", { name: "Pares redundantes" })).not.toBeInTheDocument()
  })

  it("Black-Litterman: painel aparece depois da análise quando a API manda", async () => {
    const bl = { titulo: "Alocação Black-Litterman", intro: "intro", info: "Sem histórico suficiente.", aviso_teorico: null,
                 parametros: [], confianca: [], tabela: [], por_classe: [], nota_por_classe: null, fronteira: null,
                 como_score: null, benchmark: null }
    mockarApi({ "portfolio-global": { ...cheio, black_litterman: bl } })
    render(<TelaPortfolioGlobal />)
    await abrirSecao(/Risco e estratégia/)
    const titulo = await screen.findByRole("heading", { name: "Alocação Black-Litterman" })
    const analise = screen.getByRole("heading", { name: "Correlação, fatores e risco" })
    expect(analise.compareDocumentPosition(titulo) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(screen.getByText("Sem histórico suficiente.")).toBeInTheDocument()
  })

  it("sem Black-Litterman na resposta: o painel não aparece", async () => {
    mockarApi({ "portfolio-global": cheio })
    render(<TelaPortfolioGlobal />)
    await abrirSecao(/Risco e estratégia/)
    await screen.findByRole("heading", { name: "Correlação, fatores e risco" })
    expect(screen.queryByTestId("black-litterman")).not.toBeInTheDocument()
  })

  it("recomendações: painel depois do Black-Litterman; trocar o alvo busca a tela com alvo_motor=bl", async () => {
    // Dados sintéticos. A resposta muda com o alvo pedido na URL.
    const rec = (escolhido: "tilt" | "bl", symbol: string): RecomendacoesPg => ({
      titulo: "Recomendações do motor de movimentação", caption: null, info: null, limiares: null,
      alvo: { rotulo: "Alvo do motor", ajuda: "ajuda", escolhido,
              opcoes: [{ id: "tilt", titulo: "Tilt por sinais (padrão)" }, { id: "bl", titulo: "Black-Litterman" }] },
      resumo: [], nao_calibrado: null,
      cards: [{ symbol, acao: "manter", rotulo: "Manter", accent: "#9CA3AF", pesos: "10.00% → 10.00%", custo: "custo",
                score: null, componentes: [], macro: null, aviso_nao_calibrado: null }],
    })
    const bl = { titulo: "Alocação Black-Litterman", intro: "intro", info: null, aviso_teorico: null,
                 parametros: [], confianca: [], tabela: [], por_classe: [], nota_por_classe: null, fronteira: null,
                 como_score: null, benchmark: null }
    const urls: URL[] = []
    vi.stubGlobal("fetch", vi.fn(async (entrada: string) => {
      const url = new URL(entrada)
      urls.push(url)
      if (url.pathname.endsWith("/portfolio-global/alocacao")) return new Response(JSON.stringify(editorAlocacaoVazio))
      if (url.pathname.endsWith("/aporte")) return new Response(JSON.stringify({ detail: "sem aporte no teste" }), { status: 404 })
      const alvo = url.searchParams.get("alvo_motor") === "bl" ? "bl" : "tilt"
      const corpo = { ...cheio, black_litterman: bl, recomendacoes: rec(alvo, alvo === "bl" ? "BBBB4" : "AAAA3") }
      return new Response(JSON.stringify(corpo), { status: 200 })
    }))
    render(<TelaPortfolioGlobal />)
    await abrirSecao(/Risco e estratégia/)
    const titulo = await screen.findByRole("heading", { name: "Recomendações do motor de movimentação" })
    const tituloBl = screen.getByRole("heading", { name: "Alocação Black-Litterman" })
    expect(tituloBl.compareDocumentPosition(titulo) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(screen.getByTestId("rec-AAAA3")).toBeInTheDocument()
    const inicial = urls.find((u) => u.pathname === "/api/portfolio-global")!
    expect(inicial.searchParams.has("alvo_motor")).toBe(false)
    expect(inicial.searchParams.get("acompanhamento")).toMatch(/^[a-f0-9-]{36}$/)

    fireEvent.click(screen.getByRole("radio", { name: "Black-Litterman" }))
    expect(await screen.findByTestId("rec-BBBB4")).toBeInTheDocument()
    const telas = urls.filter((u) => u.pathname === "/api/portfolio-global")
    expect(telas.at(-1)!.searchParams.get("alvo_motor")).toBe("bl")
    expect(telas.at(-1)!.searchParams.get("acompanhamento")).not.toBe(inicial.searchParams.get("acompanhamento"))
    expect(screen.getByRole("radio", { name: "Black-Litterman" })).toBeChecked()
  })

  it("acompanha o cálculo até aparecer a carteira e mantém o botão antes do resultado", async () => {
    let concluir!: (r: Response) => void
    const pendente = new Promise<Response>(resolve => { concluir = resolve })
    vi.stubGlobal("fetch", vi.fn(async (entrada: string) => {
      const { pathname } = new URL(entrada)
      if (pathname.endsWith("/alocacao")) return Response.json(editorAlocacaoVazio)
      if (pathname.includes("/progresso/")) return Response.json({
        etapa: "Calculando correlações", decorrido: 10, duracao_estimada: 40,
      })
      if (pathname.endsWith("/portfolio-global")) return pendente
      return Response.json({}, { status: 404 })
    }))
    render(<TelaPortfolioGlobal />)
    expect(screen.getByRole("progressbar")).not.toHaveAttribute("aria-valuenow")
    await screen.findByText("Calculando correlações", {}, { timeout: 3500 })
    expect(screen.getByRole("progressbar")).toHaveAttribute("aria-valuenow", "25")
    expect(screen.getByText(/Tempo restante estimado/)).toHaveTextContent("00:30")
    concluir(Response.json(cheio))
    const alocacao = await screen.findByTestId("alocacao")
    expect(screen.queryByRole("progressbar")).toBeNull()
    const botao = screen.getByRole("button", { name: "Salvar Portfólio Global" })
    expect(botao.compareDocumentPosition(alocacao) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  })

  it("API fora do ar: mostra o erro e o botão de tentar de novo", async () => {
    mockarApi({}, { "portfolio-global": 503 })
    render(<TelaPortfolioGlobal />)
    expect(await screen.findByRole("alert")).toHaveTextContent("Não foi possível carregar")
    expect(screen.getByRole("button", { name: "Tentar de novo" })).toBeInTheDocument()
    expect(screen.getByRole("heading", { name: "🌐 Portfólio Global" })).toBeInTheDocument()
  })

  it("plano de aporte: aparece no fim, busca a rota própria e guarda o valor confirmado", async () => {
    const plano = {
      titulo: "Plano de aporte", caption: "Sem vender.", info: null, captions: [],
      campo: { rotulo: "Aporte a distribuir (R$)", ajuda: "a", passo: 500, minimo: 0, maximo: 1e12, valor: 0 },
      cards: [], alerta: null, colunas: { classe: "Classe", peso_atual: "P", alvo: "A", diferenca: "D", aportar: "Ap", peso_depois: "PD" },
      linhas: [], nota: null, avisos: [], detalhes: [],
    }
    vi.stubGlobal("fetch", vi.fn(async (entrada: string) => {
      const url = new URL(entrada)
      if (url.pathname.endsWith("/portfolio-global/alocacao")) return new Response(JSON.stringify(editorAlocacaoVazio))
      const corpo = url.pathname.endsWith("/aporte") ? { ...plano, campo: { ...plano.campo, valor: Number(url.searchParams.get("aporte")) } } : cheio
      return new Response(JSON.stringify(corpo), { status: 200 })
    }))
    render(<TelaPortfolioGlobal />)
    await abrirSecao(/Aportes/)
    const campo = await screen.findByLabelText("Aporte a distribuir (R$)")
    expect(chamadas().find((u) => u.pathname.endsWith("/aporte"))!.searchParams.get("aporte")).toBe("0")
    fireEvent.change(campo, { target: { value: "1500" } })
    fireEvent.keyDown(campo, { key: "Enter" })
    expect(await screen.findByDisplayValue("1500")).toBeInTheDocument()
    expect(chamadas().filter((u) => u.pathname.endsWith("/aporte")).at(-1)!.searchParams.get("aporte")).toBe("1500")
  })

  it("sem carteiras-modelo para ler, o plano de aporte não é buscado", async () => {
    mockarApi({ "portfolio-global": { ...base, info: "Defina a alocação-alvo.", avisos: [], detalhes: [],
                                       alocacao: { alvos: [], total: null, renda_fixa: null }, leitura: null, analise: null, black_litterman: null, recomendacoes: null } })
    render(<TelaPortfolioGlobal />)
    expect(await screen.findByText("Defina a alocação-alvo.")).toBeInTheDocument()
    expect(chamadas().some((u) => u.pathname.endsWith("/aporte"))).toBe(false)
  })
})

describe("Chat do Portfólio Global", () => {
  // Dados sintéticos: a chave e os textos não vêm de carteira real.
  const CONVERSA = "portfolio_global:0123456789abcdef01234567"
  const VERSAO = "89abcdef0123456789abcdef"
  const chatInfo = {
    titulo: "💬 Tire dúvidas sintéticas", intro: "Introdução sintética.", tem_posicoes: true, disponivel: true,
    mensagem_indisponivel: "Indisponível sintético.", sugestoes: [], placeholder: "Pergunte…", espera: "Consultando…",
    lembradas: 0, aviso_memoria: null,
  }
  const rec = (escolhido: "tilt" | "bl"): RecomendacoesPg => ({
    titulo: "Recomendações do motor de movimentação", caption: null, info: null, limiares: null,
    alvo: { rotulo: "Alvo do motor", ajuda: "ajuda", escolhido,
            opcoes: [{ id: "tilt", titulo: "Tilt por sinais (padrão)" }, { id: "bl", titulo: "Black-Litterman" }] },
    resumo: [], nao_calibrado: null, cards: [],
  })
  let posts: { caminho: string; corpo: unknown }[] = []
  let urls: URL[] = []

  function mockar(info: unknown = chatInfo, conversa: string | null = CONVERSA) {
    posts = []
    urls = []
    vi.stubGlobal("fetch", vi.fn(async (entrada: string, init?: RequestInit) => {
      const u = new URL(entrada, "http://localhost")
      urls.push(u)
      if (u.pathname === "/api/chat/token") return new Response(JSON.stringify({ cabecalho: "X-Token", token: "t" }))
      if (init?.method === "POST") {
        posts.push({ caminho: u.pathname, corpo: init.body ? JSON.parse(String(init.body)) : null })
        return new Response(JSON.stringify(u.pathname.endsWith("/limpar") ? { ok: true }
          : { resposta: "Resposta sintética.", aviso_ancoragem: null, aviso_memoria: null, lembradas: 2 }))
      }
      if (u.pathname === "/api/chat/portfolio-global") return new Response(JSON.stringify(info))
      if (u.pathname.endsWith("/portfolio-global/alocacao")) return new Response(JSON.stringify(editorAlocacaoVazio))
      if (u.pathname.endsWith("/aporte")) return new Response(JSON.stringify({ detail: "sem aporte no teste" }), { status: 404 })
      const alvo = u.searchParams.get("alvo_motor") === "bl" ? "bl" : "tilt"
      return new Response(JSON.stringify({ ...cheio, recomendacoes: rec(alvo), conversa,
                                           versao: conversa ? VERSAO : null }))
    }))
  }

  it("fecha a tela, lê a conversa devolvida e manda pergunta, conversa e alvo do motor", async () => {
    mockar()
    render(<TelaPortfolioGlobal />)
    const secao = (await screen.findByText(chatInfo.titulo)).closest("section")!
    expect(secao.getAttribute("aria-label")).toBe("Chat do Portfólio Global")
    const leitura = urls.find((u) => u.pathname === "/api/chat/portfolio-global")!
    expect(leitura.searchParams.get("conversa")).toBe(CONVERSA)
    expect(leitura.searchParams.get("versao")).toBe(VERSAO)
    expect(screen.getByRole("tab", { name: /Risco e estratégia/ })).toBeInTheDocument()

    const caixa = within(secao).getByRole("textbox", { name: "Sua pergunta" })
    fireEvent.change(caixa, { target: { value: "Por que reduzir AAAA3?" } })
    fireEvent.submit(caixa.closest("form")!)
    expect(await within(secao).findByText("Resposta sintética.")).toBeTruthy()
    expect(posts).toEqual([{ caminho: "/api/chat/portfolio-global/mensagem",
                             corpo: { pergunta: "Por que reduzir AAAA3?", conversa: CONVERSA, versao: VERSAO,
                                     alvo_motor: "tilt" } }])

    fireEvent.click(within(secao).getByRole("button", { name: /Limpar/ }))
    await waitFor(() => expect(posts).toHaveLength(2))
    expect(posts[1]).toEqual({ caminho: "/api/chat/portfolio-global/limpar", corpo: { conversa: CONVERSA } })
  })

  it("com o alvo Black-Litterman escolhido, a pergunta leva alvo_motor=bl", async () => {
    mockar()
    render(<TelaPortfolioGlobal />)
    await screen.findByText(chatInfo.titulo)
    await abrirSecao(/Risco e estratégia/)
    fireEvent.click(screen.getByRole("radio", { name: "Black-Litterman" }))
    await waitFor(() => expect(screen.getByRole("radio", { name: "Black-Litterman" })).toBeChecked())
    const secao = (await screen.findByText(chatInfo.titulo)).closest("section")!
    const caixa = within(secao).getByRole("textbox", { name: "Sua pergunta" })
    fireEvent.change(caixa, { target: { value: "E pelo BL?" } })
    fireEvent.submit(caixa.closest("form")!)
    await waitFor(() => expect(posts).toHaveLength(1))
    expect((posts[0].corpo as { alvo_motor: string }).alvo_motor).toBe("bl")
  })

  it("trocar Tilt/Black-Litterman recarrega a tela sem apagar a conversa nem o rascunho", async () => {
    mockar()
    render(<TelaPortfolioGlobal />)
    let secao = (await screen.findByText(chatInfo.titulo)).closest("section")!
    const caixa = within(secao).getByRole("textbox", { name: "Sua pergunta" })
    fireEvent.change(caixa, { target: { value: "Pergunta sintética" } })
    fireEvent.submit(caixa.closest("form")!)
    expect(await within(secao).findByText("Resposta sintética.")).toBeTruthy()
    fireEvent.change(within(secao).getByRole("textbox", { name: "Sua pergunta" }),
                     { target: { value: "Rascunho sintético" } })
    const leiturasDoChat = () => urls.filter((u) => u.pathname === "/api/chat/portfolio-global").length
    expect(leiturasDoChat()).toBe(1)

    await abrirSecao(/Risco e estratégia/)
    fireEvent.click(screen.getByRole("radio", { name: "Black-Litterman" }))
    await waitFor(() => expect(screen.getByRole("radio", { name: "Black-Litterman" })).toBeChecked())
    secao = screen.getByText(chatInfo.titulo).closest("section")!
    expect(within(secao).getByText("Resposta sintética.")).toBeTruthy()
    expect(within(secao).getByRole("textbox", { name: "Sua pergunta" })).toHaveValue("Rascunho sintético")
    expect(leiturasDoChat()).toBe(1)
  })

  it("sem provedor ou com carteira mudada, mostra a mensagem do servidor e não abre a caixa", async () => {
    mockar({ ...chatInfo, disponivel: false })
    render(<TelaPortfolioGlobal />)
    expect(await screen.findByText("Indisponível sintético.")).toBeTruthy()
    expect(screen.queryByRole("textbox", { name: "Sua pergunta" })).toBeNull()
  })

  it("sem conversa na resposta (sem patrimônio), o chat não é buscado", async () => {
    mockar(chatInfo, null)
    render(<TelaPortfolioGlobal />)
    await abrirSecao(/Risco e estratégia/)
    await screen.findByRole("heading", { name: "Recomendações do motor de movimentação" })
    expect(urls.some((u) => u.pathname.startsWith("/api/chat/"))).toBe(false)
    expect(screen.queryByText(chatInfo.titulo)).toBeNull()
  })
})

describe("TelaPortfolioGlobal com o editor da alocação-alvo", () => {
  it("mostra o editor mesmo sem alocação salva", async () => {
    mockarApi({ "portfolio-global": { ...base, info: "Defina a alocação-alvo.", avisos: [], detalhes: [],
                                      alocacao: { alvos: [], total: null, renda_fixa: null }, leitura: null, analise: null,
                                      black_litterman: null, recomendacoes: null } })
    render(<TelaPortfolioGlobal />)
    expect(await screen.findByTestId("editor-alocacao")).not.toHaveAttribute("open")
    expect(screen.queryByTestId("alocacao")).not.toBeInTheDocument()
  })

  it("salvar no editor relê a tela inteira", async () => {
    const lidas: string[] = []
    vi.stubGlobal("fetch", vi.fn(async (u: string, init?: RequestInit) => {
      const caminho = new URL(u, "http://localhost").pathname
      if (caminho === "/api/chat/token") return new Response(JSON.stringify({ cabecalho: "X-Token", token: "t" }))
      if (init?.method === "POST") return new Response(JSON.stringify({ mensagem: "Alocação-alvo salva." }))
      lidas.push(caminho)
      if (caminho === "/api/portfolio-global") return new Response(JSON.stringify(cheio))
      if (caminho === "/api/configuracoes/portfolio-global/alocacao") return new Response(JSON.stringify(editorAlocacaoVazio))
      return new Response(JSON.stringify({ detail: "rota sem corpo no teste" }), { status: 404 })
    }))
    render(<TelaPortfolioGlobal />)
    fireEvent.change(await screen.findByLabelText("Empresas B3 (%)"), { target: { value: "100" } })
    fireEvent.click(screen.getByRole("button", { name: "Salvar Portfólio Global" }))
    await waitFor(() => expect(lidas.filter((c) => c === "/api/portfolio-global")).toHaveLength(2))
    expect(await screen.findByTestId("alocacao")).toBeInTheDocument()
  })
})
