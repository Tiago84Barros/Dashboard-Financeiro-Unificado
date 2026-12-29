import { render, screen, within } from "@testing-library/react"
import { beforeEach, describe, expect, it, vi } from "vitest"

const { buscar, postar } = vi.hoisted(() => ({ buscar: vi.fn(), postar: vi.fn() }))
vi.mock("@/lib/api", () => ({ buscarJson: buscar, postarJson: postar }))

import type { Numero } from "@/telas/investimentos/imoveis/tipos"
import { CasaFinanciada } from "./CasaFinanciada"
import type { Casa } from "./tipos"

const numero = (rotulo: string, baixo: number | null, troca: Partial<Numero> = {}): Numero => ({
  rotulo, baixo, alto: null, tom: "texto", desatualizado: false, falta: null, nota: null, aviso: null,
  selo: { rotulo: "Estimativa · calculado do contrato · 14/04/2030", tom: "info" }, ...troca,
})
const casa: Casa = {
  id: "c1", nome: "Casa Exemplo", tipo: "Casa", area_m2: 100, compra: { preco: 150_000, data: "2029-10-14" },
  saldo: numero("Saldo devedor", 70_000),
  restantes: { ...numero("Falta para quitar", 7), fim: "2030-11-14", pagas: 5, total: 12 },
  abatido: { ...numero("Dívida já abatida", 50_000), pct: 41.67 },
  financiado: numero("Valor financiado", 120_000),
  saldos: [{ em: "2029-11-14", valor: 120_000, previsto: false }, { em: "2030-04-14", valor: 70_000, previsto: false },
           { em: "2030-11-14", valor: 0, previsto: true }],
  parcelas: [{ em: "2030-03-14", amortizacao: 10_000, juros: 900, outros: null, pago: 9_000 },
             { em: "2030-04-14", amortizacao: 10_000, juros: 800, outros: 100, pago: 10_900 }],
  aviso_parcelas: "Aviso das parcelas.",
  ja_feito: { abatido: 50_000, juros: 5_000, correcao: 0, aviso: "Aviso do contrato." },
  por_ano: [{ ano: 2029, juros: 1_200, amortizacao: 10_000, previsto: false }, { ano: 2030, juros: 5_400, amortizacao: 110_000, previsto: true }],
  custo: { ...numero("Custo mensal de 04/2030", 10_900), detalhes: [] }, custo_partes: [{ chave: "parcela", nome: "Parcela", valor: 10_900 }], destino: [],
  pagos: { series: [{ chave: "parcela", nome: "Parcela" }], meses: [{ mes: "2030-04-01", parcela: 10_900 }], sem_registro: [], aviso: null },
  valor: numero("Valor da casa", 200_000), partes: [{ valor: 200_000, divida: 70_000, sua: 130_000 }],
  lembretes: ["Falta lançar a parcela de 05/2030."],
}
const responder = (troca: Partial<Casa> | null = {}) => buscar.mockImplementation((url: string) => url.includes("/chat/")
  ? Promise.reject(new Error("chat fora do ar"))
  : Promise.resolve({ aviso: "Aviso fixo.", avisos: [], casas: troca ? [{ ...casa, ...troca }] : [] }))
const texto = (el: HTMLElement) => el.textContent?.replace(/\u00a0/g, " ")
const secao = (nome: string) => screen.getByRole("region", { name: nome })
const grupo = (nome: string) => texto(screen.getByRole("group", { name: nome }))

describe("CasaFinanciada", () => {
  beforeEach(() => { buscar.mockReset(); postar.mockReset(); responder() })

  it("responde no alto como o financiamento anda", async () => {
    render(<CasaFinanciada />)
    expect(await screen.findByText("Casa · 100 m²")).toBeInTheDocument()
    expect(grupo("Saldo devedor")).toMatch(/R\$ 70\.000De R\$ 120\.000 financiados/)
    expect(grupo("Falta para quitar")).toMatch(/7 meses7 parcelas · última em 11\/2030/)
    expect(grupo("Dívida já abatida")).toMatch(/R\$ 50\.00041% do valor financiado/)
    expect(screen.queryByText("Falta lançar a parcela de 05/2030.")).not.toBeInTheDocument()
  })

  it("abre a parcela e diz quando o valor não fecha", async () => {
    render(<CasaFinanciada />)
    await screen.findByText("Casa · 100 m²")
    const linhas = within(within(secao("Para onde vai cada parcela")).getByRole("table", { hidden: true })).getAllByRole("row", { hidden: true })
    expect(linhas.slice(1).map(texto)).toEqual([
      "14/03/2030R$ 9.000,00R$ 10.000,00R$ 900,00faltando", "14/04/2030R$ 10.900,00R$ 10.000,00R$ 800,00R$ 100,00"])
    expect(screen.getByRole("img", { name: /130\.000,00 são seus e R\$\s70\.000,00 são dívida/ })).toBeInTheDocument()
  })

  it("sem contrato nem avaliação, esconde os gráficos e diz o que falta", async () => {
    responder({ saldo: numero("Saldo devedor", null, { falta: "Falta: juros do contrato" }), saldos: [], parcelas: [], ja_feito: null, por_ano: [], partes: [],
                restantes: { ...numero("Falta para quitar", null), fim: null, pagas: null, total: null } })
    render(<CasaFinanciada />)
    expect(await screen.findByText(/juros do contrato/)).toBeInTheDocument()
    for (const nome of ["Saldo devedor até a quitação", "Para onde vai cada parcela", "O que as parcelas já fizeram", "Juros e abatimento por ano", "Quanto da casa já é seu"])
      expect(screen.queryByRole("region", { name: nome })).not.toBeInTheDocument()
  })

  it("chat fora do ar não esconde a casa, e a tela não tem formulário", async () => {
    render(<CasaFinanciada />)
    expect(await screen.findByText(/chat fora do ar/)).toBeInTheDocument()
    expect(screen.getByText("Casa Exemplo")).toBeInTheDocument()
    expect(screen.queryByRole("textbox")).not.toBeInTheDocument()
  })

  it("sem casa cadastrada, avisa e não abre o chat", async () => {
    responder(null)
    render(<CasaFinanciada />)
    expect(await screen.findByText("Nenhuma casa cadastrada como moradia.")).toBeInTheDocument()
    expect(buscar).toHaveBeenCalledTimes(1)
  })
})
