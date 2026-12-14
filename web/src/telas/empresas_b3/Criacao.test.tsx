import { fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { AbaCriacaoB3 } from "./Criacao"
import type { CriacaoSpecB3, EstadoCriacaoB3 } from "./tipos"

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
    rotulo_botao: "Gerar portfólio B3", titulo_perfil: "Perfil de configuração", ajuda_perfil: "Ajuda do perfil.",
    rotulo_aplicar: "Aplicar perfil", nota_streamlit: "Gerar continua no Streamlit.",
  },
}

type Resposta = { ok: boolean; status?: number; corpo: unknown }
let rotas: Record<string, Resposta | ((url: string) => Resposta)>
let chamadas: string[]

beforeEach(() => {
  chamadas = []
  rotas = {
    "/api/empresas-b3/criacao/perfil": { ok: true, corpo: estadoPadrao },
    "/api/empresas-b3/criacao": { ok: true, corpo: spec },
    // Histórico da carteira-modelo (HistoricoCarteiraPadrao.test.tsx cobre o bloco): sem versão arquivada.
    "/api/configuracoes/carteira-padrao/b3/versoes": { ok: true, corpo: { titulo: "Histórico", versoes: [], textos: { versao: "", confirmar: "", botao: "" } } },
  }
  vi.stubGlobal("fetch", vi.fn(async (url: string) => {
    const u = new URL(url)
    chamadas.push(`${u.pathname}${u.search}`)
    const rota = rotas[u.pathname]
    const r = typeof rota === "function" ? rota(`${u.pathname}${u.search}`) : rota
    if (!r) return { ok: false, status: 404, json: async () => ({ detail: "não encontrado" }) }
    return { ok: r.ok, status: r.status ?? 200, json: async () => r.corpo }
  }))
})
afterEach(() => { vi.unstubAllGlobals() })

const consulta = (url: string) => Object.fromEntries(new URLSearchParams(url.split("?")[1] ?? ""))

describe("AbaCriacaoB3", () => {
  it("mostra os textos, o perfil e os controles agrupados, sem pedir o selo de novo", async () => {
    render(<AbaCriacaoB3 />)
    expect(await screen.findByRole("heading", { name: spec.titulo })).toBeInTheDocument()
    expect(screen.getByText("B3").tagName).toBe("STRONG")
    expect(screen.getByText("B3 · Brasil")).toBeInTheDocument()
    expect(screen.getByText(/Aviso de teste/)).toBeInTheDocument()
    expect(screen.getByTestId("selo-perfil")).toHaveTextContent("Em uso · Perfil Alfa")
    const um = screen.getByRole("group", { name: "Grupo Um" })
    expect(within(um).getByLabelText("Aporte")).toHaveValue(1000)
    expect(within(um).getByLabelText("Critério")).toHaveValue("Opção A")
    expect(within(screen.getByRole("group", { name: "Grupo Dois" })).getByLabelText("Diversificar")).not.toBeChecked()
    expect(screen.getByLabelText("Mostrar auditoria")).toBeChecked()
    expect(chamadas.filter((u) => u.includes("/criacao/perfil"))).toEqual([])
  })

  it("deixa o parecer da IA desligado e diz por quê", async () => {
    render(<AbaCriacaoB3 />)
    const caixa = await screen.findByLabelText("Parecer da IA")
    expect(caixa).toBeDisabled()
    expect(caixa).not.toBeChecked()
    expect(screen.getByText("Parecer da IA fica desligado na web.")).toBeInTheDocument()
  })

  it("mostra o controle dependente só com o pai ligado", async () => {
    render(<AbaCriacaoB3 />)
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
    fireEvent.change(await screen.findByLabelText("Aporte"), { target: { value: "3000" } })
    await waitFor(() => expect(screen.getByTestId("selo-perfil")).toHaveTextContent("Personalizada"))
    expect(screen.getByText("Nenhum perfil medido corresponde.")).toBeInTheDocument()
    expect(screen.getByText("custo").tagName).toBe("STRONG")
  })

  it("mostra o erro da API sem perder os controles", async () => {
    rotas["/api/empresas-b3/criacao/perfil"] = { ok: false, status: 422, corpo: { detail: "valor fora da faixa" } }
    render(<AbaCriacaoB3 />)
    fireEvent.change(await screen.findByLabelText("Aporte"), { target: { value: "99999" } })
    expect(await screen.findByRole("alert")).toHaveTextContent("valor fora da faixa")
    expect(screen.getByLabelText("Aporte")).toHaveValue(99999)
  })

  it("mostra o quadro de aprovação no grupo do critério e o botão de gerar desligado", async () => {
    render(<AbaCriacaoB3 />)
    await screen.findByRole("heading", { name: spec.titulo })
    expect(screen.getByText("econômica").tagName).toBe("STRONG")
    expect(screen.getByRole("button", { name: "Gerar portfólio B3" })).toBeDisabled()
    expect(screen.getByText("Gerar continua no Streamlit.")).toBeInTheDocument()
    expect(screen.queryByRole("button", { name: /salvar/i })).not.toBeInTheDocument()
  })

  it("mostra o vazio sem controles", async () => {
    rotas["/api/empresas-b3/criacao"] = { ok: true, corpo: { ...spec, vazio: "Sem dados de teste." } }
    render(<AbaCriacaoB3 />)
    expect(await screen.findByText("Sem dados de teste.")).toBeInTheDocument()
    expect(screen.queryByLabelText("Aporte")).not.toBeInTheDocument()
  })
})
