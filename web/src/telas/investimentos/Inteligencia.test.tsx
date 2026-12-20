import { fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { inteligenciaFixture, inteligenciaOnboardingFixture, mockarApi } from "@/test/investimentos"
import { Inteligencia } from "./Inteligencia"
import type { InteligenciaPayload } from "./tipos"

beforeEach(() => { window.location.hash = "#/investimentos?aba=inteligencia" })
afterEach(() => vi.unstubAllGlobals())

// Estratégia ainda não iniciada (sintética): o bastante para a tela de baixo aparecer.
const estrategiaSemInicio = {
  titulo: "🎯 Estratégia de Investimentos", tabela_ausente: false, rascunho: null, vigente: null, texto_ia: null,
  avisos: [], detalhes: [],
  situacao: { status: "not_started", rotulo: "Não iniciada", icone: "⚪", versao: null, concluida_em: null,
              editando_versao: null, pct: 0, rotulo_progresso: "0 de 5 respostas mínimas", contagem: null },
}

const chamadas = () => (fetch as unknown as { mock: { calls: [string][] } }).mock.calls.map(([u]) => new URL(u))

describe("Inteligencia", () => {
  it("portão fechado: mostra o cartão de configurar a estratégia com checklist e progresso", async () => {
    mockarApi({ inteligencia: inteligenciaOnboardingFixture, estrategia: estrategiaSemInicio })
    render(<Inteligencia />)
    expect(await screen.findByRole("heading", { name: "Configure sua estratégia" })).toBeInTheDocument()
    expect(chamadas()[0].pathname).toBe("/api/investimentos/inteligencia")
    expect(screen.getByText("A estratégia se configura aqui mesmo.")).toBeInTheDocument()
    // A configuração mora logo abaixo do cartão, sem trocar de página.
    const aqui = screen.getByRole("region", { name: "Estratégia de Investimentos" })
    expect(await within(aqui).findByRole("button", { name: "▶️ Iniciar configuração" })).toBeInTheDocument()
    expect(screen.queryByRole("region", { name: "Minha estratégia" })).not.toBeInTheDocument()
    expect(screen.getByText("(feito)", { exact: false }).closest("li")).toHaveTextContent("Objetivo definido")
    expect(screen.getByText("(falta)", { exact: false }).closest("li")).toHaveTextContent("Metas por classe")
    const barra = screen.getByRole("progressbar", { name: "1 de 2 passos" })
    expect(barra).toHaveAttribute("aria-valuenow", "50")
    expect(screen.getByText("1 de 2 passos")).toBeInTheDocument()
    expect(screen.queryByRole("region", { name: "Ações" })).not.toBeInTheDocument()
  })

  it("concluir a estratégia aqui avisa e relê a análise, que reavalia o portão", async () => {
    const pronta = {
      ...estrategiaSemInicio,
      rascunho: {
        id: "00000000-0000-4000-8000-000000000002", versao: 1, minimos_completos: true, faltantes: [], alertas: [],
        campos: [], classes: [], max_texto: 200, rotulo_descartar: "Descartar rascunho",
        entrevista: { llm_disponivel: false, mensagens: [], turnos: 0, max_turnos: 25, limite_atingido: false,
                      perfil: "", perfil_legenda: "Legenda sintética." },
      },
    }
    mockarApi({ inteligencia: inteligenciaOnboardingFixture, estrategia: pronta,
                token: { cabecalho: "X-Token", token: "t" },
                concluir: { ok: true, recado: { tipo: "success", texto: "Estratégia sintética concluída." } } })
    render(<Inteligencia />)
    fireEvent.click(await screen.findByRole("button", { name: "✅ Concluir estratégia" }))
    expect(await screen.findAllByText("Estratégia sintética concluída.")).not.toHaveLength(0)
    await waitFor(() => expect(
      chamadas().filter((u) => u.pathname === "/api/investimentos/inteligencia")).toHaveLength(2))
  })

  it("portão aberto: \"Minha estratégia\" só busca a estratégia quando o usuário abre", async () => {
    mockarApi({ inteligencia: inteligenciaFixture, estrategia: estrategiaSemInicio })
    render(<Inteligencia />)
    const minha = await screen.findByRole("region", { name: "Minha estratégia" })
    expect(screen.queryByRole("region", { name: "Estratégia de Investimentos" })).not.toBeInTheDocument()
    expect(chamadas().some((u) => u.pathname === "/api/configuracoes/estrategia")).toBe(false)
    const resumo = within(minha).getByText("✏️ Ver ou alterar minha estratégia")
    const detalhes = resumo.closest("details") as HTMLDetailsElement
    detalhes.open = true
    fireEvent(detalhes, new Event("toggle"))
    expect(await within(minha).findByRole("button", { name: "▶️ Iniciar configuração" })).toBeInTheDocument()
    await waitFor(() => expect(chamadas().some((u) => u.pathname === "/api/configuracoes/estrategia")).toBe(true))
  })

  it("portão aberto: concluir a edição em \"Minha estratégia\" relê a análise", async () => {
    const editando = {
      ...estrategiaSemInicio,
      rascunho: {
        id: "00000000-0000-4000-8000-000000000003", versao: 2, minimos_completos: true, faltantes: [], alertas: [],
        campos: [], classes: [], max_texto: 200, rotulo_descartar: "Descartar edição",
        entrevista: { llm_disponivel: false, mensagens: [], turnos: 0, max_turnos: 25, limite_atingido: false,
                      perfil: "", perfil_legenda: "Legenda sintética." },
      },
    }
    mockarApi({ inteligencia: inteligenciaFixture, estrategia: editando,
                token: { cabecalho: "X-Token", token: "t" },
                concluir: { ok: true, recado: { tipo: "success", texto: "Versão sintética concluída." } } })
    render(<Inteligencia />)
    const minha = await screen.findByRole("region", { name: "Minha estratégia" })
    const detalhes = within(minha).getByText("✏️ Ver ou alterar minha estratégia").closest("details") as HTMLDetailsElement
    detalhes.open = true
    fireEvent(detalhes, new Event("toggle"))
    fireEvent.click(await within(minha).findByRole("button", { name: "✅ Concluir estratégia" }))
    await waitFor(() => expect(
      chamadas().filter((u) => u.pathname === "/api/investimentos/inteligencia")).toHaveLength(2))
  })

  it("página resumida: cenário, grupos em lista e ativos com os cartões e o técnico recolhido", async () => {
    mockarApi({ inteligencia: inteligenciaFixture })
    render(<Inteligencia />)
    expect(await screen.findByText("Cenário de agora")).toBeInTheDocument()
    expect(screen.getByText("▼ caindo")).toBeInTheDocument()
    expect(screen.getByText("sem dado")).toBeInTheDocument()

    const rf = screen.getByRole("region", { name: "Renda fixa" })
    expect(within(rf).getByText("TIPCA2029")).toBeInTheDocument()
    expect(within(rf).getByText("meta da renda fixa: 20,0%")).toBeInTheDocument()
    expect(within(rf).getByText("100% do grupo")).toBeInTheDocument()

    const ativo = screen.getByTestId("ativo-AAAA3")
    expect(within(ativo).getByText("AAAA3 · Empresa A — Manter")).toBeInTheDocument()
    expect(within(ativo).getByText("+10,0 p.p.")).toBeInTheDocument()
    expect(within(ativo).getByText("A empresa segue dentro do esperado.")).toBeInTheDocument()
    expect(within(ativo).getByText("A favor:")).toBeInTheDocument()
    expect(within(ativo).getByText("Ver a análise técnica completa")).toBeInTheDocument()
    expect(within(ativo).getByText("Peso acima do alvo")).toBeInTheDocument()
    expect(within(ativo).getByText("Margem estável")).toBeInTheDocument()
  })

  it("portão aberto: o confronto com o Portfólio Global vem depois dos grupos", async () => {
    mockarApi({ inteligencia: inteligenciaFixture })
    render(<Inteligencia />)
    const conf = await screen.findByRole("region", { name: "🌐 Sua carteira × Portfólio Global" })
    const acoes = screen.getByRole("region", { name: "Ações" })
    expect(acoes.compareDocumentPosition(conf) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  })

  it("portão aberto: a visão geral vem recolhida logo depois do confronto, como no Streamlit", async () => {
    mockarApi({ inteligencia: inteligenciaFixture })
    render(<Inteligencia />)
    const conf = await screen.findByRole("region", { name: "🌐 Sua carteira × Portfólio Global" })
    const visao = screen.getByText("📊 Visão geral da carteira").closest("details")!
    expect(visao.open).toBe(false)
    expect(conf.compareDocumentPosition(visao) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  })

  it("portão aberto: a análise detalhada vem recolhida depois da visão geral, como no Streamlit", async () => {
    mockarApi({ inteligencia: inteligenciaFixture })
    render(<Inteligencia />)
    const visao = (await screen.findByText("📊 Visão geral da carteira")).closest("details")!
    const det = screen.getByText("🔎 Análise detalhada (13 etapas e Portfolio Fit)").closest("details")!
    expect(det.open).toBe(false)
    expect(visao.compareDocumentPosition(det) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  })

  it("régua da métrica põe o ativo, os pares e o típico na posição da API", async () => {
    mockarApi({ inteligencia: inteligenciaFixture })
    render(<Inteligencia />)
    const ponto = await screen.findByTestId("ponto-ativo")
    expect(ponto).toHaveStyle({ left: "40%" })
    expect(ponto).toHaveAttribute("title", "AAAA3: 10,0")
    expect(screen.getByTestId("ponto-par")).toHaveStyle({ left: "60%" })
    expect(screen.getByTitle("Típico dos pares")).toHaveStyle({ left: "50%" })
    expect(screen.getByText("10,0", { selector: "b" }).closest("[title]")).toHaveAttribute("title", "Na média")
  })

  it("só vira link o endereço http(s); o resto fica como texto", async () => {
    mockarApi({ inteligencia: inteligenciaFixture })
    render(<Inteligencia />)
    const link = await screen.findByRole("link", { name: "Manchete com link" })
    expect(link).toHaveAttribute("href", "https://exemplo.test/a")
    expect(link).toHaveAttribute("rel", "noopener noreferrer")
    expect(screen.queryByRole("link", { name: "Manchete sem link seguro" })).not.toBeInTheDocument()
    expect(screen.getByText("Manchete sem link seguro").tagName).toBe("SPAN")
  })

  it("sem ativos: mostra só o recado da API, mais avisos e detalhe técnico", async () => {
    const p: InteligenciaPayload = { ...inteligenciaFixture, resumida: null, detalhada: null, info: "Você ainda não tem ativos na carteira.",
                                     avisos: ["Notícias indisponíveis no momento."], detalhes: ["Premissa: estratégia versão 1"] }
    mockarApi({ inteligencia: p })
    render(<Inteligencia />)
    expect((await screen.findByText(/Você ainda não tem ativos na carteira\./)).closest("[role=status]")).not.toBeNull()
    expect(screen.getByText(/Dados que faltaram nesta análise \(1\)/)).toBeInTheDocument()
    expect(screen.getByRole("list", { name: "Avisos", hidden: true })).toHaveTextContent("Notícias indisponíveis no momento.")
    expect(screen.getByText("Detalhe técnico")).toBeInTheDocument()
    expect(screen.queryByText("Cenário de agora")).not.toBeInTheDocument()
  })

  it("falha da API (503) mostra o erro com nova tentativa", async () => {
    mockarApi({}, { inteligencia: 503 })
    render(<Inteligencia />)
    expect(await screen.findByRole("alert")).toHaveTextContent("Carteira indisponível.")
    expect(screen.getByRole("button", { name: "Tentar de novo" })).toBeInTheDocument()
  })
})
