import { fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"
import { GeralApp } from "./GeralApp"
import { EVENTO_SECOES } from "./eventos"
import type { Categorias, Geral } from "./tipos"

// Dados 100% sintéticos (repositório público): seções, categorias e conversas inventadas.
function geral(extra: Partial<Geral["secoes"]> = {}): Geral {
  return {
    secoes: {
      fixas: [
        { modulo: "fixa_um", nome: "Fixa Um", rotulo: "📊 Fixa Um" },
        { modulo: "fixa_dois", nome: "Fixa Dois", rotulo: "⚙️ Fixa Dois" },
      ],
      opcionais: [
        { modulo: "opc_a", nome: "Opção A", rotulo: "💰 Opção A", descricao: "Descrição sintética A." },
        { modulo: "opc_b", nome: "Opção B", rotulo: "📈 Opção B", descricao: "Descrição sintética B." },
      ],
      conta_nova: ["Opção A", "Opção B"],
      ocultas: ["opc_b"],
      leitura_falhou: false,
      ...extra,
    },
    orcamento: {
      mes: "12/2026", erro: null,
      itens: [
        { id: "c1", nome: "Categoria Um", retirada: false, limite: 100 },
        { id: "c2", nome: "Categoria Dois", retirada: true, limite: 50 },
      ],
    },
    memoria: {
      erro: null, todas: "__todas__", total: 3,
      secoes: [{ prefixo: "pref_a", rotulo: "Seção Sintética", conversas: 3 }],
    },
  }
}

const categorias: Categorias = {
  tipo: "saida", rotulo: "Saída",
  tipos: [{ valor: "entrada", rotulo: "Entrada" }, { valor: "saida", rotulo: "Saída" }, { valor: "investimento", rotulo: "Investimento" }],
  erro: null,
  no_seletor: [{ id: "k1", nome: "Gasto Teste", minha: false }, { id: "k2", nome: "Outro Teste", minha: true }],
  retiradas: [{ id: "k3", nome: "Velha Teste", minha: false }],
  sem_banco: [],
}

interface Post { caminho: string; corpo: Record<string, unknown> }

function mockar(dados: Geral | (() => Geral) = geral(), resposta: Record<string, unknown> = { ok: true, mensagem: "Gravado sintético." }) {
  const posts: Post[] = []
  const gets: string[] = []
  vi.stubGlobal("fetch", vi.fn(async (u: string, init?: RequestInit) => {
    const url = new URL(u, "http://localhost")
    if (url.pathname === "/api/chat/token") return new Response(JSON.stringify({ cabecalho: "X-Token", token: "t" }))
    if (init?.method === "POST") {
      posts.push({ caminho: url.pathname, corpo: JSON.parse(String(init.body)) })
      return new Response(JSON.stringify(resposta))
    }
    gets.push(url.pathname + url.search)
    if (url.pathname === "/api/configuracoes/geral") {
      return new Response(JSON.stringify(typeof dados === "function" ? dados() : dados))
    }
    if (url.pathname === "/api/configuracoes/geral/categorias") return new Response(JSON.stringify(categorias))
    return new Response(JSON.stringify({ detail: "rota sem corpo no teste" }), { status: 404 })
  }))
  return { posts, gets }
}

const bloco = async (titulo: string) => {
  const botao = await screen.findByRole("button", { name: titulo })
  if (botao.getAttribute("aria-expanded") === "false") fireEvent.click(botao)
  return botao.closest("section")!
}

afterEach(() => vi.unstubAllGlobals())

describe("Configurações → Geral", () => {
  it("mostra os blocos na ordem do Streamlit e explica o que não se aplica na web", async () => {
    mockar()
    render(<GeralApp />)
    await screen.findByText(/Sempre no menu/)
    const titulos = screen.getAllByRole("button", { expanded: false })
    expect(titulos).toHaveLength(5)
    expect(screen.queryByRole("button", { name: /Tema do aplicativo/ })).toBeNull()
    for (const titulo of [
      "🧭 Seções do aplicativo", "🏷️ Categorias do Controle Financeiro",
      "🎯 Limites de orçamento", "👤 Trocar de usuário", "🧹 Limpar histórico da LLM",
    ]) expect(screen.getByRole("button", { name: titulo, expanded: false })).toBeVisible()
    expect(screen.getByText(/não há sessão a encerrar/)).not.toBeVisible()
    fireEvent.click(screen.getByRole("button", { name: "👤 Trocar de usuário" }))
    expect(screen.getAllByRole("button", { expanded: true })).toHaveLength(1)
    expect(screen.getByText(/Investimentos → Inteligência dos Ativos/)).toBeInTheDocument()
    expect(screen.getByText(/não há sessão a encerrar/)).toBeVisible()
    fireEvent.click(screen.getByRole("button", { name: "👤 Trocar de usuário" }))
    expect(screen.getByText(/não há sessão a encerrar/)).not.toBeVisible()
  })

  it("seções: resume o que muda, grava só as ocultas e avisa o menu", async () => {
    const { posts } = mockar()
    const avisado = vi.fn()
    window.addEventListener(EVENTO_SECOES, avisado)
    render(<GeralApp />)
    const secao = await bloco("🧭 Seções do aplicativo")
    await within(secao).findByText(/Sempre no menu/)
    expect(within(secao).getByText("📊 Fixa Um e ⚙️ Fixa Dois")).toBeInTheDocument()
    expect(within(secao).getByText(/Conta nova começa só com Opção A e Opção B ligados/)).toBeInTheDocument()
    const salvar = within(secao).getByRole("button", { name: "💾 Salvar seções" })
    expect(salvar).toBeDisabled()
    expect(within(secao).getByText("1 de 2 seções ligadas, além das duas fixas.")).toBeInTheDocument()

    fireEvent.click(within(secao).getByRole("checkbox", { name: /Opção A/ }))
    fireEvent.click(within(secao).getByRole("checkbox", { name: /Opção B/ }))
    expect(within(secao).getByText(/Ao salvar, saem do menu: Opção A; voltam ao menu: Opção B\./)).toBeInTheDocument()
    fireEvent.click(salvar)
    await within(secao).findByText("Gravado sintético.")
    expect(posts).toEqual([{ caminho: "/api/configuracoes/geral/secoes", corpo: { ocultas: ["opc_a"] } }])
    expect(avisado).toHaveBeenCalledTimes(1)
    window.removeEventListener(EVENTO_SECOES, avisado)
  })

  it("seções: leitura que falhou bloqueia o salvar e oferece ler de novo", async () => {
    const { gets } = mockar(geral({ leitura_falhou: true, ocultas: [] }))
    render(<GeralApp />)
    const secao = await bloco("🧭 Seções do aplicativo")
    expect(await within(secao).findByText(/Não foi possível ler a sua escolha salva/)).toBeInTheDocument()
    fireEvent.click(within(secao).getByRole("checkbox", { name: /Opção A/ }))
    expect(within(secao).getByText(/Salvar fica bloqueado até a escolha salva ser lida/)).toBeInTheDocument()
    expect(within(secao).getByRole("button", { name: "💾 Salvar seções" })).toBeDisabled()
    const antes = gets.filter((g) => g === "/api/configuracoes/geral").length
    fireEvent.click(within(secao).getByRole("button", { name: "🔄 Ler de novo" }))
    await waitFor(() => expect(gets.filter((g) => g === "/api/configuracoes/geral").length).toBe(antes + 1))
  })

  it("categorias: cria, retira e devolve pelo tipo escolhido", async () => {
    const { posts, gets } = mockar()
    render(<GeralApp />)
    const cat = await bloco("🏷️ Categorias do Controle Financeiro")
    expect(await within(cat).findByText("2 categoria(s) no seletor de Saída: Gasto Teste, Outro Teste")).toBeInTheDocument()
    expect(gets).toContain("/api/configuracoes/geral/categorias?tipo=saida")

    fireEvent.change(within(cat).getByRole("textbox", { name: "Nova categoria" }), { target: { value: "  Nova Teste " } })
    fireEvent.click(within(cat).getByRole("button", { name: "➕ Criar categoria" }))
    await waitFor(() => expect(posts.at(-1)).toEqual({ caminho: "/api/configuracoes/geral/categorias/criar", corpo: { nome: "Nova Teste", tipo: "saida" } }))

    const retirar = await within(cat).findByRole("group", { name: "Retirar do seletor" })
    fireEvent.click(within(retirar).getByRole("checkbox", { name: "Gasto Teste" }))
    fireEvent.click(within(cat).getByRole("button", { name: "➖ Retirar categoria" }))
    await waitFor(() => expect(posts.at(-1)).toEqual({ caminho: "/api/configuracoes/geral/categorias/retirar", corpo: { ids: ["k1"], tipo: "saida" } }))

    const devolver = await within(cat).findByRole("group", { name: "Retiradas de Saída (1)" })
    fireEvent.click(within(devolver).getByRole("checkbox", { name: "Velha Teste" }))
    fireEvent.click(within(cat).getByRole("button", { name: "↩️ Devolver ao seletor" }))
    await waitFor(() => expect(posts.at(-1)).toEqual({ caminho: "/api/configuracoes/geral/categorias/devolver", corpo: { ids: ["k3"] } }))

    fireEvent.change(within(cat).getByRole("combobox", { name: "Tipo" }), { target: { value: "entrada" } })
    await waitFor(() => expect(gets).toContain("/api/configuracoes/geral/categorias?tipo=entrada"))
  })

  it("categorias: não deixa retirar todas", async () => {
    mockar()
    render(<GeralApp />)
    const cat = await bloco("🏷️ Categorias do Controle Financeiro")
    const retirar = await within(cat).findByRole("group", { name: "Retirar do seletor" })
    fireEvent.click(within(retirar).getByRole("checkbox", { name: "Gasto Teste" }))
    fireEvent.click(within(retirar).getByRole("checkbox", { name: "Outro Teste" }))
    expect(within(cat).getByRole("button", { name: "➖ Retirar categoria" })).toBeDisabled()
    expect(within(cat).getByText(/Deixe ao menos uma categoria em Saída/)).toBeInTheDocument()
  })

  it("orçamento: mostra o mês, marca a retirada e grava os valores", async () => {
    const { posts } = mockar(geral(), { ok: true, gravados: 1, mensagem: "1 limite(s) gravado(s) a partir de 12/2026." })
    render(<GeralApp />)
    const orc = await bloco("🎯 Limites de orçamento")
    expect(await within(orc).findByText(/vale de 12\/2026 em diante/)).toBeInTheDocument()
    fireEvent.change(within(orc).getByRole("spinbutton", { name: "Categoria Um" }), { target: { value: "250" } })
    expect(within(orc).getByRole("spinbutton", { name: "Categoria Dois (retirada)" })).toHaveValue(50)
    fireEvent.click(within(orc).getByRole("button", { name: "Salvar limites" }))
    expect(await within(orc).findByText("1 limite(s) gravado(s) a partir de 12/2026.")).toBeInTheDocument()
    expect(posts).toEqual([{ caminho: "/api/configuracoes/geral/orcamento", corpo: { limites: { c1: 250, c2: 50 } } }])
  })

  it("orçamento: valor vazio não é enviado", async () => {
    const { posts } = mockar()
    render(<GeralApp />)
    const orc = await bloco("🎯 Limites de orçamento")
    fireEvent.change(await within(orc).findByRole("spinbutton", { name: "Categoria Um" }), { target: { value: "" } })
    fireEvent.click(within(orc).getByRole("button", { name: "Salvar limites" }))
    expect(await within(orc).findByRole("alert")).toHaveTextContent("Valor inválido em Categoria Um")
    expect(posts).toEqual([])
  })

  it("orçamento: aceita centavos e valores fora de múltiplos de 50", async () => {
    const { posts } = mockar()
    render(<GeralApp />)
    const orc = await bloco("🎯 Limites de orçamento")
    const campo = await within(orc).findByRole("spinbutton", { name: "Categoria Um" })
    fireEvent.change(campo, { target: { value: "125.5" } })
    expect(campo).toHaveAttribute("step", "any")
    expect((campo as HTMLInputElement).checkValidity()).toBe(true)
    fireEvent.click(within(orc).getByRole("button", { name: "Salvar limites" }))
    await waitFor(() => expect(posts).toEqual([{ caminho: "/api/configuracoes/geral/orcamento", corpo: { limites: { c1: 125.5, c2: 50 } } }]))
  })

  it("gravar num bloco não apaga o que foi digitado nos outros", async () => {
    let leituras = 0
    const { posts } = mockar(() => {
      leituras += 1
      const d = geral()
      // A segunda leitura traz a categoria recém-criada no orçamento.
      if (leituras > 1) d.orcamento.itens.push({ id: "c9", nome: "Categoria Nova", retirada: false, limite: 0 })
      return d
    })
    render(<GeralApp />)
    const orc = await bloco("🎯 Limites de orçamento")
    fireEvent.change(await within(orc).findByRole("spinbutton", { name: "Categoria Um" }), { target: { value: "333" } })
    const sec = await bloco("🧭 Seções do aplicativo")
    fireEvent.click(within(sec).getByRole("checkbox", { name: /Opção A/ }))

    const cat = await bloco("🏷️ Categorias do Controle Financeiro")
    fireEvent.change(await within(cat).findByRole("textbox", { name: "Nova categoria" }), { target: { value: "Categoria Nova" } })
    fireEvent.click(within(cat).getByRole("button", { name: "➕ Criar categoria" }))
    await waitFor(() => expect(posts).toHaveLength(1))

    expect(await within(orc).findByRole("spinbutton", { name: "Categoria Nova" })).toHaveValue(0)
    expect(leituras).toBe(2)
    expect(within(orc).getByRole("spinbutton", { name: "Categoria Um" })).toHaveValue(333)
    expect(within(sec).getByRole("checkbox", { name: /Opção A/ })).not.toBeChecked()
  })

  it("memória: só apaga depois da confirmação explícita", async () => {
    const { posts } = mockar(geral(), { ok: true, apagadas: 3, mensagem: "3 conversa(s) apagada(s)." })
    render(<GeralApp />)
    const mem = await bloco("🧹 Limpar histórico da LLM")
    expect(await within(mem).findByText("Serão apagadas 3 conversa(s). Não há como desfazer.")).toBeInTheDocument()
    const apagar = within(mem).getByRole("button", { name: "🗑️ Apagar histórico" })
    expect(apagar).toBeDisabled()
    fireEvent.change(within(mem).getByRole("combobox", { name: "Seção" }), { target: { value: "__todas__" } })
    fireEvent.click(within(mem).getByRole("checkbox", { name: /não voltam/ }))
    fireEvent.click(apagar)
    expect(await within(mem).findByText("3 conversa(s) apagada(s).")).toBeInTheDocument()
    expect(posts).toEqual([{ caminho: "/api/configuracoes/geral/memoria/limpar", corpo: { secao: "__todas__", confirmar: true } }])
  })

  it("falha na gravação fica na tela como erro", async () => {
    mockar(geral(), { ok: false, mensagem: "Nada foi apagado." })
    render(<GeralApp />)
    const mem = await bloco("🧹 Limpar histórico da LLM")
    fireEvent.click(await within(mem).findByRole("checkbox", { name: /não voltam/ }))
    fireEvent.click(within(mem).getByRole("button", { name: "🗑️ Apagar histórico" }))
    expect(await within(mem).findByRole("alert")).toHaveTextContent("Nada foi apagado.")
  })
})
