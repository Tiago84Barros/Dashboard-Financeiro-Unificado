import { act, fireEvent, render, screen, within } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { mockarApi } from "@/test/cnpj"
import { DocumentacaoApp } from "./DocumentacaoApp"
import type { DetalheEtapa, Documentacao } from "./tipos"

// Conteúdo 100% sintético: a tela só desenha o que a API manda.
const detalhe = (n: string): DetalheEtapa => ({
  titulo: `Título ${n}`, objetivo: `Objetivo ${n}`, dados: `Dados ${n}`, formula: `x = ${n} + 1`,
  exemplo: `Exemplo ${n}`, interpretacao: `Leitura ${n}`, impacto: `Impacto ${n}`, limitacao: `Limite ${n}`,
})

const doc: Documentacao = {
  intro_fluxo: "Clique numa etapa.",
  abas: [
    { rotulo: "Visão geral do app", tipo: "visao_geral" },
    { rotulo: "Fluxo Alfa", tipo: "fluxo", fluxo: {
      chave: "alfa", titulo: "Fluxo Alfa", subtitulo: "Como a Alfa anda.", notas: ["Nota da Alfa."], padrao: "b",
      etapas: [
        { id: "a", rotulo: "Entrada", camada: "Dados", detalhe: detalhe("A") },
        { id: "b", rotulo: "Conta", camada: "Regra", detalhe: detalhe("B") },
        { id: "c", rotulo: "Saída", camada: "Tela", detalhe: detalhe("C") },
      ] } },
    { rotulo: "Indicadores", tipo: "indicadores" },
  ],
  indicadores: {
    titulo: "Dicionário", intro: "Os indicadores.", grupos: ["Todos", "Grupo Um", "Grupo Dois"],
    itens: [
      { grupo: "Grupo Um", indicador: "Indicador Um", o_que_mede: "Mede um", importancia: "Pesa um", leitura: "Lê um", autores: "Autor Um", tom: "positivo" },
      { grupo: "Grupo Dois", indicador: "Indicador Dois", o_que_mede: "Mede dois", importancia: "Pesa dois", leitura: "Lê dois", autores: "Autor Dois", tom: "invest" },
    ],
    demonstracoes: [{ demonstracao: "Demonstração Teste", componentes: "Partes", importancia: "Serve", cuidados: "Cuidado" }],
    autores: [{ autor: "Autor Teste", texto: "Texto do autor." }],
    nota_autores: "Nota final dos autores.",
  },
}

const visao = (tema: string) => ({ tema, html: `<html><body>pagina ${tema}</body></html>` })

beforeEach(() => {
  window.location.hash = "#/configuracoes?aba=documentacao"
  document.documentElement.classList.remove("dark")
})
afterEach(() => {
  vi.unstubAllGlobals()
  document.documentElement.classList.remove("dark")
})

describe("Documentação", () => {
  it("abre na Visão geral com as subabas na ordem da API e o HTML num iframe isolado", async () => {
    const api = mockarApi({ documentacao: doc, "visao-geral": visao("light") })
    render(<DocumentacaoApp />)
    const sub = await screen.findAllByRole("tab")
    expect(sub.map((a) => a.textContent)).toEqual(["Visão geral do app", "Fluxo Alfa", "Indicadores"])
    const quadro = await screen.findByTitle("Visão geral do app")
    expect(quadro.getAttribute("sandbox")).toBe("")
    expect(quadro.getAttribute("srcdoc")).toContain("pagina light")
    expect(api.ultima("documentacao")?.pathname).toBe("/api/configuracoes/documentacao")
    expect(api.ultima("visao-geral")?.searchParams.get("tema")).toBe("light")
  })

  it("a Visão geral segue o tema escuro e troca quando o tema muda", async () => {
    document.documentElement.classList.add("dark")
    const api = mockarApi({ documentacao: doc, "visao-geral": visao("dark") })
    render(<DocumentacaoApp />)
    await screen.findByTitle("Visão geral do app")
    expect(api.ultima("visao-geral")?.searchParams.get("tema")).toBe("dark")
    await act(async () => { document.documentElement.classList.remove("dark") })
    await vi.waitFor(() => expect(api.ultima("visao-geral")?.searchParams.get("tema")).toBe("light"))
  })

  it("fluxo abre na etapa padrão e troca o painel ao clicar noutra etapa", async () => {
    mockarApi({ documentacao: doc, "visao-geral": visao("light") })
    render(<DocumentacaoApp />)
    fireEvent.click(await screen.findByRole("tab", { name: "Fluxo Alfa" }))
    const painel = await screen.findByTestId("doc-etapa")
    expect(screen.getByText(/Como a Alfa anda\. Clique numa etapa\./)).toBeInTheDocument()
    expect(within(painel).getByRole("heading", { name: "Título B" })).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Regra: Conta" })).toHaveAttribute("aria-pressed", "true")
    for (const t of ["Objetivo B", "Dados B", "x = B + 1", "Exemplo B", "Leitura B", "Impacto B", "Limite B", "Nota da Alfa."])
      expect(within(painel).getByText(t)).toBeInTheDocument()
    fireEvent.click(screen.getByRole("button", { name: "Tela: Saída" }))
    expect(within(screen.getByTestId("doc-etapa")).getByRole("heading", { name: "Título C" })).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Regra: Conta" })).toHaveAttribute("aria-pressed", "false")
  })

  it("indicadores filtram por grupo e mostram demonstrações, autores e a nota", async () => {
    mockarApi({ documentacao: doc, "visao-geral": visao("light") })
    render(<DocumentacaoApp />)
    fireEvent.click(await screen.findByRole("tab", { name: "Indicadores" }))
    expect(await screen.findAllByTestId("doc-indicador")).toHaveLength(2)
    expect(screen.getAllByTestId("doc-indicador")[1].style.borderTop).toContain("var(--cor-invest)")
    fireEvent.click(within(screen.getByRole("group", { name: "Grupo" })).getByRole("button", { name: "Grupo Dois" }))
    const cards = screen.getAllByTestId("doc-indicador")
    expect(cards).toHaveLength(1)
    expect(cards[0].textContent).toContain("Indicador Dois")
    for (const t of ["Demonstração Teste", "Autor Teste", "Texto do autor.", "Nota final dos autores."])
      expect(screen.getByText(t)).toBeInTheDocument()
  })

  it("API fora do ar mostra o erro com nova tentativa", async () => {
    mockarApi({})
    render(<DocumentacaoApp />)
    expect(await screen.findByRole("alert")).toHaveTextContent("Não foi possível carregar")
  })
})
