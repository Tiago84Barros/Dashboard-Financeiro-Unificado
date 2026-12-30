import { fireEvent, render, screen, waitFor } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"
import { editorAlocacaoSalvo, editorAlocacaoVazio } from "@/test/portfolio_global"
import { EditorAlocacao } from "./EditorAlocacao"

afterEach(() => vi.unstubAllGlobals())

interface Post { caminho: string; corpo: Record<string, unknown> }

const ED = "/api/configuracoes/portfolio-global/alocacao"

/** fetch falso: token, GET do editor (uma resposta por leitura) e POSTs gravados. */
function mockar(leituras: unknown[], resposta: { status: number; corpo: unknown } = { status: 200, corpo: { mensagem: "Alocação-alvo salva." } }) {
  const posts: Post[] = []
  let lidas = 0
  vi.stubGlobal("fetch", vi.fn(async (u: string, init?: RequestInit) => {
    const caminho = new URL(u, "http://localhost").pathname
    if (caminho === "/api/chat/token") return new Response(JSON.stringify({ cabecalho: "X-Token", token: "t" }))
    if (init?.method === "POST") {
      posts.push({ caminho, corpo: JSON.parse(String(init.body)) })
      return new Response(JSON.stringify(resposta.corpo), { status: resposta.status })
    }
    if (caminho !== ED) return new Response(JSON.stringify({ detail: "rota sem corpo no teste" }), { status: 404 })
    const corpo = leituras[Math.min(lidas, leituras.length - 1)]
    lidas += 1
    return new Response(JSON.stringify(corpo))
  }))
  return { posts, lidas: () => lidas }
}

describe("Editor de alocação-alvo", () => {
  it("sem alocação salva: bloco recolhido, com as três classes zeradas", async () => {
    mockar([editorAlocacaoVazio])
    render(<EditorAlocacao aoGravar={() => {}} />)
    expect(await screen.findByText("⚖️ Alocação-alvo por classe")).toBeInTheDocument()
    expect(screen.getByTestId("editor-alocacao")).not.toHaveAttribute("open")
    expect(screen.getByLabelText("Empresas B3 (%)")).toHaveValue(0)
    expect(screen.getByLabelText("FIIs (%)")).toHaveValue(0)
    expect(screen.getByLabelText("Empresas EUA (%)")).toHaveValue(0)
    expect(screen.getByLabelText("Renda fixa (% do patrimônio)")).toHaveValue(0)
    expect(screen.queryByText("Ajuda da renda fixa (teste).")).toBeNull()
    expect(screen.queryByText("Ajuda do total (teste).")).toBeNull()
  })

  it("com alocação salva: nasce recolhido e abre no título com os valores gravados", async () => {
    mockar([editorAlocacaoSalvo])
    render(<EditorAlocacao aoGravar={() => {}} />)
    expect(await screen.findByLabelText("Empresas B3 (%)")).toHaveValue(50)
    expect(screen.getByTestId("editor-alocacao")).not.toHaveAttribute("open")
    expect(screen.getByText("Salvar Portfólio Global")).not.toBeVisible()
    fireEvent.click(screen.getByText("⚖️ Alocação-alvo por classe"))
    expect(screen.getByText("Salvar Portfólio Global")).toBeVisible()
    expect(screen.getByLabelText("Renda fixa (% do patrimônio)")).toHaveValue(10)
    expect(screen.getByLabelText("Patrimônio total em R$ (opcional)")).toHaveValue(100000)
  })

  it("a divisão do estudo só preenche os campos; quem salva é a pessoa", async () => {
    const m = mockar([editorAlocacaoSalvo])
    render(<EditorAlocacao aoGravar={() => {}} />)
    fireEvent.click(await screen.findByText("⚖️ Alocação-alvo por classe"))
    expect(screen.getByText("Texto do estudo (teste).")).toBeVisible()
    fireEvent.click(screen.getByRole("button", { name: "Usar a divisão do estudo (teste)" }))
    expect(screen.getByLabelText("Empresas B3 (%)")).toHaveValue(30)
    expect(screen.getByLabelText("FIIs (%)")).toHaveValue(20)
    expect(screen.getByLabelText("Empresas EUA (%)")).toHaveValue(40)
    expect(screen.getByLabelText("Renda fixa (% do patrimônio)")).toHaveValue(10)
    expect(screen.getByLabelText("Patrimônio total em R$ (opcional)")).toHaveValue(100000)
    expect(m.posts).toEqual([])
  })

  it("salva os pesos em %, a renda fixa e o total; relê o editor e avisa a tela", async () => {
    const m = mockar([editorAlocacaoVazio, editorAlocacaoSalvo])
    const aoGravar = vi.fn()
    render(<EditorAlocacao aoGravar={aoGravar} />)
    fireEvent.change(await screen.findByLabelText("Empresas B3 (%)"), { target: { value: "50" } })
    fireEvent.change(screen.getByLabelText("FIIs (%)"), { target: { value: "30" } })
    fireEvent.change(screen.getByLabelText("Empresas EUA (%)"), { target: { value: "20" } })
    fireEvent.change(screen.getByLabelText("Renda fixa (% do patrimônio)"), { target: { value: "10" } })
    fireEvent.change(screen.getByLabelText("Patrimônio total em R$ (opcional)"), { target: { value: "100000" } })
    fireEvent.click(screen.getByRole("button", { name: "Salvar Portfólio Global" }))
    expect(await screen.findByRole("status")).toHaveTextContent("Alocação-alvo salva.")
    expect(m.posts).toEqual([{ caminho: `${ED}/salvar`,
                               corpo: { pesos: { b3: 50, fii: 30, us: 20 }, renda_fixa_pct: 10, total_brl: 100000 } }])
    expect(aoGravar).toHaveBeenCalledTimes(1)
    await waitFor(() => expect(m.lidas()).toBe(2))
    expect(screen.getByTestId("editor-alocacao")).not.toHaveAttribute("open")
    expect(screen.getByRole("status")).toHaveTextContent("Alocação-alvo salva.")
  })

  it("campo vazio conta como zero, como no Streamlit", async () => {
    const m = mockar([editorAlocacaoVazio])
    render(<EditorAlocacao aoGravar={() => {}} />)
    fireEvent.change(await screen.findByLabelText("Empresas B3 (%)"), { target: { value: "100" } })
    fireEvent.change(screen.getByLabelText("FIIs (%)"), { target: { value: "" } })
    fireEvent.click(screen.getByRole("button", { name: "Salvar Portfólio Global" }))
    await screen.findByRole("status")
    expect(m.posts[0].corpo).toEqual({ pesos: { b3: 100, fii: 0, us: 0 }, renda_fixa_pct: 0, total_brl: 0 })
  })

  it("valor acima do limite trava o botão", async () => {
    mockar([editorAlocacaoVazio])
    render(<EditorAlocacao aoGravar={() => {}} />)
    fireEvent.change(await screen.findByLabelText("Renda fixa (% do patrimônio)"), { target: { value: "100" } })
    expect(screen.getByRole("button", { name: "Salvar Portfólio Global" })).toBeDisabled()
    fireEvent.change(screen.getByLabelText("Renda fixa (% do patrimônio)"), { target: { value: "99" } })
    fireEvent.change(screen.getByLabelText("Empresas B3 (%)"), { target: { value: "101" } })
    expect(screen.getByRole("button", { name: "Salvar Portfólio Global" })).toBeDisabled()
  })

  it("erro da API (soma zero) aparece como alerta e não avisa a tela", async () => {
    const m = mockar([editorAlocacaoVazio], { status: 422, corpo: { detail: "Não foi possível salvar: soma dos pesos é zero." } })
    const aoGravar = vi.fn()
    render(<EditorAlocacao aoGravar={aoGravar} />)
    fireEvent.click(await screen.findByRole("button", { name: "Salvar Portfólio Global" }))
    expect(await screen.findByRole("alert")).toHaveTextContent("Não foi possível salvar: soma dos pesos é zero.")
    expect(aoGravar).not.toHaveBeenCalled()
    expect(m.lidas()).toBe(1)
  })
})
