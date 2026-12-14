import { fireEvent, render, screen, waitFor } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"
import { editorPosicaoAnteriorFixture, editorPrecoMedioFixture, histInvFixture } from "@/test/investimentos"
import { EditorPosicaoAnterior } from "./EditorPosicaoAnterior"
import { EditorPrecoMedio } from "./EditorPrecoMedio"
import type { PosicaoAnterior } from "./tipos"

afterEach(() => vi.unstubAllGlobals())

interface Post { caminho: string; corpo: Record<string, unknown> }

/** fetch falso: token, GETs pelo caminho e POSTs gravados (com resposta ou erro por caminho). */
function mockar(gets: Record<string, unknown>, respostas: Record<string, { status: number; corpo: unknown }> = {}) {
  const posts: Post[] = []
  const lidos: string[] = []
  vi.stubGlobal("fetch", vi.fn(async (u: string, init?: RequestInit) => {
    const caminho = new URL(u, "http://localhost").pathname
    if (caminho === "/api/chat/token") return new Response(JSON.stringify({ cabecalho: "X-Token", token: "t" }))
    if (init?.method === "POST") {
      posts.push({ caminho, corpo: JSON.parse(String(init.body)) })
      const r = respostas[caminho] ?? { status: 200, corpo: { mensagem: "gravado (teste)" } }
      return new Response(JSON.stringify(r.corpo), { status: r.status })
    }
    lidos.push(caminho)
    if (caminho in gets) return new Response(JSON.stringify(gets[caminho]))
    return new Response(JSON.stringify({ detail: "rota sem corpo no teste" }), { status: 404 })
  }))
  return { posts, lidos }
}

const PM = "/api/configuracoes/investimentos/preco-medio"
const PA = "/api/configuracoes/investimentos/posicao-anterior"

describe("Editor de preço médio", () => {
  it("abre no primeiro ativo, com a fonte atual e a lista do que foi declarado", async () => {
    mockar({ [PM]: editorPrecoMedioFixture })
    render(<EditorPrecoMedio />)
    expect(await screen.findByText(/Preço médio informado por você · 1 ativo/)).toBeInTheDocument()
    expect(screen.getByLabelText("Ativo")).toHaveValue("AAAA3")
    expect(screen.getByLabelText("Preço médio (R$)")).toHaveValue(12.5)
    expect(screen.getByText(/usa as notas de negociação importadas como fonte/)).toHaveTextContent("R$ 12,50")
    expect(screen.queryByRole("button", { name: "Apagar declaração" })).toBeNull()
    expect(screen.getByRole("list", { name: "Preços médios declarados" })).toHaveTextContent("BBBB4 — R$ 20,00 · nota sintética")
  })

  it("salva o valor digitado com a nota e relê o editor", async () => {
    const { posts, lidos } = mockar({ [PM]: editorPrecoMedioFixture })
    render(<EditorPrecoMedio />)
    const campo = await screen.findByLabelText("Preço médio (R$)")
    fireEvent.change(campo, { target: { value: "15.75" } })
    fireEvent.change(screen.getByLabelText("De onde veio esse número (opcional)"), { target: { value: "notas antigas" } })
    fireEvent.click(screen.getByRole("button", { name: "Salvar preço médio" }))
    expect(await screen.findByText("gravado (teste)")).toBeInTheDocument()
    expect(posts).toEqual([{ caminho: `${PM}/salvar`, corpo: { ticker: "AAAA3", preco_medio: 15.75, nota: "notas antigas" } }])
    await waitFor(() => expect(lidos.filter((c) => c === PM)).toHaveLength(2))
    expect(screen.getByRole("button", { name: /Recarregar a tela/ })).toBeInTheDocument()
  })

  it("campo vazio não deixa salvar", async () => {
    mockar({ [PM]: editorPrecoMedioFixture })
    render(<EditorPrecoMedio />)
    fireEvent.change(await screen.findByLabelText("Preço médio (R$)"), { target: { value: "" } })
    expect(screen.getByRole("button", { name: "Salvar preço médio" })).toBeDisabled()
  })

  it("apagar só libera depois da confirmação e manda confirmar: true", async () => {
    const { posts } = mockar({ [PM]: editorPrecoMedioFixture })
    render(<EditorPrecoMedio />)
    fireEvent.change(await screen.findByLabelText("Ativo"), { target: { value: "BBBB4" } })
    expect(screen.getByLabelText("Preço médio (R$)")).toHaveValue(20)
    expect(screen.getByLabelText("De onde veio esse número (opcional)")).toHaveValue("nota sintética")
    const apagar = screen.getByRole("button", { name: "Apagar declaração" })
    expect(apagar).toBeDisabled()
    fireEvent.click(screen.getByLabelText("Confirmo: apagar a declaração de BBBB4"))
    fireEvent.click(apagar)
    await screen.findByText("gravado (teste)")
    expect(posts).toEqual([{ caminho: `${PM}/apagar`, corpo: { ticker: "BBBB4", confirmar: true } }])
  })

  it("depois de apagar, o campo mostra o preço da fonte e não o valor apagado", async () => {
    let n = 0
    const depois = {
      ...editorPrecoMedioFixture,
      ativos: [editorPrecoMedioFixture.ativos[0], { ticker: "BBBB4", preco_medio: 18, fonte: "o extrato", declarado: null }],
      declarados: [],
    }
    vi.stubGlobal("fetch", vi.fn(async (u: string, init?: RequestInit) => {
      const caminho = new URL(u, "http://localhost").pathname
      if (caminho === "/api/chat/token") return new Response(JSON.stringify({ cabecalho: "X-Token", token: "t" }))
      if (init?.method === "POST") return new Response(JSON.stringify({ mensagem: "BBBB4: declaração apagada." }))
      n += 1
      return new Response(JSON.stringify(n === 1 ? editorPrecoMedioFixture : depois))
    }))
    render(<EditorPrecoMedio />)
    fireEvent.change(await screen.findByLabelText("Ativo"), { target: { value: "BBBB4" } })
    fireEvent.click(screen.getByLabelText("Confirmo: apagar a declaração de BBBB4"))
    fireEvent.click(screen.getByRole("button", { name: "Apagar declaração" }))
    await waitFor(() => expect(screen.getByLabelText("Preço médio (R$)")).toHaveValue(18))
    expect(screen.getByLabelText("Ativo")).toHaveValue("BBBB4")
    expect(screen.getByLabelText("De onde veio esse número (opcional)")).toHaveValue("")
    expect(screen.queryByRole("button", { name: "Apagar declaração" })).toBeNull()
  })

  it("erro da API aparece como alerta, sem o botão de recarregar", async () => {
    mockar({ [PM]: editorPrecoMedioFixture }, { [`${PM}/salvar`]: { status: 422, corpo: { detail: "Preço médio inválido." } } })
    render(<EditorPrecoMedio />)
    fireEvent.click(await screen.findByRole("button", { name: "Salvar preço médio" }))
    expect(await screen.findByRole("alert")).toHaveTextContent("Preço médio inválido.")
    expect(screen.queryByRole("button", { name: /Recarregar a tela/ })).toBeNull()
  })
})

function Bloco({ p, children }: { p: PosicaoAnterior; children?: React.ReactNode }) {
  return <section aria-label="bloco"><h3>{p.titulo}</h3>{children}</section>
}

describe("Editor da posição anterior", () => {
  const inicial = histInvFixture.evolucao.posicao_anterior!

  it("sugere a quantidade vendida sem custo e salva quantidade, custo e nota", async () => {
    const { posts } = mockar({ [PA]: editorPosicaoAnteriorFixture })
    render(<EditorPosicaoAnterior inicial={inicial} Bloco={Bloco} />)
    expect(screen.getByRole("heading", { name: inicial.titulo })).toBeInTheDocument()
    expect(await screen.findByLabelText("Quantidade")).toHaveValue(100)
    expect(screen.getByLabelText("Custo total (R$)")).toHaveValue(null)
    expect(screen.getByRole("button", { name: "Salvar posição" })).toBeDisabled()
    fireEvent.change(screen.getByLabelText("Custo total (R$)"), { target: { value: "4500" } })
    fireEvent.change(screen.getByLabelText("De onde veio esse número (opcional)"), { target: { value: "IR 2019" } })
    fireEvent.click(screen.getByRole("button", { name: "Salvar posição" }))
    await screen.findByText("gravado (teste)")
    expect(posts).toEqual([{ caminho: `${PA}/salvar`, corpo: { ticker: "AAAA3", quantidade: 100, custo_total: 4500, nota: "IR 2019" } }])
  })

  it("ativo declarado traz os valores gravados e o apagar com confirmação", async () => {
    const { posts } = mockar({ [PA]: editorPosicaoAnteriorFixture })
    render(<EditorPosicaoAnterior inicial={inicial} Bloco={Bloco} />)
    fireEvent.change(await screen.findByLabelText("Ativo"), { target: { value: "BBBB4" } })
    expect(screen.getByLabelText("Quantidade")).toHaveValue(200)
    expect(screen.getByLabelText("Custo total (R$)")).toHaveValue(3000)
    fireEvent.click(screen.getByLabelText("Confirmo: apagar a declaração de BBBB4"))
    fireEvent.click(screen.getByRole("button", { name: "Apagar declaração" }))
    await screen.findByText("gravado (teste)")
    expect(posts).toEqual([{ caminho: `${PA}/apagar`, corpo: { ticker: "BBBB4", confirmar: true } }])
  })

  it("depois de apagar, ativo ainda pendente volta à sugestão, sem o custo apagado", async () => {
    let n = 0
    const depois = {
      ...editorPosicaoAnteriorFixture,
      ativos: [editorPosicaoAnteriorFixture.ativos[0], { ticker: "BBBB4", quantidade_sugerida: 50, declarado: null }],
    }
    vi.stubGlobal("fetch", vi.fn(async (u: string, init?: RequestInit) => {
      const caminho = new URL(u, "http://localhost").pathname
      if (caminho === "/api/chat/token") return new Response(JSON.stringify({ cabecalho: "X-Token", token: "t" }))
      if (init?.method === "POST") return new Response(JSON.stringify({ mensagem: "BBBB4: declaração apagada." }))
      n += 1
      return new Response(JSON.stringify(n === 1 ? editorPosicaoAnteriorFixture : depois))
    }))
    render(<EditorPosicaoAnterior inicial={inicial} Bloco={Bloco} />)
    fireEvent.change(await screen.findByLabelText("Ativo"), { target: { value: "BBBB4" } })
    fireEvent.click(screen.getByLabelText("Confirmo: apagar a declaração de BBBB4"))
    fireEvent.click(screen.getByRole("button", { name: "Apagar declaração" }))
    await waitFor(() => expect(screen.getByLabelText("Quantidade")).toHaveValue(50))
    expect(screen.getByLabelText("Ativo")).toHaveValue("BBBB4")
    expect(screen.getByLabelText("Custo total (R$)")).toHaveValue(null)
    expect(screen.getByRole("button", { name: "Salvar posição" })).toBeDisabled()
  })

  it("sem bloco depois de apagar, o recado continua na tela", async () => {
    let n = 0
    vi.stubGlobal("fetch", vi.fn(async (u: string, init?: RequestInit) => {
      const caminho = new URL(u, "http://localhost").pathname
      if (caminho === "/api/chat/token") return new Response(JSON.stringify({ cabecalho: "X-Token", token: "t" }))
      if (init?.method === "POST") return new Response(JSON.stringify({ mensagem: "BBBB4: declaração apagada." }))
      n += 1
      return new Response(JSON.stringify(n === 1 ? editorPosicaoAnteriorFixture : { bloco: null, ativos: [] }))
    }))
    render(<EditorPosicaoAnterior inicial={inicial} Bloco={Bloco} />)
    fireEvent.change(await screen.findByLabelText("Ativo"), { target: { value: "BBBB4" } })
    fireEvent.click(screen.getByLabelText("Confirmo: apagar a declaração de BBBB4"))
    fireEvent.click(screen.getByRole("button", { name: "Apagar declaração" }))
    // O recado nasce dentro do bloco e é redesenhado fora dele quando o bloco some.
    await screen.findByText("BBBB4: declaração apagada.")
    await waitFor(() => expect(screen.queryByRole("heading", { name: inicial.titulo })).toBeNull())
    expect(screen.getByText("BBBB4: declaração apagada.")).toBeInTheDocument()
  })

  it("falha ao ler o editor mostra o erro dentro do bloco, com nova tentativa", async () => {
    mockar({})
    render(<EditorPosicaoAnterior inicial={inicial} Bloco={Bloco} />)
    expect(await screen.findByRole("alert")).toHaveTextContent("Não foi possível carregar o editor")
    expect(screen.getByRole("heading", { name: inicial.titulo })).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Tentar de novo" })).toBeInTheDocument()
  })
})
