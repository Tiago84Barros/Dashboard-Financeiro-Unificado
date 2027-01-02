import { fireEvent, render, screen, within } from "@testing-library/react"
import { useState } from "react"
import { describe, expect, it, vi } from "vitest"
import { SafrasVisual } from "./SafrasVisual"
import type { TabelaB3 } from "./tipos"

const col = (chave: string, casas: number | null = 1) => ({ chave, rotulo: chave, casas, ajuda: null })
const tabela: TabelaB3 = {
  colunas: [col("Safra", null), col("Rota líquida (%)"), col("Rota − Selic (pp)"), col("Selic (%)"), col("Custo do giro (pp)"), col("Ações", 0)],
  linhas: [
    { Safra: 2020, "Rota líquida (%)": 150, "Rota − Selic (pp)": 148, "Selic (%)": 2, "Custo do giro (pp)": 0.5, "Ações": 9 },
    { Safra: 2021, "Rota líquida (%)": -7.5, "Rota − Selic (pp)": -14, "Selic (%)": 6.5, "Custo do giro (pp)": 0.2, "Ações": 8 },
    { Safra: 2022, "Rota líquida (%)": 10, "Rota − Selic (pp)": null, "Selic (%)": null, "Custo do giro (pp)": null, "Ações": null },
  ],
}
const cores = { "Rota de valor": "#f97316", Selic: "#f6c90e" }

function Montada({ aoApontar = () => {} }: { aoApontar?: (s: string | null) => void }) {
  const [aberta, setAberta] = useState<string | null>(null)
  return <SafrasVisual rotulo="Safras" tabela={tabela} cores={cores} aberta={aberta} aoAbrir={setAberta} aoApontar={aoApontar} />
}
const anos = () => screen.getAllByRole("button", { name: /^Safra \d/ }).map((b) => b.textContent?.replace("▶", ""))

describe("SafrasVisual", () => {
  it("mantém todas as colunas e valores, com sinal nas diferenças e traço no que falta", () => {
    render(<Montada />)
    expect(screen.getAllByRole("columnheader")).toHaveLength(tabela.colunas.length)
    const bom = within(screen.getByTestId("safra-2020"))
    for (const t of ["150,0", "+148,0", "2,0", "0,5", "9"]) expect(bom.getByText(t)).toBeInTheDocument()
    expect(within(screen.getByTestId("safra-2021")).getByText("-14,0")).toBeInTheDocument()
    expect(within(screen.getByTestId("safra-2022")).getAllByText("—")).toHaveLength(4)
  })

  it("ordena pelo título da coluna e deixa o que falta no fim nos dois sentidos", () => {
    render(<Montada />)
    expect(anos()).toEqual(["2020", "2021", "2022"])
    const titulo = screen.getByRole("button", { name: /Rota − Selic/ })
    fireEvent.click(titulo)
    expect(anos()).toEqual(["2020", "2021", "2022"])
    fireEvent.click(titulo)
    expect(anos()).toEqual(["2021", "2020", "2022"])
    expect(screen.getByRole("columnheader", { name: /Rota − Selic/ })).toHaveAttribute("aria-sort", "ascending")
  })

  it("abre a safra com as séries da maior para a menor e fecha no segundo clique", () => {
    render(<Montada />)
    const botao = screen.getByRole("button", { name: "Safra 2021" })
    fireEvent.click(botao)
    expect(botao).toHaveAttribute("aria-expanded", "true")
    const itens = within(screen.getByRole("list", { name: "Quem rendeu mais na safra de 2021" })).getAllByRole("listitem")
    expect(itens.map((i) => i.textContent)).toEqual(["1ºSelic6,5%", "2ºRota de valor-7,5%"])
    fireEvent.click(screen.getByTestId("safra-2021"))
    expect(screen.queryByRole("list")).toBeNull()
  })

  it("avisa a safra apontada pelo mouse e pelo teclado", () => {
    const aoApontar = vi.fn()
    render(<Montada aoApontar={aoApontar} />)
    fireEvent.mouseEnter(screen.getByTestId("safra-2020"))
    expect(aoApontar).toHaveBeenLastCalledWith("2020")
    fireEvent.mouseLeave(screen.getByRole("table"))
    expect(aoApontar).toHaveBeenLastCalledWith(null)
    fireEvent.focus(screen.getByRole("button", { name: "Safra 2022" }))
    expect(aoApontar).toHaveBeenLastCalledWith("2022")
  })
})
