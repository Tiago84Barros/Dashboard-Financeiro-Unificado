import { fireEvent, render, screen, within } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"
import { mockarApi } from "@/test/investimentos"
import { Aporte, PainelAporte } from "./Aporte"
import { lerAporte } from "./lerAporte"
import type { PlanoAportePg } from "./tipos"

afterEach(() => vi.unstubAllGlobals())

// Dados sintéticos: classes genéricas e valores redondos.
const colunas = { classe: "Classe", peso_atual: "Peso atual", alvo: "Alvo",
                  diferenca: "Diferença até o alvo (R$)", aportar: "Aportar (R$)", peso_depois: "Peso depois" }
const linha = (classe: string, aportar: number, textoAportar: string) => ({
  classe, peso_atual: 40, alvo: 50, diferenca: 1000, aportar, peso_depois: 45,
  textos: { peso_atual: "40,00%", alvo: "50,00%", diferenca: "R$ 1.000,00", aportar: textoAportar, peso_depois: "45,00%" },
})
const cheio: PlanoAportePg = {
  titulo: "Plano de aporte",
  caption: "Para onde vai o próximo aporte, sem vender nada.",
  info: null,
  captions: ["Renda fixa fica fora do plano."],
  campo: { rotulo: "Aporte a distribuir (R$)", ajuda: "Valor novo a distribuir.", passo: 500, minimo: 0, maximo: 1e12, valor: 1000 },
  cards: [
    { id: "aporte", titulo: "Aporte", valor: "R$ 1.000,00", positivo: null, ajuda: null },
    { id: "desvio", titulo: "Desvio da carteira", valor: "10.0% → 5.0%", positivo: true, ajuda: "ajuda desvio" },
    { id: "convergencia", titulo: "Aportes até o alvo", valor: "não converge", positivo: false, ajuda: "premissa" },
    { id: "nao_alocado", titulo: "Não alocado", valor: "R$ 0,00", positivo: true, ajuda: "ajuda sobra" },
  ],
  alerta: { nivel: "warning", texto: "Com esse aporte a carteira não chega ao alvo." },
  colunas,
  linhas: [linha("Classe A", 800, "R$ 800,00"), linha("Classe B", 200, "R$ 200,00")],
  nota: "Valores por classe.",
  avisos: [],
  detalhes: [],
}

describe("PainelAporte", () => {
  it("mostra título, legendas, campo, os quatro cards com o tom da API, alerta, tabela e nota", () => {
    render(<PainelAporte p={cheio} aoMudarAporte={() => {}} />)
    expect(screen.getByRole("heading", { name: "Plano de aporte" })).toBeInTheDocument()
    expect(screen.getByText(cheio.caption)).toBeInTheDocument()
    expect(screen.getByText("Renda fixa fica fora do plano.")).toBeInTheDocument()
    expect(screen.getByLabelText("Aporte a distribuir (R$)")).toHaveValue(1000)
    expect(screen.getByTestId("kpi-aporte-aporte")).toHaveTextContent("R$ 1.000,00")
    expect(within(screen.getByTestId("kpi-aporte-desvio")).getByText("10.0% → 5.0%").getAttribute("style")).toContain("var(--cor-positivo)")
    expect(within(screen.getByTestId("kpi-aporte-convergencia")).getByText("não converge").getAttribute("style")).toContain("var(--cor-negativo)")
    expect(within(screen.getByTestId("kpi-aporte-aporte")).getByText("R$ 1.000,00").getAttribute("style")).toContain("var(--cor-texto)")
    expect(screen.getByTestId("kpi-aporte-convergencia").parentElement).toHaveAttribute("title", "premissa")
    expect(screen.getByRole("alert")).toHaveTextContent(cheio.alerta!.texto)
    const tabela = screen.getByRole("table")
    for (const c of Object.values(colunas)) expect(within(tabela).getByText(c)).toBeInTheDocument()
    expect(within(tabela).getByText("R$ 800,00")).toBeInTheDocument()
    expect(within(tabela).getAllByText("40,00%")).toHaveLength(2)
    expect(screen.getByText("Valores por classe.")).toBeInTheDocument()
  })

  it("alerta informativo não é alerta de erro", () => {
    render(<PainelAporte p={{ ...cheio, alerta: { nivel: "info", texto: "Vai levar 30 meses." } }} aoMudarAporte={() => {}} />)
    expect(screen.queryByRole("alert")).toBeNull()
    expect(screen.getByText("Vai levar 30 meses.")).toBeInTheDocument()
  })

  it("sem alvo: só a mensagem, sem campo nem tabela", () => {
    const p = { ...cheio, info: "Defina a alocação-alvo.", captions: [], campo: null, cards: [], alerta: null, linhas: [], nota: null }
    render(<PainelAporte p={p} aoMudarAporte={() => {}} />)
    expect(screen.getByText("Defina a alocação-alvo.")).toBeInTheDocument()
    expect(screen.queryByRole("spinbutton")).toBeNull()
    expect(screen.queryByRole("table")).toBeNull()
  })

  it("carteira indisponível: o aviso aparece no painel", () => {
    const p = { ...cheio, captions: [], campo: null, cards: [], alerta: null, linhas: [], nota: null, avisos: ["Carteira real indisponível."] }
    render(<PainelAporte p={p} aoMudarAporte={() => {}} />)
    expect(screen.getByRole("list", { name: "Avisos" })).toHaveTextContent("Carteira real indisponível.")
    expect(screen.queryByRole("spinbutton")).toBeNull()
  })

  it("o valor só vale ao confirmar (Enter ou sair do campo); inválido volta ao anterior", () => {
    const mudar = vi.fn()
    render(<PainelAporte p={cheio} aoMudarAporte={mudar} />)
    const campo = screen.getByLabelText("Aporte a distribuir (R$)")
    fireEvent.change(campo, { target: { value: "2500" } })
    expect(mudar).not.toHaveBeenCalled()
    fireEvent.keyDown(campo, { key: "Enter" })
    expect(mudar).toHaveBeenLastCalledWith(2500)
    fireEvent.change(campo, { target: { value: "-5" } })
    fireEvent.blur(campo)
    expect(mudar).toHaveBeenCalledTimes(1)
    expect(campo).toHaveValue(1000)
    fireEvent.change(campo, { target: { value: "1000" } })
    fireEvent.blur(campo)
    expect(mudar).toHaveBeenCalledTimes(1)
  })
})

describe("lerAporte", () => {
  it("aceita de 0 ao teto; vazio é zero; o resto é recusado", () => {
    expect(lerAporte("1500", 1e12)).toBe(1500)
    expect(lerAporte("1500,5", 1e12)).toBe(1500.5)
    expect(lerAporte("", 1e12)).toBe(0)
    expect(lerAporte("-1", 1e12)).toBeNull()
    expect(lerAporte("abc", 1e12)).toBeNull()
    expect(lerAporte("1e13", 1e12)).toBeNull()
    expect(lerAporte("Infinity", 1e12)).toBeNull()
  })
})

describe("Aporte", () => {
  it("busca a rota do aporte com o valor e mostra o plano", async () => {
    mockarApi({ aporte: cheio })
    render(<Aporte aporte={1000} aoMudarAporte={() => {}} />)
    expect(await screen.findByTestId("aporte")).toBeInTheDocument()
    const url = new URL((fetch as unknown as { mock: { calls: [string][] } }).mock.calls[0][0])
    expect(url.pathname).toBe("/api/portfolio-global/aporte")
    expect(url.searchParams.get("aporte")).toBe("1000")
  })

  it("falha da rota mostra o erro com 'Tentar de novo'", async () => {
    mockarApi({}, { aporte: 503 })
    render(<Aporte aporte={0} aoMudarAporte={() => {}} />)
    expect(await screen.findByRole("button", { name: "Tentar de novo" })).toBeInTheDocument()
  })
})
