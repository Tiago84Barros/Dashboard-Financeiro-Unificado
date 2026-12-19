import { fireEvent, render, screen, within } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { mockarApi, posicoesFixture, posicoesVaziaFixture } from "@/test/investimentos"
import { AnalisePosicoes } from "./AnalisePosicoes"

beforeEach(() => { window.location.hash = "#/investimentos?aba=analise" })
afterEach(() => vi.unstubAllGlobals())

const montar = (corpo: unknown = posicoesFixture) => {
  mockarApi({ posicoes: corpo })
  return render(<AnalisePosicoes />)
}

describe("Análise › Posições da Carteira", () => {
  it("título, legenda com um chip por grupo e linha de total", async () => {
    montar()
    const resumo = await screen.findByText("Mostrar posições")
    expect(resumo.closest("details")).not.toHaveAttribute("open")
    fireEvent.click(resumo)
    expect(resumo.closest("details")).toHaveAttribute("open")
    expect(await screen.findByRole("heading", { name: "🗂️ Posições da Carteira" })).toBeInTheDocument()
    const legenda = screen.getByRole("list", { name: "Legenda por tipo" })
    expect(within(legenda).getAllByRole("listitem")).toHaveLength(4)
    expect(within(legenda).getAllByRole("listitem")[0]).toHaveTextContent("Ações 25,0%")
    expect(screen.getByTestId("pos-total")).toHaveTextContent("Total · 4 ativos")
    expect(screen.getByText(/4 ativos em 4 tipos/)).toBeInTheDocument()
  })

  it("mostra — para dividendos e preço médio ausentes", async () => {
    montar()
    fireEvent.click(await screen.findByText("Mostrar posições"))
    const linha = await screen.findByTestId("pos-AAAA3")
    const celulas = within(linha).getAllByRole("cell")
    expect(celulas[2]).toHaveTextContent("—")
    expect(celulas[3]).toHaveTextContent("—")
    expect(celulas[0]).toHaveTextContent("R$")
  })

  it("preço médio em US$ e tag USD no ativo do exterior; seta pelo sinal", async () => {
    montar()
    fireEvent.click(await screen.findByText("Mostrar posições"))
    const zz = await screen.findByTestId("pos-ZZZZ34")
    expect(zz.textContent).toContain("US$\u00a0480,00")
    expect(zz).toHaveTextContent("USD")
    expect(screen.getByTestId("pos-AAAA3")).toHaveTextContent("▲ 20,0%")
    expect(screen.getByTestId("pos-CCCC11")).toHaveTextContent("▼ 5,0%")
    expect(screen.getByTestId("pos-AAAA3").querySelector("span[style*='width']")).toHaveStyle({ width: "100%" })
  })

  it("rodapé com os pares em negrito e o aviso de fontes ausentes", async () => {
    montar()
    fireEvent.click(await screen.findByText("Mostrar posições"))
    const rodape = await screen.findByTestId("pos-rodape")
    expect(rodape).toHaveTextContent("Valores em R$; ativo em dólar convertido")
    expect(within(rodape).getByText("Valores em R$").tagName).toBe("B")
    expect(rodape).toHaveTextContent('Indisponível agora: corretoras — as células que dependem disso ficam "—".')
  })

  it("sem aviso_ausentes_texto, o rodapé não fala de indisponível", async () => {
    montar({ ...posicoesFixture, tabela: { ...posicoesFixture.tabela!, aviso_ausentes: null, aviso_ausentes_texto: null } })
    expect(await screen.findByTestId("pos-rodape")).not.toHaveTextContent("Indisponível agora")
  })

  it("botão de cards começa desligado; ao clicar mostra classe, cartão enxuto e grava cards=1", async () => {
    montar()
    fireEvent.click(await screen.findByText("Mostrar posições"))
    const botao = await screen.findByRole("button", { name: "Ver posições em cards, por classe" })
    expect(botao).toHaveAttribute("aria-pressed", "false")
    expect(screen.queryByTestId("classe-Ações")).toBeNull()
    fireEvent.click(botao)
    await vi.waitFor(() => expect(botao).toHaveAttribute("aria-pressed", "true"))
    const classe = await screen.findByTestId("classe-Ações")
    expect(classe).toHaveTextContent("1 ativo · R$ 1.200,00 · 25.0% da carteira · Ret. s/ custo ▲ 20.00%")
    const card = screen.getByTestId("card-AAAA3")
    expect(within(card).getAllByTestId("card-metrica").map((m) => m.textContent)).toEqual(
      ["Métrica 1valor 1", "Métrica 6valor 6", "Métrica 8valor 8"])
    const expandir = within(card).getByTestId("card-expandir")
    expect(expandir).toHaveTextContent("Ver tudo (11)")
    expect(expandir).toHaveAttribute("aria-expanded", "false")
    fireEvent.click(expandir)
    expect(within(card).getAllByTestId("card-metrica")).toHaveLength(11)
    expect(expandir).toHaveTextContent("Ver menos")
    fireEvent.click(expandir)
    expect(within(card).getAllByTestId("card-metrica")).toHaveLength(3)
    expect(window.location.hash).toContain("cards=1")
    fireEvent.click(botao)
    await vi.waitFor(() => expect(screen.queryByTestId("classe-Ações")).toBeNull())
  })

  it("Expandir todos abre todos os cartões enxutos e Recolher todos os fecha", async () => {
    montar()
    fireEvent.click(await screen.findByText("Mostrar posições"))
    fireEvent.click(await screen.findByRole("button", { name: "Ver posições em cards, por classe" }))
    const card = await screen.findByTestId("card-AAAA3")
    const todos = screen.getByTestId("expandir-todos")
    expect(todos).toHaveTextContent("Expandir todos")
    fireEvent.click(todos)
    expect(within(card).getAllByTestId("card-metrica")).toHaveLength(11)
    expect(within(card).getByTestId("card-expandir")).toHaveAttribute("aria-expanded", "true")
    expect(todos).toHaveTextContent("Recolher todos")
    fireEvent.click(todos)
    expect(within(card).getAllByTestId("card-metrica")).toHaveLength(3)
  })

  it("card: nome em cima do ticker, selo da classe e ponto de cotação só na métrica de cotação", async () => {
    montar()
    fireEvent.click(await screen.findByText("Mostrar posições"))
    fireEvent.click(await screen.findByRole("button", { name: "Ver posições em cards, por classe" }))
    const card = await screen.findByTestId("card-AAAA3")
    expect(card.querySelector(".truncate")).toHaveTextContent("Empresa AAAA3")
    expect(card.textContent!.indexOf("Empresa AAAA3")).toBeLessThan(card.textContent!.indexOf("Métrica 1"))
    expect(within(card).getByTestId("card-classe")).toHaveTextContent("x")
    expect(within(card).getByTestId("card-classe").className).toContain("uppercase")
    expect(within(card).queryByTestId("card-ponto")).toBeNull()
    fireEvent.click(within(card).getByTestId("card-expandir"))
    const pontos = within(card).getAllByTestId("card-ponto")
    expect(pontos).toHaveLength(1)
    expect(pontos[0].style.background).toContain("var(--cor-positivo)")
    expect(pontos[0].closest("[data-testid=card-metrica]")).toHaveTextContent("Métrica 11")
  })

  it("texto legível: iniciais e selo não usam a cor crua da classe", async () => {
    montar()
    fireEvent.click(await screen.findByText("Mostrar posições"))
    fireEvent.click(await screen.findByRole("button", { name: "Ver posições em cards, por classe" }))
    const card = await screen.findByTestId("card-AAAA3")
    const iniciais = within(card).getByTestId("card-iniciais")
    const selo = within(card).getByTestId("card-classe")
    for (const el of [iniciais, selo]) {
      expect(el.style.color).toBe("var(--texto)")
      expect(el.style.color.toLowerCase()).not.toContain("#4c9be8")
    }
  })

  it("rentabilidade ausente não desenha seta", async () => {
    const f = structuredClone(posicoesFixture)
    Object.assign(f.tabela!.grupos[0].linhas[0], { rentab_pct: null, rentab_seta: null, rentab_texto: null, rentab_tom: null })
    montar(f)
    const linha = await screen.findByTestId("pos-AAAA3")
    expect(linha).not.toHaveTextContent("▲")
    expect(linha).not.toHaveTextContent("▼")
  })

  it("valores nulos viram — sem quebrar", async () => {
    const f = structuredClone(posicoesFixture)
    Object.assign(f.tabela!.grupos[0].linhas[0], { total_investido: null, valor_mercado: null, pct_patrimonio: null, largura_peso: null })
    montar(f)
    expect(await screen.findByTestId("pos-AAAA3")).toHaveTextContent("—")
  })

  it("sem logo, não desenha a imagem", async () => {
    const f = structuredClone(posicoesFixture)
    f.classes[0].cards[0].logo = ""
    montar(f)
    fireEvent.click(await screen.findByRole("button", { name: "Ver posições em cards, por classe" }))
    const card = await screen.findByTestId("card-AAAA3")
    expect(card.querySelector("img")).toBeNull()
    expect(card).toHaveTextContent("AAAA3")
  })

  it("logo some se a imagem falhar; iniciais ficam", async () => {
    montar()
    fireEvent.click(await screen.findByText("Mostrar posições"))
    fireEvent.click(await screen.findByRole("button", { name: "Ver posições em cards, por classe" }))
    const card = await screen.findByTestId("card-AAAA3")
    const img = card.querySelector("img")!
    expect(img.getAttribute("src")).toBe("https://exemplo.invalid/logos/AAAA3.png")
    fireEvent.error(img)
    expect(img.style.display).toBe("none")
    expect(card).toHaveTextContent("AAAA3")
  })

  it("tem_posicoes falso não desenha a seção", async () => {
    montar(posicoesVaziaFixture)
    await vi.waitFor(() => expect(screen.queryByRole("status")).toBeNull())
    expect(vi.mocked(fetch)).toHaveBeenCalledTimes(1)
    expect(screen.queryByRole("heading", { name: "🗂️ Posições da Carteira" })).toBeNull()
    expect(screen.queryByRole("alert")).toBeNull()
    expect(screen.queryByRole("table")).toBeNull()
  })
})
