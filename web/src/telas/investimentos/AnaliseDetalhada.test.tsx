import { fireEvent, render, screen, within } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"
import { detalhadaIAFixture } from "@/test/investimentos"
import { AnaliseDetalhada } from "./AnaliseDetalhada"

const d = detalhadaIAFixture!

afterEach(() => vi.unstubAllGlobals())

/** O resumo que a API devolve (core.inteligencia_ativos_detalhe.resumo_relatorios). Sintético. */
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

describe("Análise detalhada por ativo (4g3)", () => {
  it("começa fechada, como o toggle do Streamlit, e lista os ativos pelo rótulo", () => {
    const det = abrir()
    expect(det.open).toBe(true)
    const sel = screen.getByRole("combobox", { name: "Ativo" })
    expect(within(sel).getAllByRole("option").map((o) => o.textContent)).toEqual(["AAAA3 · Empresa A", "BBBB4 · Empresa B"])
  })

  it("questões, etapas, e o botão dos relatórios por IA logo depois do corte", () => {
    abrir()
    expect(screen.getByText("O que mudou?")).toBeInTheDocument()
    const etapas = screen.getAllByRole("region").map((r) => r.getAttribute("aria-label"))
    expect(etapas).toEqual([
      "Etapa 1", "Etapa 2", "10 · O que os relatórios mostram (IA)", "Etapa 3", "Etapa 13", "Referência · carteira recomendada do Portfólio Global",
      "Portfolio Fit pelas regras da sua política",
    ])
    const nota = screen.getByRole("button", { name: d.relatorios_ia.botao })
    const e2 = screen.getByRole("region", { name: "Etapa 2" })
    const e3 = screen.getByRole("region", { name: "Etapa 3" })
    expect(e2.compareDocumentPosition(nota) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(nota.compareDocumentPosition(e3) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  })

  it("blocos novos: grade, tabela, citações, pares, gatilhos, destaque e etapa em preparação", () => {
    abrir()
    expect(screen.getByText("ROE")).toBeInTheDocument()
    const tab = screen.getByRole("table")
    expect(within(tab).getByText("R$ 10,00")).toHaveAttribute("style", expect.stringContaining("color: var(--cor-negativo)"))
    expect(screen.getByText("Receita cresceu.")).toBeInTheDocument()
    expect(screen.getByText("— Release 3T")).toBeInTheDocument()
    expect(within(screen.getByRole("region", { name: "Etapa 3" })).getByText("em preparação")).toBeInTheDocument()
    expect(screen.getByText("⚠")).toHaveAttribute("style", expect.stringContaining("color: var(--cor-negativo)"))
    expect(screen.getByText("Reavaliar tese")).toHaveAttribute("style", expect.stringContaining("color: var(--cor-alerta)"))
    expect(screen.getByRole("region", { name: "Etapa 13" })).toHaveAttribute("style", expect.stringContaining("border-left: 4px solid var(--cor-alerta)"))
  })

  it("só http vira link", () => {
    abrir()
    expect(screen.getByText("R$ 10,00").closest("a")).toBeNull()
    expect(screen.getByRole("link", { name: "fonte" })).toHaveAttribute("href", "https://exemplo.test/f")
  })

  it("referência, substituição, Portfolio Fit inerte, avisos e detalhes do ativo", () => {
    abrir()
    expect(screen.getByText("AAAA3 está no modelo.")).toBeInTheDocument()
    expect(screen.getByText("Substituição sugerida · AAAA3")).toBeInTheDocument()
    expect(screen.getByText("CCCC3 é melhor na qualidade.")).toBeInTheDocument()
    expect(screen.getByText("Portfolio Fit")).toBeInTheDocument()
    expect(screen.getByText(d.nota_portfolio_fit)).toBeInTheDocument()
    expect(screen.queryByRole("button", { name: /Gerar/ })).toBeNull()
    expect(screen.getByRole("list", { name: "Dados que faltaram neste ativo" })).toHaveTextContent("Preço: sem cotação recente")
  })

  it("Portfolio Fit pelas regras (4g4): nível na cor do tom, bloqueios, listas e vazio", () => {
    abrir()
    const fit = screen.getByRole("region", { name: "Portfolio Fit pelas regras da sua política" })
    expect(within(fit).getByText("Baixo")).toHaveAttribute("style", expect.stringContaining("color: var(--cor-negativo)"))
    expect(within(fit).getByText("Limites da política violados")).toBeInTheDocument()
    expect(within(fit).getByText("Peso do ativo acima do limite")).toBeInTheDocument()
    expect(within(fit).getByText("Classe acima do alvo")).toBeInTheDocument()
    // "A favor" vazio mostra o texto de dado ausente, como no Streamlit.
    expect(within(fit).getByText("Dado não disponível.")).toBeInTheDocument()
    const cen = screen.getByRole("status")
    expect(within(cen).getByText(d.aviso_cenario!.frase)).toBeInTheDocument()
    expect(within(cen).getByText("Selic publicada acima da premissa")).toBeInTheDocument()
    expect(within(cen).getByText(d.aviso_cenario!.nota)).toBeInTheDocument()
    // O cartão vem antes da nota da leitura por LLM, que continua inerte.
    const nota = screen.getByText(d.nota_portfolio_fit)
    expect(fit.compareDocumentPosition(nota) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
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
    expect(screen.getByText("BBBB4 não foi identificado na carteira nem no modelo.")).toBeInTheDocument()
    expect(screen.queryByRole("button", { name: d.relatorios_ia.botao })).toBeNull()
    expect(screen.queryByText("O que mudou?")).toBeNull()
    expect(screen.getByText(d.nota_portfolio_fit)).toBeInTheDocument()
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
