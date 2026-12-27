import { cleanup, fireEvent, render, screen } from "@testing-library/react"
import { afterEach, describe, expect, it } from "vitest"
import { colunaNumerica, medidasDaTabela, trechosDaResposta } from "./tabelaDaResposta"
import { TextoResposta } from "./TextoResposta"

const RESPOSTA = `**Resumo:** quatro fundos.

### Comparação

| Fundo | DY | P/VP |
|---|---:|---:|
| **AAAA11** | 12,5% | 0,95x |
| BBBB11 | 10,0% | 1,02x |
| CCCC11 | não divulgado | 1,10x |
| DDDD11 | 9,1% | 0,88x |

Fontes: dados de teste.`

afterEach(cleanup)

describe("TextoResposta", () => {
  it("desenha título, tabela de verdade e gráfico, sem marcas de markdown", () => {
    const { container } = render(<TextoResposta texto={RESPOSTA} />)
    expect(screen.getByRole("heading", { name: "Comparação" })).toBeTruthy()
    expect(screen.getAllByRole("columnheader")).toHaveLength(3)
    expect(screen.getByRole("cell", { name: "não divulgado" })).toBeTruthy()
    const rotulo = screen.getByRole("img").getAttribute("aria-label") ?? ""
    expect(rotulo).toContain("AAAA11 12,5%")
    expect(rotulo).not.toContain("CCCC11")
    expect(container.textContent).not.toContain("|---")
    expect(container.textContent).not.toContain("**")
  })

  it("troca a medida do gráfico", () => {
    render(<TextoResposta texto={RESPOSTA} />)
    fireEvent.click(screen.getByRole("button", { name: "P/VP" }))
    expect(screen.getByRole("img").getAttribute("aria-label")).toContain("CCCC11 1,10x")
  })

  it("texto sem tabela não ganha tabela nem gráfico", () => {
    render(<TextoResposta texto="Só uma frase." />)
    expect(screen.queryByRole("table")).toBeNull()
    expect(screen.queryByRole("img")).toBeNull()
  })
})

describe("leitura da resposta", () => {
  it("separa texto, título e tabela na ordem", () => {
    expect(trechosDaResposta(RESPOSTA).map((t) => t.tipo)).toEqual(["texto", "titulo", "tabela", "texto"])
  })

  const tabela = (nome: string, valores: string[]) => ({
    cabecalho: ["Fundo", nome], linhas: valores.map((v, i) => [`F${i}`, v]),
  })

  it("não faz gráfico de unidades misturadas, negativos ou anos", () => {
    expect(medidasDaTabela(tabela("Valor", ["10%", "R$ 20", "30%"]))).toEqual([])
    expect(medidasDaTabela(tabela("Retorno", ["10%", "-5%", "3%"]))).toEqual([])
    expect(medidasDaTabela(tabela("Ano", ["2022", "2023", "2024"]))).toEqual([])
  })

  it("não faz gráfico de número em formato americano ou ambíguo", () => {
    for (const v of [
      ["US$ 1,000.00", "US$ 500.00", "US$ 250.00"], ["1,000", "500", "250"],
      ["1,000,000", "2,000,000", "3,000,000"], ["12,5%", "9.1%", "10,0%"], ["1.000", "500.00", "250.00"],
    ]) {
      expect(medidasDaTabela(tabela("Valor", v))).toEqual([])
      expect(colunaNumerica(tabela("Valor", v), 1)).toBe(true)
    }
  })

  it("lê milhar e centavos em português", () => {
    const [m] = medidasDaTabela(tabela("Valor", ["R$ 1.234,56", "R$ 500,00", "R$ 0,125"]))
    expect(m.barras.map((b) => b.valor)).toEqual([1234.56, 500, 0.125])
  })

  it("deixa a linha de total fora das barras", () => {
    const t = tabela("Peso", ["10%", "20%", "30%"])
    t.linhas.push(["Total", "60%"])
    expect(medidasDaTabela(t)[0].barras.map((b) => b.rotulo)).toEqual(["F0", "F1", "F2"])
  })
})
