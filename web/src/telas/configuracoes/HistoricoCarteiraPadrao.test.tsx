import { fireEvent, render, screen, waitFor } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"
import type { HistoricoCarteiraPayload } from "./carteiraPadraoApi"
import { HistoricoCarteiraPadrao } from "./HistoricoCarteiraPadrao"

afterEach(() => vi.unstubAllGlobals())

const V1 = "22222222-2222-4222-8222-222222222222"
const V2 = "33333333-3333-4333-8333-333333333333"
const V3 = "44444444-4444-4444-8444-444444444444"
const TEXTOS = {
  versao: "Versão arquivada",
  confirmar: "Confirmo que desejo substituir a versão ativa por esta versão arquivada.",
  botao: "Restaurar versão selecionada",
}

const lista = (ids: string[], portao = false): HistoricoCarteiraPayload => ({
  titulo: "🕘 Histórico e restauração (teste)",
  versoes: ids.map((id, i) => ({
    id, rotulo: `0${i + 1}/11/2026 10:30 · 8 ativos`,
    portao: portao ? { titulo: `Portão da versão ${i + 1}`, aberto: false, nota: null, legenda: null,
                       linhas: [{ tipo: "info", texto: `Motivo da versão ${i + 1}` }] } : null,
  })),
  textos: TEXTOS,
})

interface Post { caminho: string; corpo: Record<string, unknown> }

/** fetch falso: token, GET da lista (uma resposta por leitura) e POSTs gravados. */
function mockar(classe: string, leituras: unknown[], resposta = { status: 200, corpo: { id: V1, mensagem: "Versão restaurada e verificada transacionalmente." } as unknown }) {
  const posts: Post[] = []
  let lidas = 0
  vi.stubGlobal("fetch", vi.fn(async (u: string, init?: RequestInit) => {
    const caminho = new URL(u, "http://localhost").pathname
    if (caminho === "/api/chat/token") return new Response(JSON.stringify({ cabecalho: "X-Token", token: "t" }))
    if (init?.method === "POST") {
      posts.push({ caminho, corpo: JSON.parse(String(init.body)) })
      return new Response(JSON.stringify(resposta.corpo), { status: resposta.status })
    }
    if (caminho !== `/api/configuracoes/carteira-padrao/${classe}/versoes`) {
      return new Response(JSON.stringify({ detail: "rota sem corpo no teste" }), { status: 404 })
    }
    const corpo = leituras[Math.min(lidas, leituras.length - 1)]
    lidas += 1
    return new Response(JSON.stringify(corpo))
  }))
  return { posts, lidas: () => lidas }
}

describe("Histórico e restauração da carteira-modelo", () => {
  it("sem versão arquivada: não mostra o bloco, como no Streamlit", async () => {
    const m = mockar("b3", [lista([])])
    render(<HistoricoCarteiraPadrao classe="b3" />)
    await waitFor(() => expect(m.lidas()).toBe(1))
    expect(screen.queryByTestId("historico-b3")).not.toBeInTheDocument()
    expect(screen.queryByText("🕘 Histórico e restauração (teste)")).not.toBeInTheDocument()
  })

  it("lista os rótulos da API; o botão só libera depois da confirmação", async () => {
    mockar("us", [lista([V1, V2])])
    render(<HistoricoCarteiraPadrao classe="us" />)
    expect(await screen.findByText("🕘 Histórico e restauração (teste)")).toBeInTheDocument()
    expect(screen.getByTestId("historico-us")).not.toHaveAttribute("open")
    const select = screen.getByLabelText("Versão arquivada")
    expect(select).toHaveValue(V1)
    expect(screen.getAllByRole("option").map((o) => o.textContent))
      .toEqual(["01/11/2026 10:30 · 8 ativos", "02/11/2026 10:30 · 8 ativos"])
    const botao = screen.getByRole("button", { name: TEXTOS.botao })
    expect(botao).toBeDisabled()
    fireEvent.click(screen.getByLabelText(TEXTOS.confirmar))
    expect(botao).toBeEnabled()
  })

  it("FII: mostra o portão gravado na versão escolhida", async () => {
    mockar("fii", [lista([V1, V2], true)])
    render(<HistoricoCarteiraPadrao classe="fii" />)
    expect(await screen.findByText("Portão da versão 1")).toBeInTheDocument()
    fireEvent.change(screen.getByLabelText("Versão arquivada"), { target: { value: V2 } })
    expect(screen.getByText("Portão da versão 2")).toBeInTheDocument()
    expect(screen.getByText("Motivo da versão 2")).toBeInTheDocument()
    expect(screen.queryByText("Portão da versão 1")).not.toBeInTheDocument()
  })

  it("restaura a versão escolhida com a confirmação no corpo, relê a lista e avisa a tela", async () => {
    const m = mockar("b3", [lista([V1, V2]), lista([V3, V1])])
    const aoRestaurar = vi.fn()
    render(<HistoricoCarteiraPadrao classe="b3" aoRestaurar={aoRestaurar} />)
    fireEvent.change(await screen.findByLabelText("Versão arquivada"), { target: { value: V2 } })
    fireEvent.click(screen.getByLabelText(TEXTOS.confirmar))
    fireEvent.click(screen.getByRole("button", { name: TEXTOS.botao }))
    expect(await screen.findByRole("status")).toHaveTextContent("Versão restaurada e verificada transacionalmente.")
    expect(m.posts).toEqual([{ caminho: "/api/configuracoes/carteira-padrao/b3/restaurar",
                               corpo: { model_id: V2, confirmar: true } }])
    expect(aoRestaurar).toHaveBeenCalledTimes(1)
    await waitFor(() => expect(m.lidas()).toBe(2))
    // A lista nova volta a pedir a confirmação.
    await waitFor(() => expect(screen.getByLabelText("Versão arquivada")).toHaveValue(V3))
    expect(screen.getByLabelText(TEXTOS.confirmar)).not.toBeChecked()
    expect(screen.getByRole("button", { name: TEXTOS.botao })).toBeDisabled()
  })

  it("recusa da API: mostra o texto do servidor e não relê", async () => {
    const m = mockar("us", [lista([V1])], { status: 422, corpo: { detail: "Restauração bloqueada." } })
    render(<HistoricoCarteiraPadrao classe="us" />)
    fireEvent.click(await screen.findByLabelText(TEXTOS.confirmar))
    fireEvent.click(screen.getByRole("button", { name: TEXTOS.botao }))
    expect(await screen.findByRole("alert")).toHaveTextContent("Restauração bloqueada.")
    expect(m.lidas()).toBe(1)
    expect(screen.getByLabelText(TEXTOS.confirmar)).toBeChecked()
  })
})
