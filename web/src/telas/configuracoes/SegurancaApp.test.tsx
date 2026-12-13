import { fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"
import { SegurancaApp } from "./SegurancaApp"
import type { Seguranca } from "./tipos"

// Dados 100% sintéticos (repositório público): usuários e e-mails inventados em exemplo.test.
const DONO = "44444444-4444-4444-4444-444444444444"
const OUTRO = "55555555-5555-5555-5555-555555555555"

function seguranca(extra: Partial<Seguranca> = {}): Seguranca {
  return {
    protecao: { senha_configurada: true },
    admin: true,
    usuarios: {
      permitido: true, motivo: null, erro: null, avisos: [], ativos: 2,
      linhas: [
        { id: DONO, banco: "principal", nome: "Dono Teste", email: "dono@exemplo.test", cadastro: "01/12/2026",
          situacao: "Ativo", perfil: "Administrador", banco_nome: "Banco principal" },
        { id: OUTRO, banco: "novos", nome: "Pessoa Teste", email: "pessoa@exemplo.test", cadastro: "02/12/2026",
          situacao: "Ativo", perfil: "Usuário", banco_nome: "Banco de novos usuários" },
      ],
    },
    logados: { disponivel: false, motivo: "Contagem sintética indisponível na web." },
    exclusao: {
      permitido: true, motivo: null,
      candidatos: [{ id: OUTRO, banco: "novos", nome: "Pessoa Teste", email: "pessoa@exemplo.test", banco_nome: "Banco de novos usuários" }],
    },
    ...extra,
  }
}

interface Post { caminho: string; corpo: Record<string, unknown> }

function mockar(dados: Seguranca | (() => Seguranca) = seguranca(), resposta: Record<string, unknown> = { ok: true, mensagem: "Feito sintético." }) {
  const posts: Post[] = []
  let leituras = 0
  vi.stubGlobal("fetch", vi.fn(async (u: string, init?: RequestInit) => {
    const url = new URL(u, "http://localhost")
    if (url.pathname === "/api/chat/token") return new Response(JSON.stringify({ cabecalho: "X-Token", token: "t" }))
    if (init?.method === "POST") {
      posts.push({ caminho: url.pathname, corpo: JSON.parse(String(init.body)) })
      return new Response(JSON.stringify(resposta))
    }
    if (url.pathname === "/api/configuracoes/seguranca") {
      leituras += 1
      return new Response(JSON.stringify(typeof dados === "function" ? dados() : dados))
    }
    return new Response(JSON.stringify({ detail: "rota sem corpo no teste" }), { status: 404 })
  }))
  return { posts, leituras: () => leituras }
}

const bloco = async (titulo: string) => (await screen.findByRole("heading", { name: titulo })).closest("section")!

afterEach(() => vi.unstubAllGlobals())

describe("Configurações → Segurança", () => {
  it("mostra os blocos na ordem do Streamlit e explica o que não se aplica na web", async () => {
    mockar()
    render(<SegurancaApp />)
    await screen.findByText("Senha de acesso configurada")
    expect(screen.getAllByRole("heading", { level: 3 }).map((h) => h.textContent)).toEqual([
      "Minha conta", "Proteção e sessão", "Credencial do aplicativo", "Usuários cadastrados",
      "Usuários logados agora", "Excluir conta",
    ])
    expect(screen.getByText(/não há sessão para encerrar aqui/)).toBeInTheDocument()
    expect(screen.getByText("Contagem sintética indisponível na web.")).toBeInTheDocument()
  })

  it("sem APP_PASSWORD avisa o modo dev", async () => {
    mockar(seguranca({ protecao: { senha_configurada: false } }))
    render(<SegurancaApp />)
    expect(await screen.findByText("Sem senha (modo dev)")).toBeInTheDocument()
  })

  it("troca a senha com os três campos e limpa o formulário depois", async () => {
    const { posts } = mockar(seguranca(), { ok: true, mensagem: "Senha alterada sintética." })
    render(<SegurancaApp />)
    const conta = await bloco("Minha conta")
    const botao = within(conta).getByRole("button", { name: "Alterar minha senha" })
    expect(botao).toBeDisabled()
    fireEvent.change(within(conta).getByLabelText("Senha atual"), { target: { value: "velha123" } })
    fireEvent.change(within(conta).getByLabelText("Nova senha (8 caracteres)"), { target: { value: "nova1234" } })
    fireEvent.change(within(conta).getByLabelText("Confirme a nova senha"), { target: { value: "nova1234" } })
    fireEvent.click(botao)
    expect(await within(conta).findByRole("status")).toHaveTextContent("Senha alterada sintética.")
    expect(posts).toEqual([{ caminho: "/api/configuracoes/seguranca/senha", corpo: { atual: "velha123", nova: "nova1234", confirmacao: "nova1234" } }])
    expect(within(conta).getByLabelText("Senha atual")).toHaveValue("")
    expect(within(conta).getByLabelText("Nova senha (8 caracteres)")).toHaveAttribute("maxLength", "8")
  })

  it("recusa da API vira alerta no bloco da conta", async () => {
    mockar(seguranca(), { ok: false, mensagem: "As senhas não coincidem." })
    render(<SegurancaApp />)
    const conta = await bloco("Minha conta")
    fireEvent.change(within(conta).getByLabelText("Senha atual"), { target: { value: "a" } })
    fireEvent.change(within(conta).getByLabelText("Nova senha (8 caracteres)"), { target: { value: "b" } })
    fireEvent.click(within(conta).getByRole("button", { name: "Alterar minha senha" }))
    expect(await within(conta).findByRole("alert")).toHaveTextContent("As senhas não coincidem.")
  })

  it("gera o SHA-256 no próprio navegador, sem chamar a API", async () => {
    const { posts } = mockar()
    render(<SegurancaApp />)
    const cred = await bloco("Credencial do aplicativo")
    fireEvent.change(within(cred).getByLabelText(/Senha para gerar o hash/), { target: { value: "abc" } })
    // SHA-256("abc"), vetor de teste do padrão FIPS 180-2.
    expect(await within(cred).findByLabelText("Hash SHA-256")).toHaveTextContent(
      "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")
    expect(posts).toEqual([])
    fireEvent.change(within(cred).getByLabelText(/Senha para gerar o hash/), { target: { value: "" } })
    await waitFor(() => expect(within(cred).queryByLabelText("Hash SHA-256")).toBeNull())
  })

  it("sem Web Crypto explica em vez de falhar calado", async () => {
    mockar()
    vi.stubGlobal("crypto", {})
    render(<SegurancaApp />)
    const cred = await bloco("Credencial do aplicativo")
    expect(within(cred).getByRole("alert")).toHaveTextContent("Abra a web pelo endereço local")
    expect(within(cred).queryByLabelText(/Senha para gerar o hash/)).toBeNull()
  })

  it("lista os usuários com perfil e banco para o administrador", async () => {
    mockar()
    render(<SegurancaApp />)
    const usu = await bloco("Usuários cadastrados")
    const tabela = within(usu).getByRole("table")
    expect(within(tabela).getByText("dono@exemplo.test")).toBeInTheDocument()
    expect(within(tabela).getByText("Banco de novos usuários")).toBeInTheDocument()
    expect(within(usu).getByText(/2 ativo\(s\) de 2 perfil\(is\)/)).toBeInTheDocument()
  })

  it("quem não é administrador vê o motivo, nunca a lista nem a exclusão", async () => {
    mockar(seguranca({
      admin: false,
      usuarios: { permitido: false, motivo: "Só o administrador vê a lista.", erro: null, avisos: [], linhas: [], ativos: 0 },
      exclusao: { permitido: false, motivo: "Excluir uma conta é ação de quem administra o aplicativo.", candidatos: [] },
    }))
    render(<SegurancaApp />)
    expect(await screen.findByText("Só o administrador vê a lista.")).toBeInTheDocument()
    expect(screen.getByText("Excluir uma conta é ação de quem administra o aplicativo.")).toBeInTheDocument()
    expect(screen.queryByRole("table")).toBeNull()
    expect(screen.queryByRole("combobox")).toBeNull()
  })

  it("falha da lista é nomeada e bloqueia a exclusão", async () => {
    mockar(seguranca({
      usuarios: { permitido: true, motivo: null, erro: "Não foi possível carregar os usuários cadastrados.", avisos: [], linhas: [], ativos: 0 },
      exclusao: { permitido: false, motivo: null, candidatos: [] },
    }))
    render(<SegurancaApp />)
    expect(await screen.findByText("Não foi possível carregar os usuários cadastrados.")).toBeInTheDocument()
    expect(screen.getByText(/A exclusão fica bloqueada/)).toBeInTheDocument()
  })

  it("aviso de um banco que não respondeu aparece acima da lista", async () => {
    const base = seguranca()
    mockar(seguranca({ usuarios: { ...base.usuarios, avisos: ["Banco de novos usuários: falha sintética."] } }))
    render(<SegurancaApp />)
    const usu = await bloco("Usuários cadastrados")
    expect(within(usu).getByRole("alert")).toHaveTextContent("falha sintética")
  })

  it("excluir exige escolher a conta e digitar o e-mail (sem diferença de maiúsculas)", async () => {
    let excluida = false
    const { posts, leituras } = mockar(
      () => (excluida ? seguranca({ exclusao: { permitido: true, motivo: null, candidatos: [] } }) : seguranca()),
      { ok: true, mensagem: "Conta de Pessoa Teste excluída: 3 linha(s) em 2 tabela(s).", linhas: 3, tabelas: 2 },
    )
    render(<SegurancaApp />)
    const exc = await bloco("Excluir conta")
    expect(within(exc).queryByRole("button", { name: /Excluir conta e todos/ })).toBeNull()
    fireEvent.change(within(exc).getByRole("combobox"), { target: { value: `novos:${OUTRO}` } })
    expect(within(exc).getByRole("alert")).toHaveTextContent("Não tem volta")
    const botao = within(exc).getByRole("button", { name: "Excluir conta e todos os dados" })
    fireEvent.change(within(exc).getByLabelText(/digite o e-mail da conta/), { target: { value: "outra@exemplo.test" } })
    expect(botao).toBeDisabled()
    fireEvent.change(within(exc).getByLabelText(/digite o e-mail da conta/), { target: { value: "PESSOA@exemplo.test" } })
    expect(botao).toBeEnabled()
    excluida = true
    fireEvent.click(botao)
    expect(await screen.findByText(/excluída: 3 linha\(s\) em 2 tabela\(s\)/)).toBeInTheDocument()
    expect(posts).toEqual([{
      caminho: "/api/configuracoes/seguranca/excluir-conta",
      corpo: { id: OUTRO, banco: "novos", email: "PESSOA@exemplo.test", confirmar: true },
    }])
    await screen.findByText("Não há outra conta além da do administrador.")
    expect(leituras()).toBe(2)
  })

  it("recusa da exclusão fica no bloco e não relê a aba", async () => {
    const { leituras } = mockar(seguranca(), { ok: false, mensagem: "Recusa sintética do servidor." })
    render(<SegurancaApp />)
    const exc = await bloco("Excluir conta")
    fireEvent.change(within(exc).getByRole("combobox"), { target: { value: `novos:${OUTRO}` } })
    fireEvent.change(within(exc).getByLabelText(/digite o e-mail da conta/), { target: { value: "pessoa@exemplo.test" } })
    fireEvent.click(within(exc).getByRole("button", { name: "Excluir conta e todos os dados" }))
    expect(await within(exc).findByText("Recusa sintética do servidor.")).toBeInTheDocument()
    expect(leituras()).toBe(1)
  })

  it("leitura fora do ar deixa a troca de senha disponível e oferece nova tentativa", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response("{}", { status: 503 })))
    render(<SegurancaApp />)
    expect(await screen.findByText(/Não foi possível carregar/)).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Tentar de novo" })).toBeInTheDocument()
    expect(screen.getByRole("heading", { name: "Minha conta" })).toBeInTheDocument()
  })
})
