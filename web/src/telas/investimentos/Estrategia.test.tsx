import { fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"
import { Estrategia } from "./Estrategia"
import type { EstrategiaPayload, RascunhoEstrategia } from "./estrategiaApi"

// Dados 100% sintéticos (repositório público): campos, respostas e conversa inventados.
afterEach(() => vi.unstubAllGlobals())

const situacao = {
  status: "draft", rotulo: "Em configuração", icone: "📝", versao: 1, concluida_em: null, editando_versao: null,
  pct: 40, rotulo_progresso: "2 de 5 respostas mínimas", contagem: "4 respostas registradas",
}

function rascunho(extra: Partial<RascunhoEstrategia> = {}): RascunhoEstrategia {
  return {
    id: "00000000-0000-4000-8000-000000000001", revisao: "2026-01-01T00:00:00+00:00", versao: 1,
    minimos_completos: false,
    faltantes: ["Objetivo sintético", "Prazo sintético"], alertas: ["Alerta sintético um."],
    campos: [
      { chave: "obj", rotulo: "Objetivo sintético", tipo: "escolha", grupo: "Grupo Um", obrigatorio: true,
        opcoes: [{ valor: "a", rotulo: "Opção A" }, { valor: "b", rotulo: "Opção B" }],
        minimo: null, maximo: null, unidade: null, valor: "a" },
      { chave: "prazo", rotulo: "Prazo sintético", tipo: "numero", grupo: "Grupo Um", obrigatorio: true,
        opcoes: [], minimo: 0, maximo: 50, unidade: "anos", valor: null },
      { chave: "marcas", rotulo: "Marcas sintéticas", tipo: "multi", grupo: "Grupo Dois", obrigatorio: false,
        opcoes: [{ valor: "x", rotulo: "Marca X" }, { valor: "y", rotulo: "Marca Y" }],
        minimo: null, maximo: null, unidade: null, valor: ["x"] },
      { chave: "aceita", rotulo: "Aceita sintético", tipo: "bool", grupo: "Grupo Dois", obrigatorio: false,
        opcoes: [], minimo: null, maximo: null, unidade: null, valor: null },
      { chave: "metas", rotulo: "Metas sintéticas", tipo: "alocacao", grupo: "Grupo Três", obrigatorio: true,
        opcoes: [], minimo: null, maximo: null, unidade: null, valor: { c1: 60 } },
    ],
    classes: [{ chave: "c1", nome: "Classe Um" }, { chave: "c2", nome: "Classe Dois" }],
    max_texto: 200,
    entrevista: {
      llm_disponivel: true, turnos: 1, max_turnos: 25, limite_atingido: false,
      perfil: "Renda sintética registrada.", perfil_legenda: "Legenda sintética do perfil.",
      mensagens: [{ papel: "assistant", texto: "Pergunta sintética?" }, { papel: "user", texto: "Resposta sintética." }],
    },
    rotulo_descartar: "Descartar rascunho",
    ...extra,
  }
}

function payload(extra: Partial<EstrategiaPayload> = {}): EstrategiaPayload {
  return {
    titulo: "🎯 Estratégia de Investimentos", tabela_ausente: false, situacao, rascunho: rascunho(), vigente: null,
    texto_ia: { rascunho: true, texto: "TEXTO SINTÉTICO DA POLÍTICA" }, avisos: [], detalhes: [], ...extra,
  }
}

interface Post { caminho: string; corpo: Record<string, unknown> }

function mockar(dados: EstrategiaPayload | (() => EstrategiaPayload),
                resposta: Record<string, unknown> | ((caminho: string) => Record<string, unknown>) = { ok: true }) {
  const posts: Post[] = []
  let gets = 0
  vi.stubGlobal("fetch", vi.fn(async (u: string, init?: RequestInit) => {
    const url = new URL(u, "http://localhost")
    if (url.pathname === "/api/chat/token") return new Response(JSON.stringify({ cabecalho: "X-Token", token: "t" }))
    if (init?.method === "POST") {
      posts.push({ caminho: url.pathname, corpo: JSON.parse(String(init.body)) })
      return new Response(JSON.stringify(typeof resposta === "function" ? resposta(url.pathname) : resposta))
    }
    if (url.pathname === "/api/configuracoes/estrategia") {
      gets += 1
      return new Response(JSON.stringify(typeof dados === "function" ? dados() : dados))
    }
    return new Response(JSON.stringify({ detail: "rota sem corpo no teste" }), { status: 404 })
  }))
  return { posts, gets: () => gets }
}

describe("Estrategia", () => {
  it("sem estratégia: explica e inicia pela rota de iniciar", async () => {
    const m = mockar(payload({ rascunho: null, texto_ia: null, situacao: { ...situacao, status: "not_started", rotulo: "Não iniciada", versao: null, pct: 0 } }))
    render(<Estrategia />)
    const botao = await screen.findByRole("button", { name: "▶️ Iniciar configuração" })
    expect(screen.getByText(/Uma entrevista curta, uma pergunta por vez/)).toBeInTheDocument()
    fireEvent.click(botao)
    await waitFor(() => expect(m.posts).toEqual([{ caminho: "/api/configuracoes/estrategia/iniciar", corpo: {} }]))
    await waitFor(() => expect(m.gets()).toBe(2))
  })

  it("rascunho: situação, conversa, perfil financeiro e o que falta para concluir", async () => {
    mockar(payload())
    render(<Estrategia />)
    expect(await screen.findByText("Em configuração")).toBeInTheDocument()
    expect(screen.getByRole("progressbar", { name: "2 de 5 respostas mínimas" })).toHaveAttribute("aria-valuenow", "40")
    expect(screen.getByText("4 respostas registradas")).toBeInTheDocument()
    expect(screen.getByText("Pergunta sintética?").closest("[data-papel]")).toHaveAttribute("data-papel", "assistant")
    expect(screen.getByText("Resposta sintética.").closest("[data-papel]")).toHaveAttribute("data-papel", "user")
    expect(screen.getByText("Legenda sintética do perfil.")).toBeInTheDocument()
    expect(screen.getByText("Para concluir falta: Objetivo sintético, Prazo sintético.")).toBeInTheDocument()
    expect(screen.getByText("Alerta sintético um.")).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "✅ Concluir estratégia" })).toBeDisabled()
    expect(screen.getByText("TEXTO SINTÉTICO DA POLÍTICA")).toBeInTheDocument()
    expect(screen.getByText("Isto é o rascunho. A análise lê a versão concluída.")).toBeInTheDocument()
  })

  it("entrevista: envia a resposta com o id do rascunho e recarrega", async () => {
    const m = mockar(payload(), { ok: true })
    render(<Estrategia />)
    const campo = await screen.findByRole("textbox", { name: "Sua resposta" })
    expect(screen.getByRole("button", { name: "Enviar" })).toBeDisabled()
    fireEvent.change(campo, { target: { value: "  Nova resposta sintética  " } })
    fireEvent.click(screen.getByRole("button", { name: "Enviar" }))
    await waitFor(() => expect(m.posts).toEqual([{
      caminho: "/api/configuracoes/estrategia/mensagem",
      corpo: { rascunho_id: "00000000-0000-4000-8000-000000000001", texto: "Nova resposta sintética" },
    }]))
    await waitFor(() => expect(m.gets()).toBe(2))
    expect(campo).toHaveValue("")
  })

  it("entrevista: se o envio falha, o texto volta para a caixa e o erro aparece", async () => {
    mockar(payload(), { ok: false, erros: ["Falha sintética."] })
    render(<Estrategia />)
    const campo = await screen.findByRole("textbox", { name: "Sua resposta" })
    fireEvent.change(campo, { target: { value: "Texto sintético" } })
    fireEvent.click(screen.getByRole("button", { name: "Enviar" }))
    expect(await screen.findByText("Falha sintética.")).toBeInTheDocument()
    expect(campo).toHaveValue("Texto sintético")
  })

  it("entrevista: mostra o aviso da IA gratuita que a API manda", async () => {
    const r = rascunho()
    mockar(payload({ rascunho: { ...r, entrevista: { ...r.entrevista, aviso_ia: "Aviso sintético da IA gratuita." } } }))
    render(<Estrategia />)
    expect(await screen.findByText("Aviso sintético da IA gratuita.")).toBeInTheDocument()
  })

  it("sem IA: avisa e não mostra a caixa de resposta", async () => {
    const r = rascunho()
    mockar(payload({ rascunho: { ...r, entrevista: { ...r.entrevista, llm_disponivel: false } } }))
    render(<Estrategia />)
    expect(await screen.findByText(/A entrevista com a IA não está disponível no momento/)).toBeInTheDocument()
    expect(screen.queryByRole("textbox", { name: "Sua resposta" })).not.toBeInTheDocument()
  })

  it("formulário: agrupa os campos e manda todos os valores; erros da API aparecem", async () => {
    const m = mockar(payload(), { ok: false, erros: ["Metas sintéticas: a soma precisa dar 100%."] })
    render(<Estrategia />)
    fireEvent.click(await screen.findByRole("radio", { name: "📝 Revisar respostas" }))
    const form = screen.getByRole("form", { name: "Revisar respostas" })
    expect(within(form).getByText("Grupo Um")).toBeInTheDocument()
    expect(within(form).getByLabelText("Objetivo sintético *")).toHaveValue("a")
    expect(within(form).getByLabelText("Prazo sintético * (anos)")).toHaveValue(null)
    expect(within(form).getByText("Metas sintéticas * — as quatro classes precisam somar 100%")).toBeInTheDocument()

    fireEvent.change(within(form).getByLabelText("Prazo sintético * (anos)"), { target: { value: "10" } })
    fireEvent.click(within(form).getByLabelText("Marca X"))
    fireEvent.change(within(form).getByLabelText("Aceita sintético"), { target: { value: "sim" } })
    fireEvent.change(within(form).getByLabelText("Classe Dois (%)"), { target: { value: "40" } })
    fireEvent.click(within(form).getByRole("button", { name: "💾 Salvar respostas" }))

    await waitFor(() => expect(m.posts).toHaveLength(1))
    expect(m.posts[0]).toEqual({
      caminho: "/api/configuracoes/estrategia/respostas",
      corpo: {
        rascunho_id: "00000000-0000-4000-8000-000000000001",
        revisao: "2026-01-01T00:00:00+00:00",
        valores: { obj: "a", prazo: 10, marcas: [], aceita: true, metas: { c1: 60, c2: 40 } },
      },
    })
    const alerta = await screen.findByRole("alert")
    expect(alerta).toHaveTextContent("Não foi salvo:")
    expect(alerta).toHaveTextContent("Metas sintéticas: a soma precisa dar 100%.")
  })

  it("formulário: aceita percentual e número fracionários; quem valida a regra é a API", async () => {
    mockar(payload())
    render(<Estrategia />)
    fireEvent.click(await screen.findByRole("radio", { name: "📝 Revisar respostas" }))
    const form = screen.getByRole("form", { name: "Revisar respostas" })
    const classe = within(form).getByLabelText("Classe Um (%)") as HTMLInputElement
    fireEvent.change(classe, { target: { value: "37.5" } })
    expect(classe.validity.valid).toBe(true)
    const prazo = within(form).getByLabelText("Prazo sintético * (anos)") as HTMLInputElement
    fireEvent.change(prazo, { target: { value: "2.5" } })
    expect(prazo.validity.valid).toBe(true)
  })

  it("formulário aberto durante o envio da entrevista mostra o rascunho relido, não o antigo", async () => {
    let leituras = 0
    const relido = () => rascunho({
      campos: rascunho().campos.map((c) => (c.chave === "prazo" ? { ...c, valor: 7 } : c)),
    })
    mockar(() => (leituras++ === 0 ? payload() : payload({ rascunho: relido() })))
    render(<Estrategia />)
    const campo = await screen.findByRole("textbox", { name: "Sua resposta" })
    fireEvent.change(campo, { target: { value: "Prazo sintético de sete anos." } })
    fireEvent.click(screen.getByRole("button", { name: "Enviar" }))
    fireEvent.click(screen.getByRole("radio", { name: "📝 Revisar respostas" }))
    // O formulário renasce quando o rascunho relido chega: a busca vai a cada tentativa.
    await waitFor(() => expect(
      within(screen.getByRole("form", { name: "Revisar respostas" })).getByLabelText("Prazo sintético * (anos)"),
    ).toHaveValue(7))
  })

  it("concluir: só com os mínimos completos; avisa a tela de cima com o recado", async () => {
    const aoConcluir = vi.fn()
    const m = mockar(payload({ rascunho: rascunho({ minimos_completos: true, faltantes: [] }) }),
                     { ok: true, recado: { tipo: "success", texto: "Estratégia sintética concluída." } })
    render(<Estrategia aoConcluir={aoConcluir} />)
    const botao = await screen.findByRole("button", { name: "✅ Concluir estratégia" })
    expect(botao).toBeEnabled()
    fireEvent.click(botao)
    await waitFor(() => expect(aoConcluir).toHaveBeenCalledWith("Estratégia sintética concluída."))
    expect(m.posts[0]).toEqual({ caminho: "/api/configuracoes/estrategia/concluir",
                                 corpo: { rascunho_id: "00000000-0000-4000-8000-000000000001" } })
    expect(await screen.findByText("Estratégia sintética concluída.")).toBeInTheDocument()
  })

  it("descartar: o botão só libera depois de marcar que não há como desfazer", async () => {
    const m = mockar(payload(), { ok: true, recado: { tipo: "info", texto: "Rascunho sintético descartado." } })
    render(<Estrategia />)
    const botao = await screen.findByRole("button", { name: "🗑️ Descartar rascunho" })
    expect(botao).toBeDisabled()
    fireEvent.click(screen.getByLabelText("Descartar rascunho (não há como desfazer)"))
    expect(botao).toBeEnabled()
    fireEvent.click(botao)
    await waitFor(() => expect(m.posts).toEqual([{
      caminho: "/api/configuracoes/estrategia/descartar",
      corpo: { rascunho_id: "00000000-0000-4000-8000-000000000001", confirmar: true },
    }]))
    expect(await screen.findByText("Rascunho sintético descartado.")).toBeInTheDocument()
  })

  it("vigente: mostra a revisão pendente, a tabela de respostas e o botão de editar", async () => {
    const m = mockar(payload({
      rascunho: null, texto_ia: { rascunho: false, texto: "TEXTO VIGENTE SINTÉTICO" },
      situacao: { ...situacao, status: "active", rotulo: "Concluída", icone: "✅", concluida_em: "01/12/2026", pct: 100 },
      vigente: {
        versao: 1, status: "needs_review", precisa_revisao: true, motivos: ["Motivo sintético."], alertas: [],
        respostas: [{ Grupo: "Grupo Um", Campo: "Objetivo sintético", Resposta: "Opção A", Origem: "Entrevista" }],
      },
    }))
    render(<Estrategia />)
    expect(await screen.findByText(/precisa de revisão antes de voltar a servir de premissa/)).toBeInTheDocument()
    expect(screen.getByText("Motivo sintético.")).toBeInTheDocument()
    const tabela = screen.getByRole("table", { name: "Respostas da estratégia" })
    expect(within(tabela).getByText("Opção A")).toBeInTheDocument()
    expect(screen.queryByText("Isto é o rascunho. A análise lê a versão concluída.")).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole("button", { name: "✏️ Editar estratégia" }))
    await waitFor(() => expect(m.posts[0]?.caminho).toBe("/api/configuracoes/estrategia/iniciar"))
  })

  it("tabela ausente: só o recado e o aviso, nada de botão", async () => {
    mockar({ titulo: "🎯 Estratégia de Investimentos", tabela_ausente: true, info: "Tabela sintética ausente.",
             avisos: ["Aviso sintético."], detalhes: [] })
    render(<Estrategia />)
    expect(await screen.findByText("Tabela sintética ausente.")).toBeInTheDocument()
    expect(screen.getByText(/Aviso sintético\./)).toBeInTheDocument()
    expect(screen.queryByRole("button")).not.toBeInTheDocument()
  })

  it("falha ao ler: mostra o erro e tenta de novo", async () => {
    let falhar = true
    vi.stubGlobal("fetch", vi.fn(async (u: string) => {
      if (/\/(encaixe|aporte-tempo|divisao\/edicao)$/.test(u)) return new Response(JSON.stringify({ detail: "sem conta no teste" }), { status: 404 })
      if (falhar) { falhar = false; return new Response(JSON.stringify({ detail: "Estratégia indisponível." }), { status: 503 }) }
      return new Response(JSON.stringify(payload()))
    }))
    render(<Estrategia />)
    expect(await screen.findByText("Estratégia indisponível.")).toBeInTheDocument()
    fireEvent.click(screen.getByRole("button", { name: "Tentar de novo" }))
    expect(await screen.findByText("Em configuração")).toBeInTheDocument()
    // Os dois painéis leem outra rota: esperar por eles evita o erro que só aparece depois do fim do teste.
    expect(await screen.findByText(/Não foi possível abrir esta conta/)).toBeInTheDocument()
    expect(await screen.findByText(/Não foi possível abrir a conta do aporte/)).toBeInTheDocument()
  })

  describe("quanto de bolsa combina com a queda", () => {
    const painel = { name: "Quanto de bolsa combina com a queda que você aguenta" }
    const encaixe = {
      valor_carteira: 1000, exemplo: false, queda_salva_pct: 20, tabela: [], avisos_fixos: ["FIXO"], legenda: "LEGENDA",
      origem: "ORIGEM", avisos: [],
      rascunho: { id: rascunho().id, revisao: rascunho().revisao },
    }
    const falta = { situacao: "FALTA_RESPOSTA", motivo: "FALTA", teto_pct: null, oscila_pct: null,
                    oscila_max_pct: null, incompleto: false, passado: null, avisos: [] }

    function mockarComEncaixe(dados: EstrategiaPayload) {
      const m = mockar(dados, (c) => c.endsWith("/encaixe")
        ? { teto: null, plano: falta, carteira: null, avisos: [] } : { ok: true })
      const base = globalThis.fetch
      vi.stubGlobal("fetch", vi.fn((u: string, init?: RequestInit) =>
        u.endsWith("/encaixe") && init?.method !== "POST"
          ? Promise.resolve(new Response(JSON.stringify(encaixe))) : base(u, init)))
      return m
    }

    it("com rascunho: salva só a queda, no rascunho e na revisão abertos", async () => {
      const m = mockarComEncaixe(payload())
      render(<Estrategia />)
      fireEvent.change(await screen.findByRole("slider"), { target: { value: "30" } })
      fireEvent.click(await screen.findByRole("button", { name: /Salvar esta resposta/ }))
      await waitFor(() => expect(m.posts.filter((p) => p.caminho.endsWith("/respostas"))).toEqual([
        { caminho: "/api/configuracoes/estrategia/respostas",
          corpo: { rascunho_id: rascunho().id, revisao: rascunho().revisao,
                   valores: { max_drawdown_tolerance_pct: 30 } } },
      ]))
    })

    it("sem estratégia nenhuma ou sem a tabela, o painel não aparece", async () => {
      mockarComEncaixe(payload({ rascunho: null, texto_ia: null }))
      const { unmount } = render(<Estrategia />)
      await screen.findByRole("button", { name: /Iniciar configuração/ })
      expect(screen.queryByRole("region", painel)).toBeNull()
      unmount()
      mockarComEncaixe(payload({ tabela_ausente: true, info: "SEM TABELA" }))
      render(<Estrategia />)
      await screen.findByText("SEM TABELA")
      expect(screen.queryByRole("region", painel)).toBeNull()
    })

    it("falha do painel não derruba a estratégia", async () => {
      mockar(payload())
      render(<Estrategia />)
      expect(await screen.findByText(/Não foi possível abrir esta conta/)).toBeInTheDocument()
      expect(screen.getByText("Em configuração")).toBeInTheDocument()
    })
  })

  it("aporte e tempo: aparece com a estratégia e salva no rascunho e na revisão abertos", async () => {
    const m = mockar(payload(), (c) => c.endsWith("/aporte-tempo")
      ? { falta: [], pergunta: "PERGUNTA", resumo: null, cenarios: [], alavancas: [], queda: null, sobra: null,
          mudou: { time_horizon_years: 30 } }
      : { ok: true })
    const base = globalThis.fetch
    vi.stubGlobal("fetch", vi.fn((u: string, init?: RequestInit) =>
      u.endsWith("/aporte-tempo") && init?.method !== "POST"
        ? Promise.resolve(new Response(JSON.stringify({
          inicial: 1000, aporte: 100, anos: 20, prazo: null, avisos: [], avisos_fixos: [], origem: "ORIGEM",
          rascunho: { id: rascunho().id, revisao: rascunho().revisao } })))
        : base(u, init)))
    render(<Estrategia />)
    fireEvent.click(await screen.findByRole("button", { name: /Salvar aporte e prazo/ }))
    await waitFor(() => expect(m.posts.filter((p) => p.caminho.endsWith("/respostas"))).toEqual([
      { caminho: "/api/configuracoes/estrategia/respostas",
        corpo: { rascunho_id: rascunho().id, revisao: rascunho().revisao, valores: { time_horizon_years: 30 } } },
    ]))
  })
})
