import { fireEvent, render, screen, within } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"
import { detalhadaIAFixture } from "@/test/investimentos"
import { AnaliseDetalhada } from "./AnaliseDetalhada"

const d = detalhadaIAFixture!

afterEach(() => vi.unstubAllGlobals())

/** O resumo que a API devolve (core.inteligencia_ativos_detalhe.resumo_relatorios). Sintético. */
/** A leitura que a API devolve (core.inteligencia_ativos_detalhe.leitura_fit). Sintética. */
const leitura = {
  titulo: "Leitura de Portfolio Fit por LLM", rejeitado: false,
  aviso_cenario: {
    frase: "Existem mudanças relevantes que podem justificar revisão do cenário.",
    motivos: ["Selic publicada acima da premissa", "A leitura aponta juro sintético mais alto"],
    nota: "Nada foi alterado.",
  },
  detalhes: ["Modelo da leitura de Portfolio Fit: modelo-teste"],
  dimensoes: {
    titulo: "Três dimensões independentes", sub: "Não existe nota geral nem ranking.",
    itens: [
      { rotulo: "Fundamentos", nivel: "Bom", tom: "bom", fato: "Margem sintética estável.", interpretacao: "Negócio sólido." },
      { rotulo: "Valuation", nivel: "Caro", tom: "ruim", fato: "Múltiplo sintético alto.", interpretacao: "Pouca margem de segurança." },
    ],
  },
  conclusoes: {
    titulo: "Conclusões", sub: "Cada linha separa o dado da leitura.",
    colunas: ["Fato", "Interpretação", "Impacto na carteira", "Ação a considerar"],
    linhas: [["Peso sintético alto", "Concentração", "Mais risco", "Não aumentar"]], vazio: "Não conclusivo.",
  },
  leitura: {
    titulo: "Leitura completa", tese: "Renda", acao: "Manter", papeis: ["Gerador de renda"],
    textos: [{ titulo: "Resumo", texto: "Texto sintético da leitura.", mudo: false },
             { titulo: "Valuation", texto: "Dado não disponível.", mudo: true }],
    listas: [{ titulo: "Riscos", tom: "atencao", itens: ["Risco sintético"] },
             { titulo: "Oportunidades", tom: "bom", itens: [] }],
    lacunas: ["Sem dado sintético de dívida."], vazio: "Dado não disponível.",
  },
  validacao: {
    titulo: "Validação da resposta", rotulo: "Aprovada com ressalvas", tom: "atencao", destaque: true,
    divergencia: { titulo: "Divergência com as regras", texto: "A regra sintética diz outra coisa.", mudo: false },
    numeros_sem_ancora: { titulo: "Números sem âncora nos dados", itens: ["42%"] },
  },
}

const resumo = {
  titulo: "10 · O que os relatórios mostram (IA)", tom: "atencao", rejeitado: false,
  sintese: "Síntese sintética do trimestre.",
  grupos: [{ tema: "resultado", rotulo: "Resultado", itens: ["Lucro sintético subiu."] },
           { tema: "proventos", rotulo: "Proventos e recompra", itens: ["Provento sintético."] }],
  atencao: ["Acompanhar o próximo trimestre."], lacunas: ["Os documentos não trazem a dívida."],
  validacao: "Aceito com ressalvas.", rodape: "Leitura da IA sobre os trechos acima e o contexto de mercado.",
  detalhes: ["Modelo do resumo dos relatórios: modelo-teste"],
}

function mockar(corpo: unknown, status = 200) {
  const fn = vi.fn(async (u: string, _init?: RequestInit) => {
    const caminho = new URL(u).pathname
    if (caminho === "/api/chat/token") return new Response(JSON.stringify({ cabecalho: "X-Token", token: "t" }))
    return new Response(JSON.stringify(corpo), { status })
  })
  vi.stubGlobal("fetch", fn)
  return fn
}

const abrir = () => {
  const { container } = render(<AnaliseDetalhada d={d} />)
  const det = container.querySelector("details")!
  expect(det.open).toBe(false)
  fireEvent.click(screen.getByText(d.titulo))
  return det
}

const tocar = (nome: string | RegExp) => fireEvent.click(screen.getByRole("button", { name: nome }))

describe("Análise detalhada por ativo (4g3)", () => {
  it("começa fechada, como o toggle do Streamlit, e lista os ativos pelo rótulo", () => {
    const det = abrir()
    expect(det.open).toBe(true)
    const sel = screen.getByRole("combobox", { name: "Ativo" })
    expect(within(sel).getAllByRole("option").map((o) => o.textContent)).toEqual(["AAAA3 · Empresa A", "BBBB4 · Empresa B"])
  })

  it("a resposta vem primeiro; perguntas e etapas abrem uma por vez", () => {
    abrir()
    const curta = screen.getByRole("list", { name: "Resposta curta" })
    expect(within(curta).getByText("Reavaliar tese")).toHaveAttribute("style", expect.stringContaining("color: var(--cor-alerta)"))
    expect(within(curta).getByText("Baixo")).toHaveAttribute("style", expect.stringContaining("color: var(--cor-negativo)"))
    expect(screen.queryByText("Margem caiu no trimestre.")).toBeNull()
    tocar("O que mudou?")
    expect(screen.getByText("Margem caiu no trimestre.")).toBeInTheDocument()
    const regioes = () => screen.getAllByRole("region").map((r) => r.getAttribute("aria-label"))
    const fixas = ["10 · O que os relatórios mostram (IA)", "Portfolio Fit pelas regras da sua política"]
    expect(regioes()).toEqual(fixas)
    tocar(/^1\. /)
    expect(regioes()).toEqual(["Etapa 1", ...fixas])
    tocar(/^2\. /)
    expect(regioes()).toEqual(["Etapa 2", ...fixas])
    // O botão dos relatórios por IA fica sempre à vista, fora das etapas.
    expect(screen.getByRole("button", { name: d.relatorios_ia.botao })).toBeInTheDocument()
  })

  it("blocos novos: grade, tabela, citações, pares, gatilhos, destaque e etapa em preparação", () => {
    abrir()
    tocar(/^1\. /)
    expect(screen.getByText("ROE")).toBeInTheDocument()
    expect(within(screen.getByRole("table")).getByText("R$ 10,00")).toHaveAttribute("style", expect.stringContaining("color: var(--cor-negativo)"))
    tocar(/^2\. /)
    expect(screen.getByText("Receita cresceu.")).toBeInTheDocument()
    expect(screen.getByText("— Release 3T")).toBeInTheDocument()
    tocar(/^3\. /)
    expect(within(screen.getByRole("region", { name: "Etapa 3" })).getByText("em preparação")).toBeInTheDocument()
    expect(screen.getByText("⚠")).toHaveAttribute("style", expect.stringContaining("color: var(--cor-negativo)"))
    tocar(/^13\. /)
    const e13 = screen.getByRole("region", { name: "Etapa 13" })
    expect(within(e13).getByText("Reavaliar tese")).toHaveAttribute("style", expect.stringContaining("color: var(--cor-alerta)"))
    expect(e13).toHaveAttribute("style", expect.stringContaining("border-left: 4px solid var(--cor-alerta)"))
  })

  it("só http vira link", () => {
    abrir()
    tocar(/^1\. /)
    expect(screen.getByText("R$ 10,00").closest("a")).toBeNull()
    expect(screen.getByRole("link", { name: "fonte" })).toHaveAttribute("href", "https://exemplo.test/f")
  })

  it("referência, substituição, Portfolio Fit inerte, avisos e detalhes do ativo", () => {
    abrir()
    tocar(/^Referência · /)
    expect(screen.getByText("AAAA3 está no modelo.")).toBeInTheDocument()
    expect(screen.getByText("Substituição sugerida · AAAA3")).toBeInTheDocument()
    tocar("Por quê?")
    expect(screen.getByText("CCCC3 é melhor na qualidade.")).toBeInTheDocument()
    expect(screen.getByText("Portfolio Fit")).toBeInTheDocument()
    expect(screen.getByRole("button", { name: d.fit_ia.botao })).toBeInTheDocument()
    tocar("⚠️ Dados que faltaram (1)")
    expect(screen.getByRole("list", { name: "Dados que faltaram neste ativo" })).toHaveTextContent("Preço: sem cotação recente")
  })

  it("Portfolio Fit pelas regras (4g4): nível na cor do tom, bloqueios, listas e vazio", () => {
    abrir()
    const fit = screen.getByRole("region", { name: "Portfolio Fit pelas regras da sua política" })
    expect(within(fit).getByText("Baixo")).toHaveAttribute("style", expect.stringContaining("color: var(--cor-negativo)"))
    expect(within(fit).getByText("Limites da política violados")).toBeInTheDocument()
    expect(within(fit).getByText("Peso do ativo acima do limite")).toBeInTheDocument()
    tocar("Prós e contras (1)")
    expect(within(fit).getByText("Classe acima do alvo")).toBeInTheDocument()
    // "A favor" vazio mostra o texto de dado ausente, como no Streamlit.
    expect(within(fit).getByText("Dado não disponível.")).toBeInTheDocument()
    const cen = screen.getByRole("status")
    expect(within(cen).getByText(d.aviso_cenario!.frase)).toBeInTheDocument()
    expect(within(cen).getByText("Selic publicada acima da premissa")).toBeInTheDocument()
    expect(within(cen).getByText(d.aviso_cenario!.nota)).toBeInTheDocument()
    // O cartão vem antes do botão da leitura por LLM (4g6), como no Streamlit.
    const botao = screen.getByRole("button", { name: d.fit_ia.botao })
    expect(fit.compareDocumentPosition(botao) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  })

  it("sem fit nem aviso de cenário, nada aparece no lugar", () => {
    render(<AnaliseDetalhada d={{ ...d, aviso_cenario: null }} />)
    fireEvent.click(screen.getByText(d.titulo))
    fireEvent.change(screen.getByRole("combobox", { name: "Ativo" }), { target: { value: "1" } })
    expect(screen.queryByRole("region", { name: "Portfolio Fit pelas regras da sua política" })).toBeNull()
    expect(screen.queryByRole("status")).toBeNull()
  })

  it("trocar de ativo troca o conteúdo; sem relatórios, sem o botão da IA", () => {
    abrir()
    fireEvent.change(screen.getByRole("combobox", { name: "Ativo" }), { target: { value: "1" } })
    tocar(/^Referência/)
    expect(screen.getByText("BBBB4 não foi identificado na carteira nem no modelo.")).toBeInTheDocument()
    expect(screen.queryByRole("button", { name: d.relatorios_ia.botao })).toBeNull()
    expect(screen.queryByText("O que mudou?")).toBeNull()
    // Sem contexto do investidor (fit_versao nulo), sem o botão da leitura por LLM.
    expect(screen.queryByRole("button", { name: d.fit_ia.botao })).toBeNull()
  })
})

describe("Resumo dos relatórios por IA (4g5)", () => {
  it("nada chama a API antes do clique", () => {
    const fn = mockar(resumo)
    abrir()
    expect(fn).not.toHaveBeenCalled()
  })

  it("o clique pede o resumo com o token e desenha o cartão no tom da API", async () => {
    const fn = mockar(resumo)
    abrir()
    fireEvent.click(screen.getByRole("button", { name: d.relatorios_ia.botao }))
    const sec = screen.getByRole("region", { name: d.relatorios_ia.titulo })
    expect(within(sec).getByRole("status")).toHaveTextContent(d.relatorios_ia.espera)
    expect(within(sec).getByRole("button", { name: d.relatorios_ia.botao })).toBeDisabled()
    expect(await screen.findByText(resumo.sintese)).toBeInTheDocument()
    const post = fn.mock.calls.find((c) => new URL(c[0]).pathname === "/api/chat/inteligencia/relatorios/AAAA3/resumo")!
    expect(post[1]!.method).toBe("POST")
    expect(JSON.parse(String(post[1]!.body))).toEqual({ versao: "0123456789abcdef" })
    expect((post[1]!.headers as Record<string, string>)["X-Token"]).toBe("t")
    expect(within(sec).getByText("Resultado")).toBeInTheDocument()
    expect(within(sec).getByText("Provento sintético.")).toBeInTheDocument()
    expect(within(sec).getByText("Acompanhar")).toBeInTheDocument()
    expect(within(sec).getByText("O que os documentos não dizem")).toBeInTheDocument()
    expect(within(sec).getByText(resumo.validacao)).toHaveAttribute("style", expect.stringContaining("color: var(--cor-alerta)"))
    expect(within(sec).getByText(resumo.rodape)).toBeInTheDocument()
    expect(within(sec).getByRole("button", { name: d.relatorios_ia.botao_de_novo })).toBeInTheDocument()
    expect(within(sec).queryByRole("status")).toBeNull()
  })

  it("o resumo fica guardado ao trocar de ativo e voltar", async () => {
    mockar(resumo)
    abrir()
    fireEvent.click(screen.getByRole("button", { name: d.relatorios_ia.botao }))
    expect(await screen.findByText(resumo.sintese)).toBeInTheDocument()
    const sel = screen.getByRole("combobox", { name: "Ativo" })
    fireEvent.change(sel, { target: { value: "1" } })
    expect(screen.queryByText(resumo.sintese)).toBeNull()
    fireEvent.change(sel, { target: { value: "0" } })
    expect(screen.getByText(resumo.sintese)).toBeInTheDocument()
  })

  it("rejeitado mostra só 'Resumo não gerado' e manda o motivo aos detalhes", async () => {
    mockar({ ...resumo, tom: "ruim", rejeitado: true, sintese: "Resumo não gerado", grupos: [], atencao: [],
             lacunas: [], validacao: null, rodape: null, detalhes: ["Resumo dos relatórios rejeitado: motivo sintético"] })
    abrir()
    fireEvent.click(screen.getByRole("button", { name: d.relatorios_ia.botao }))
    expect(await screen.findByText("Resumo não gerado")).toHaveAttribute("style", expect.stringContaining("color: var(--cor-negativo)"))
    expect(screen.queryByText("Acompanhar")).toBeNull()
  })

  it("erro da API aparece como alerta e o botão volta", async () => {
    mockar({ detail: "Outro resumo está em andamento. Tente de novo em instantes." }, 503)
    abrir()
    fireEvent.click(screen.getByRole("button", { name: d.relatorios_ia.botao }))
    expect(await screen.findByRole("alert")).toHaveTextContent("Outro resumo está em andamento")
    expect(screen.getByRole("button", { name: d.relatorios_ia.botao })).not.toBeDisabled()
  })

  it("sem provedor, só a legenda; nenhum botão", () => {
    render(<AnaliseDetalhada d={{ ...d, relatorios_ia: { ...d.relatorios_ia, disponivel: false } }} />)
    fireEvent.click(screen.getByText(d.titulo))
    expect(screen.getByText(d.relatorios_ia.indisponivel)).toBeInTheDocument()
    expect(screen.queryByRole("button", { name: d.relatorios_ia.botao })).toBeNull()
  })
})

describe("Leitura de Portfolio Fit por IA (4g6)", () => {
  it("mostra o aviso da IA gratuita junto do botão, e só com ele", () => {
    const aviso = "Aviso sintético da IA gratuita."
    render(<AnaliseDetalhada d={{ ...d, fit_ia: { ...d.fit_ia, aviso_ia: aviso } }} />)
    fireEvent.click(screen.getByText(d.titulo))
    expect(screen.getByText(aviso)).toBeInTheDocument()
    fireEvent.change(screen.getByRole("combobox", { name: "Ativo" }), { target: { value: "1" } })
    expect(screen.queryByText(aviso)).toBeNull()
  })

  it("nada chama a API antes do clique", () => {
    const fn = mockar(leitura)
    abrir()
    expect(fn).not.toHaveBeenCalled()
  })

  it("o clique pede a leitura com o token e desenha os quatro cartões", async () => {
    const fn = mockar(leitura)
    abrir()
    fireEvent.click(screen.getByRole("button", { name: d.fit_ia.botao }))
    expect(screen.getByText(`⏳ ${d.fit_ia.espera}`)).toBeInTheDocument()
    expect(screen.getByRole("button", { name: d.fit_ia.botao })).toBeDisabled()
    expect(await screen.findByText("Texto sintético da leitura.")).toBeInTheDocument()
    const post = fn.mock.calls.find((c) => new URL(c[0]).pathname === "/api/chat/inteligencia/fit/AAAA3/leitura")!
    expect(post[1]!.method).toBe("POST")
    expect(JSON.parse(String(post[1]!.body))).toEqual({ versao: "fedcba9876543210" })
    expect((post[1]!.headers as Record<string, string>)["X-Token"]).toBe("t")
    const dim = screen.getByRole("region", { name: "Três dimensões independentes" })
    expect(within(dim).getByText("Caro")).toHaveAttribute("style", expect.stringContaining("color: var(--cor-negativo)"))
    const conc = screen.getByRole("region", { name: "Conclusões" })
    expect(within(conc).getAllByRole("columnheader").map((c) => c.textContent)).toEqual(leitura.conclusoes.colunas)
    expect(within(conc).getByText("Não aumentar")).toBeInTheDocument()
    const lc = screen.getByRole("region", { name: "Leitura completa" })
    expect(within(lc).getByText("Gerador de renda")).toBeInTheDocument()
    expect(within(lc).getByText("Dado não disponível.", { selector: "p.leading-relaxed" }))
      .toHaveAttribute("style", expect.stringContaining("color: var(--texto-suave)"))
    expect(within(lc).getByText("Riscos")).toHaveAttribute("style", expect.stringContaining("color: var(--cor-alerta)"))
    expect(within(lc).getByRole("list", { name: "Lacunas de dado apontadas pela leitura" })).toHaveTextContent("Sem dado sintético de dívida.")
    const val = screen.getByRole("region", { name: "Validação da resposta" })
    expect(val).toHaveAttribute("style", expect.stringContaining("border-color: var(--cor-alerta)"))
    expect(within(val).getByText("Aprovada com ressalvas")).toBeInTheDocument()
    expect(within(val).getByText("A regra sintética diz outra coisa.")).toBeInTheDocument()
    expect(within(val).getByText("42%")).toBeInTheDocument()
    expect(screen.getByRole("button", { name: d.fit_ia.botao_de_novo })).toBeInTheDocument()
  })

  it("o aviso de cenário da leitura substitui o dos dados", async () => {
    mockar(leitura)
    abrir()
    expect(screen.queryByText("A leitura aponta juro sintético mais alto")).toBeNull()
    fireEvent.click(screen.getByRole("button", { name: d.fit_ia.botao }))
    expect(await screen.findByText("A leitura aponta juro sintético mais alto")).toBeInTheDocument()
    expect(screen.getAllByText(leitura.aviso_cenario.frase)).toHaveLength(1)
  })

  it("rejeitada mostra só a validação", async () => {
    mockar({ ...leitura, rejeitado: true, dimensoes: null, conclusoes: null, leitura: null,
             validacao: { ...leitura.validacao, rotulo: "Rejeitada", tom: "ruim", divergencia: null, numeros_sem_ancora: null } })
    abrir()
    fireEvent.click(screen.getByRole("button", { name: d.fit_ia.botao }))
    expect(await screen.findByText("Rejeitada")).toHaveAttribute("style", expect.stringContaining("color: var(--cor-negativo)"))
    expect(screen.queryByRole("region", { name: "Conclusões" })).toBeNull()
    expect(screen.queryByRole("region", { name: "Leitura completa" })).toBeNull()
  })

  it("erro da API aparece como alerta e o botão volta", async () => {
    mockar({ detail: "Outra leitura está em andamento. Tente de novo em instantes." }, 503)
    abrir()
    fireEvent.click(screen.getByRole("button", { name: d.fit_ia.botao }))
    expect(await screen.findByRole("alert")).toHaveTextContent("Outra leitura está em andamento")
    expect(screen.getByRole("button", { name: d.fit_ia.botao })).not.toBeDisabled()
  })

  it("sem provedor, só a legenda; nenhum botão", () => {
    render(<AnaliseDetalhada d={{ ...d, fit_ia: { ...d.fit_ia, disponivel: false } }} />)
    fireEvent.click(screen.getByText(d.titulo))
    expect(screen.getByText(d.fit_ia.indisponivel)).toBeInTheDocument()
    expect(screen.queryByRole("button", { name: d.fit_ia.botao })).toBeNull()
  })

  it("a leitura fica guardada ao trocar de ativo e voltar", async () => {
    mockar(leitura)
    abrir()
    fireEvent.click(screen.getByRole("button", { name: d.fit_ia.botao }))
    expect(await screen.findByText("Texto sintético da leitura.")).toBeInTheDocument()
    const sel = screen.getByRole("combobox", { name: "Ativo" })
    fireEvent.change(sel, { target: { value: "1" } })
    expect(screen.queryByText("Texto sintético da leitura.")).toBeNull()
    fireEvent.change(sel, { target: { value: "0" } })
    expect(screen.getByText("Texto sintético da leitura.")).toBeInTheDocument()
  })
})
