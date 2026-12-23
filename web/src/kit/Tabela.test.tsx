import { fireEvent, render, screen } from "@testing-library/react"
import { describe, expect, it } from "vitest"
import { moeda } from "@/lib/format"
import { Tabela, type Coluna } from "./Tabela"

interface L { id: string; nome: string; valor: number | null }
const linhas: L[] = [
  { id: "a", nome: "Alfa", valor: 30 },
  { id: "b", nome: "Beta", valor: null },
  { id: "c", nome: "Gama", valor: 10 },
]
const colunas: Coluna<L>[] = [
  { chave: "nome", rotulo: "Nome", valor: (l) => l.nome },
  { chave: "valor", rotulo: "Valor", valor: (l) => l.valor, formatar: (v) => moeda(v as number | null) },
]
const ordem = () => screen.getAllByTestId(/^linha-[abc]$/).map((e) => e.getAttribute("data-testid"))
const n = (s: string | null) => (s ?? "").replace(/ /g, " ")

describe("Tabela", () => {
  it("formata com pt-BR e mostra N/D para nulo", () => {
    render(<Tabela rotulo="t" colunas={colunas} linhas={linhas} idLinha={(l) => l.id} />)
    expect(n(screen.getByTestId("linha-a").textContent)).toContain("R$ 30,00")
    expect(screen.getByTestId("linha-b").textContent).toContain("N/D")
  })
  it("título que quebra em duas linhas segue o alinhamento da coluna", () => {
    render(<Tabela rotulo="t" colunas={colunas} linhas={linhas} idLinha={(l) => l.id} />)
    expect(screen.getByRole("button", { name: "Valor" }).style.textAlign).toBe("inherit")
  })
  it("clicar no cabeçalho ordena asc e depois desc, com nulo sempre por último", () => {
    render(<Tabela rotulo="t" colunas={colunas} linhas={linhas} idLinha={(l) => l.id} />)
    fireEvent.click(screen.getByRole("button", { name: "Valor" }))
    expect(ordem()).toEqual(["linha-c", "linha-a", "linha-b"])
    expect(screen.getByRole("columnheader", { name: "Valor" }).getAttribute("aria-sort")).toBe("ascending")
    fireEvent.click(screen.getByRole("button", { name: "Valor" }))
    expect(ordem()).toEqual(["linha-a", "linha-c", "linha-b"])
    expect(screen.getByRole("columnheader", { name: "Valor" }).getAttribute("aria-sort")).toBe("descending")
  })
  it("texto ordena em pt-BR", () => {
    render(<Tabela rotulo="t" colunas={colunas} linhas={linhas} idLinha={(l) => l.id}
                   ordemInicial={{ chave: "nome", sentido: "desc" }} />)
    expect(ordem()).toEqual(["linha-c", "linha-b", "linha-a"])
  })
  it("mostra o total que a API mandou, sem calcular", () => {
    render(<Tabela rotulo="t" colunas={colunas} linhas={linhas} idLinha={(l) => l.id}
                   total={{ nome: "Total", valor: 999 }} />)
    expect(n(screen.getByTestId("linha-total").textContent)).toContain("R$ 999,00")
  })
  it("coluna chamada 'constructor' não herda do protótipo no total", () => {
    const cols = [...colunas, { chave: "constructor", rotulo: "Ctor", valor: () => "x" }]
    render(<Tabela rotulo="t" colunas={cols} linhas={linhas} idLinha={(l) => l.id} total={{ nome: "Total" }} />)
    const tds = screen.getByTestId("linha-total").querySelectorAll("td")
    expect(tds[tds.length - 1].textContent).toBe("")
  })
  it("coluna numérica alinha à direita mesmo com valor nulo na 1ª linha", () => {
    const comNuloPrimeiro: L[] = [
      { id: "a", nome: "Alfa", valor: null },
      { id: "b", nome: "Beta", valor: 20 },
    ]
    render(<Tabela rotulo="t" colunas={colunas} linhas={comNuloPrimeiro} idLinha={(l) => l.id}
                   total={{ nome: "Total", valor: 20 }} />)
    expect(screen.getByRole("columnheader", { name: "Valor" }).className).toContain("text-right")
    expect(screen.getByRole("columnheader", { name: "Nome" }).className).toContain("text-left")
    const celulaA = screen.getByTestId("linha-a").querySelectorAll("td")[1]
    const celulaB = screen.getByTestId("linha-b").querySelectorAll("td")[1]
    const celulaTotal = screen.getByTestId("linha-total").querySelectorAll("td")[1]
    for (const td of [celulaA, celulaB, celulaTotal]) expect(td.className).toContain("text-right")
  })
  it("sem linhas diz que não há linhas", () => {
    render(<Tabela rotulo="t" colunas={colunas} linhas={[]} idLinha={(l: L) => l.id} />)
    expect(screen.getByText("Sem linhas para mostrar.")).toBeInTheDocument()
  })
})
