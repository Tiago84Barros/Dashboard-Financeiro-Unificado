import { render, screen, within } from "@testing-library/react"
import { beforeAll, describe, expect, it, vi } from "vitest"
import { ExplicacaoCarteira } from "./ExplicacaoCarteira"
import type { ExplicacaoFii, FundoExplicado } from "./tipos"

// Dados 100% sintéticos (repositório público): códigos, nomes e números inventados.
const fundo = (posicao: number, ticker: string, meses: number): FundoExplicado => ({
  posicao, ticker, nome: `Fundo ${ticker}`, tipo_rotulo: "Dívida", resumo: `Resumo de ${ticker}.`,
  razoes: [
    { chave: "dividendo", rotulo: "Dividendo em 12 meses", valor: "12,0%", texto: "Acima do comum.", posicao: 0.6, marca: 0.4, marca_rotulo: "comum 10,0%" },
    { chave: "preco", rotulo: "Preço", valor: "R$ 90 por R$ 100", texto: "Mais barato do que tem.", posicao: 1.4, marca: 0.8, marca_rotulo: "R$ 100" },
    { chave: "regularidade", rotulo: "Pagamentos", valor: `${meses} de 12`, texto: "Pagou.", posicao: meses / 12, marca: null, marca_rotulo: null },
    { chave: "negociacao", rotulo: "Negociação", valor: "R$ 2 milhões", texto: "Por dia.", posicao: null, marca: null, marca_rotulo: null },
  ],
})

const e: ExplicacaoFii = {
  caminho: [
    { titulo: "Dá para analisar?", texto: "Tem histórico.", restam: 40, sairam: 60 },
    { titulo: "Os maiores", texto: "Do que mais paga para o que menos paga.", restam: 2, sairam: 38 },
  ],
  mapa: [
    { ticker: "SINT0011", nome: "Um", dy_12m: 0.12, pvp: 0.9, tipo_rotulo: "Dívida", escolhido: true },
    { ticker: "SINT0022", nome: "Dois", dy_12m: 0.09, pvp: 1, tipo_rotulo: "Imóveis", escolhido: false },
  ],
  fundos: [fundo(1, "SINT0011", 12), fundo(2, "SINT0033", 11)],
  tipos: [{ tipo: "papel", rotulo: "Dívida", texto: "emprestam dinheiro", fundos: 2, tickers: ["SINT0011", "SINT0033"] }],
  quase: [{ ticker: "SINT0022", nome: "Dois", dy_12m: 0.09, pvp: 1, tipo_rotulo: "Imóveis", motivo: "paga_menos", texto: "Paga menos que os escolhidos." }],
  como_ler_o_mapa: "Mais alto paga mais.", peneira_rigorosa: "A peneira rigorosa pede mais.",
  dividendo_comum: 0.1, dividendo_limite: 0.15, preco_limite: 1.15,
}

beforeAll(() => {
  vi.stubGlobal("ResizeObserver", class { observe() {} unobserve() {} disconnect() {} })
})

describe("Por que cada fundo entrou", () => {
  it("mostra o caminho com quantos restam e quantos saíram", () => {
    render(<ExplicacaoCarteira e={e} />)
    const passos = within(screen.getByRole("region", { name: "O caminho até a carteira" })).getAllByRole("listitem")
    expect(passos).toHaveLength(2)
    expect(passos[0]).toHaveTextContent("40 fundos (60 saíram)")
    expect(passos[1]).toHaveTextContent("2 fundos (38 saíram)")
  })

  it("dá um cartão a cada fundo, com as razões e um quadrado cheio por mês pago", () => {
    render(<ExplicacaoCarteira e={e} />)
    const cartao = screen.getByTestId("porque-SINT0033")
    expect(cartao).toHaveTextContent("Resumo de SINT0033.")
    expect(cartao).toHaveTextContent("11 de 12")
    const quadrados = [...cartao.querySelectorAll<HTMLElement>("span.flex-1")]
    expect(quadrados).toHaveLength(12)
    expect(quadrados.filter((q) => q.style.background.includes("--cor-info"))).toHaveLength(11)
  })

  it("prende a bolinha dentro da trilha quando o valor passa do fim", () => {
    render(<ExplicacaoCarteira e={e} />)
    const bolinhas = [...screen.getByTestId("porque-SINT0011").querySelectorAll<HTMLElement>(".rounded-full")]
    expect(bolinhas.map((b) => b.style.left)).toEqual(["60%", "100%"])
  })

  it("tem o mapa, a mistura de tipos e quem quase entrou, com o motivo", () => {
    render(<ExplicacaoCarteira e={e} />)
    expect(screen.getByRole("img", { name: /Dividendo e preço/ })).toBeInTheDocument()
    expect(screen.getByRole("region", { name: "A mistura de tipos" })).toHaveTextContent("Dívida: 2 fundos")
    const quase = screen.getByRole("region", { name: "Quem quase entrou" })
    expect(quase).toHaveTextContent("A peneira rigorosa pede mais.")
    expect(quase).toHaveTextContent("SINT0022 (Imóveis, paga 9,0%): Paga menos que os escolhidos.")
  })

  it("sem nenhum fundo escolhido, fica só o caminho", () => {
    render(<ExplicacaoCarteira e={{ ...e, fundos: [], tipos: [], quase: [] }} />)
    expect(screen.getByRole("region", { name: "O caminho até a carteira" })).toBeInTheDocument()
    expect(screen.queryByRole("region", { name: "Por que cada fundo entrou" })).toBeNull()
    expect(screen.queryByRole("img")).toBeNull()
  })
})
