import { render, screen } from "@testing-library/react"
import { describe, expect, it, vi } from "vitest"
import { cartaoSintetica as c } from "@/test/controle_financeiro"
import { CartaoGraficos } from "./CartaoGraficos"
import { fatiasRosca } from "./cartaoRosca"

// jsdom não mede layout: o ResponsiveContainer vira um contêiner de tamanho fixo.
vi.mock("recharts", async (original) => {
  const { comContainerFixo } = await import("@/test/recharts")
  return comContainerFixo(await original<typeof import("recharts")>())
})

describe("fatiasRosca", () => {
  it("até 7 categorias vão inteiras", () => {
    expect(fatiasRosca(c.categorias.slice(0, 7))).toHaveLength(7)
  })
  it("com mais de 7: as 6 maiores e Outros com a soma do resto", () => {
    const f = fatiasRosca(c.categorias)
    expect(f).toHaveLength(7)
    expect(f[6].nome).toBe("Outros")
    const resto = c.categorias.slice(6).reduce((s, x) => s + (x.total ?? 0), 0)
    expect(f[6].valor).toBe(resto)
  })
  it("categoria sem total fica de fora (não vira zero)", () => {
    const f = fatiasRosca([{ ...c.categorias[0], total: null }, c.categorias[1]])
    expect(f.map((x) => x.nome)).toEqual([c.categorias[1].categoria])
  })
})

describe("CartaoGraficos", () => {
  it("desenha os três gráficos", () => {
    render(<CartaoGraficos categorias={c.categorias} estabelecimentos={c.estabelecimentos} />)
    expect(screen.getByRole("img", { name: "Distribuição dos gastos por categoria" })).toBeTruthy()
    expect(screen.getByRole("img", { name: "Categorias que mais pesaram na fatura" })).toBeTruthy()
    expect(screen.getByRole("img", { name: "Maiores gastos por estabelecimento" })).toBeTruthy()
  })
  it("sem dados: um texto por gráfico, sem gráfico vazio", () => {
    render(<CartaoGraficos categorias={[]} estabelecimentos={[]} />)
    expect(screen.getByText("Sem compras reais no filtro atual.")).toBeTruthy()
    expect(screen.getByText("Sem categorias de consumo para exibir.")).toBeTruthy()
    expect(screen.getByText("Sem estabelecimentos de compra para exibir.")).toBeTruthy()
    expect(screen.queryByRole("img")).toBeNull()
  })
})
