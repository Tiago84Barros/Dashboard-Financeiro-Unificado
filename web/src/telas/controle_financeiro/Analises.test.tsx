import { cloneElement, isValidElement, type ReactElement } from "react"
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { analisesSintetica, mockarApi } from "@/test/controle_financeiro"
import { Analises } from "./Analises"
import type { Analises as Dados } from "./tipos"

// jsdom não mede layout: o ResponsiveContainer vira um contêiner de tamanho fixo.
vi.mock("recharts", async (original) => {
  const recharts = await original<typeof import("recharts")>()
  return {
    ...recharts,
    ResponsiveContainer: ({ children }: { children: ReactElement }) =>
      isValidElement(children) ? cloneElement(children as ReactElement<{ width?: number; height?: number }>, { width: 640, height: 300 }) : null,
  }
})

const n = (s: string | null) => (s ?? "").replace(/ /g, " ")
const com = (resto: Partial<Dados>): Dados => ({ ...analisesSintetica, ...resto })

/** Abre a tela; por padrão também abre as tabelas de valores, que começam escondidas. */
async function abrir(dados: Dados, { valores = true } = {}) {
  const api = mockarApi({ analises: dados })
  render(<Analises ano={2026} mes={12} />)
  await screen.findByTestId("kpi-poupanca")
  if (valores) for (const b of screen.queryAllByRole("button", { name: "Mostrar valores" })) fireEvent.click(b)
  return api
}

beforeEach(() => { window.location.hash = "#/controle_financeiro?aba=analises" })
afterEach(() => vi.unstubAllGlobals())

describe("aba Análises do Controle Financeiro", () => {
  it("busca o mês pedido, sem anos quando a URL não traz", async () => {
    const api = await abrir(analisesSintetica)
    const u = api.ultima("analises")!
    expect(u.searchParams.get("ano")).toBe("2026")
    expect(u.searchParams.get("mes")).toBe("12")
    expect(u.searchParams.has("ano_categorias")).toBe(false)
    expect(u.searchParams.has("ano_cartao")).toBe(false)
  })

  it("mostra o selo da fonte que a API manda, inclusive o de contingência", async () => {
    await abrir(com({ meta: { fonte_rotulo: "Fallback (mock)", fonte_tom: "alerta" } }))
    expect(screen.getByText("Fallback (mock)")).toBeTruthy()
  })

  it("mostra os 4 KPIs com o texto e a cor do tom que vêm da API", async () => {
    await abrir(analisesSintetica)
    const poupanca = screen.getByTestId("kpi-poupanca")
    expect(poupanca.textContent).toContain("Taxa de Poupança")
    expect(poupanca.textContent).toContain("20,00%")
    expect(n(poupanca.textContent)).toContain("(Sobra do mês R$ 600,00 + aportes R$ 400,00) / renda")
    expect(poupanca.innerHTML).toContain("var(--cor-alerta)")
    const dia = screen.getByTestId("kpi-despesa-dia")
    expect(dia.textContent).toContain("Despesa Média / Dia")
    expect(n(dia.textContent)).toContain("R$ 200,02")
    expect(dia.textContent).toContain("Baseado em 30 dias · 12 lançamentos")
    const maior = screen.getByTestId("kpi-maior-categoria")
    expect(maior.textContent).toContain("Moradia")
    expect(n(maior.textContent)).toContain("R$ 3.000,00 (75% do orçamento)")
    expect(maior.innerHTML).toContain("var(--cor-alerta)")
    const saldo = screen.getByTestId("kpi-saldo")
    expect(saldo.textContent).toContain("Saldo Acumulado")
    expect(n(saldo.textContent)).toContain("R$ 4.000,00")
    expect(saldo.innerHTML).toContain("var(--cor-positivo)")
  })

  it("poupança nula mostra N/D e o texto da API, nunca 0%", async () => {
    await abrir(com({ kpis: { ...analisesSintetica.kpis, poupanca: { valor: null, tom: "info", descricao: "Aportes do mês indisponíveis: taxa não calculada." } } }))
    const k = screen.getByTestId("kpi-poupanca")
    expect(k.textContent).toContain("N/D")
    expect(k.textContent).not.toContain("0,00%")
    expect(k.textContent).toContain("Aportes do mês indisponíveis: taxa não calculada.")
    expect(k.innerHTML).toContain("var(--cor-info)")
  })

  it("maior categoria sem nome mostra N/D", async () => {
    await abrir(com({ kpis: { ...analisesSintetica.kpis, maior_categoria: { nome: null, valor: null, descricao: "Sem dados.", tom: "info" } } }))
    expect(screen.getByTestId("kpi-maior-categoria").textContent).toContain("N/D")
  })

  it("categorias do ano: rosca, barras e tabela com todas as categorias e % do total", async () => {
    vi.stubGlobal("matchMedia", () => ({ matches: true, addEventListener: vi.fn(), removeEventListener: vi.fn() }))
    await abrir(analisesSintetica)
    const pizza = screen.getByRole("img", { name: "Distribuição de despesas por categoria" })
    const barras = screen.getByRole("img", { name: "Despesas por categoria (anual)" })
    const cores = Array.from(pizza.querySelectorAll(".recharts-sector"), el => el.getAttribute("fill"))
    expect(cores).toHaveLength(analisesSintetica.categorias_ano.grafico.length)
    expect(Array.from(barras.querySelectorAll(".recharts-bar-rectangle path"), el => el.getAttribute("fill"))).toEqual(cores)
    const tabela = screen.getByRole("table", { name: "Despesas por categoria no ano" })
    for (const cab of ["Categoria", "Gasto (R$)", "% do total"]) {
      expect(within(tabela).getByRole("button", { name: cab })).toBeInTheDocument()
    }
    const moradia = within(tabela).getByTestId("linha-Moradia")
    expect(n(moradia.textContent)).toContain("R$ 36.000,00")
    expect(moradia.textContent).toContain("60,0%")
    expect(within(tabela).getByTestId("linha-Lazer").textContent).toContain("10,0%")
    // "Outros" só existe no gráfico; a tabela traz o detalhe.
    expect(within(tabela).queryByTestId("linha-Outros")).not.toBeInTheDocument()
  })

  it("% do total nulo mostra N/D", async () => {
    await abrir(com({ categorias_ano: { ...analisesSintetica.categorias_ano, itens: [{ nome: "Moradia", gasto: 0, pct_total: null }] } }))
    expect(within(screen.getByTestId("linha-Moradia")).getByText("N/D")).toBeInTheDocument()
  })

  it("sem categorias e sem aviso: 'Sem despesas registradas em AAAA.'", async () => {
    await abrir(com({ categorias_ano: { ...analisesSintetica.categorias_ano, itens: [], grafico: [] } }))
    expect(screen.getByText("Sem despesas registradas em 2026.")).toBeInTheDocument()
  })

  it("categorias indisponíveis: não conclui 'sem despesas'", async () => {
    await abrir(com({
      categorias_ano: { ...analisesSintetica.categorias_ano, itens: [], grafico: [], indisponivel: true },
      avisos: ["Fonte indisponível: gastos por categoria de 2026 (RuntimeError)."],
    }))
    expect(screen.queryByText(/Sem despesas registradas/)).not.toBeInTheDocument()
    expect(screen.getByText(/Não foi possível confirmar as despesas de 2026/)).toBeInTheDocument()
    expect(screen.getByText(/Fonte indisponível: gastos por categoria de 2026/)).toBeInTheDocument()
  })

  it("outra fonte falha, mas as categorias estão vazias de verdade: continua 'Sem despesas'", async () => {
    await abrir(com({
      categorias_ano: { ...analisesSintetica.categorias_ano, itens: [], grafico: [] },
      avisos: ["Fonte indisponível: gastos de cartão de 2026 (RuntimeError)."],
    }))
    expect(screen.getByText("Sem despesas registradas em 2026.")).toBeInTheDocument()
    expect(screen.queryByText(/Não foi possível confirmar as despesas/)).not.toBeInTheDocument()
  })

  it("comparativo: gráfico e tabela com os anos", async () => {
    await abrir(analisesSintetica)
    expect(screen.getByRole("img", { name: "Comparativo ano a ano" })).toBeInTheDocument()
    const tabela = screen.getByRole("table", { name: "Comparativo ano a ano" })
    const cabecalhos = within(tabela).getAllByRole("columnheader").map((c) => c.textContent?.trim())
    expect(cabecalhos.slice(0, 4)).toEqual(["Ano", "Receitas", "Despesas", "Investimentos"])
    const l = within(tabela).getByTestId("linha-2026")
    expect(l.textContent).toContain("2026")
    expect(n(l.textContent)).toContain("R$ 120.000,00")
    expect(n(l.textContent)).toContain("R$ 15.000,50")
    expect(n(l.textContent)).toContain("R$ 80.000,00")
  })

  it("comparativo com valor nulo mostra N/D, não R$ 0,00", async () => {
    await abrir(com({ comparativo: { aviso: null, anos: [
      { ano: 2025, receitas: null, investimentos: 10000, despesas: 70000 },
      { ano: 2026, receitas: 120000, investimentos: 15000, despesas: 80000 },
    ] } }))
    const l = within(screen.getByRole("table", { name: "Comparativo ano a ano" })).getByTestId("linha-2025")
    expect(l.textContent).toContain("N/D")
  })

  it("comparativo com aviso da API: mostra o aviso, sem gráfico nem tabela", async () => {
    await abrir(com({ comparativo: { anos: [], aviso: "O histórico anual não está disponível no momento." } }))
    expect(screen.getByText("O histórico anual não está disponível no momento.")).toBeInTheDocument()
    expect(screen.queryByRole("img", { name: "Comparativo ano a ano" })).not.toBeInTheDocument()
    expect(screen.queryByRole("table", { name: "Comparativo ano a ano" })).not.toBeInTheDocument()
  })

  it("comparativo com 1 ano: só o aviso; o patrimônio continua", async () => {
    await abrir(com({
      comparativo: { anos: [{ ano: 2026, receitas: 1, investimentos: 1, despesas: 1 }], aviso: "Comparativo ano a ano sem histórico: só há 1 ano de dados." },
      patrimonio: [{ ano: 2026, investido: 1000, acumulado: 1000 }],
    }))
    expect(screen.getByText("Comparativo ano a ano sem histórico: só há 1 ano de dados.")).toBeInTheDocument()
    expect(screen.queryByRole("table", { name: "Comparativo ano a ano" })).not.toBeInTheDocument()
    expect(screen.getByRole("table", { name: "Evolução do patrimônio investido" })).toBeInTheDocument()
  })

  it("cartão por mês: gráfico e tabela, com mês sem lançamento em R$ 0,00", async () => {
    await abrir(analisesSintetica)
    expect(screen.getByRole("img", { name: "Gastos com pagamento de cartão (mensal)" })).toBeInTheDocument()
    const tabela = screen.getByRole("table", { name: "Pagamento de cartão por mês" })
    expect(n(within(tabela).getByTestId("linha-3").textContent)).toContain("R$ 2.300,75")
    expect(within(tabela).getByTestId("linha-3").textContent).toContain("03/2026")
    expect(n(within(tabela).getByTestId("linha-2").textContent)).toContain("R$ 0,00")
  })

  it("cartão por mês: linha tracejada da média dos meses", async () => {
    await abrir(analisesSintetica)
    const grafico = screen.getByRole("img", { name: "Gastos com pagamento de cartão (mensal)" })
    expect(grafico.querySelector(".recharts-reference-line")).not.toBeNull()
    expect(within(grafico).getByText("Média: R$ 1.266,92")).toBeInTheDocument()
  })

  it("exibe a média zero em reais", async () => {
    await abrir(com({ cartao: { ...analisesSintetica.cartao, media: 0 } }))
    expect(screen.getByText("Média: R$ 0,00")).toBeInTheDocument()
  })

  it("cartão e investimentos têm cores diferentes", async () => {
    await abrir(analisesSintetica)
    const cartao = screen.getByRole("img", { name: "Gastos com pagamento de cartão (mensal)" })
    const aportes = screen.getByRole("img", { name: /^Transferido para investimentos por mês/ })
    expect(cartao.innerHTML).toContain("var(--cor-gasto-cartao)")
    expect(cartao.innerHTML).not.toContain("var(--cor-info)")
    expect(aportes.innerHTML).toContain("var(--cor-info)")
  })

  it("cartão sem média não desenha a linha", async () => {
    await abrir(com({ cartao: { ...analisesSintetica.cartao, media: null } }))
    const grafico = screen.getByRole("img", { name: "Gastos com pagamento de cartão (mensal)" })
    expect(grafico.querySelector(".recharts-reference-line")).toBeNull()
  })

  it("tabelas de valores começam escondidas e abrem no botão", async () => {
    await abrir(analisesSintetica, { valores: false })
    for (const nome of ["Despesas por categoria no ano", "Comparativo ano a ano", "Renda por mês", "Despesas por mês", "Transferido para investimentos por mês",
                        "Pagamento de cartão por mês",
                        "Despesa média por dia por mês", "Evolução do patrimônio investido"]) {
      expect(screen.queryByRole("table", { name: nome })).not.toBeInTheDocument()
    }
    const botoes = screen.getAllByRole("button", { name: "Mostrar valores" })
    expect(botoes).toHaveLength(8)
    for (const b of botoes) expect(b).toHaveAttribute("aria-expanded", "false")
    fireEvent.click(botoes[1])
    expect(screen.getByRole("table", { name: "Comparativo ano a ano" })).toBeInTheDocument()
    expect(screen.queryByRole("table", { name: "Pagamento de cartão por mês" })).not.toBeInTheDocument()
  })

  it("renda: barras dos 12 meses, linha da média, texto da API e mês sem dado em N/D", async () => {
    await abrir(analisesSintetica)
    expect(screen.getByRole("heading", { name: "Renda por mês (últimos 12 meses)" })).toBeInTheDocument()
    const grafico = screen.getByRole("img", { name: "Renda por mês (últimos 12 meses)" })
    expect(within(grafico).getByText("Média: R$ 9.500,25")).toBeInTheDocument()
    expect(grafico.querySelector(".recharts-reference-line")).not.toBeNull()
    expect(screen.getByText(analisesSintetica.renda_12m.descricao)).toBeInTheDocument()
    const tabela = screen.getByRole("table", { name: "Renda por mês" })
    expect(n(within(tabela).getByTestId("linha-2026-12").textContent)).toContain("R$ 10.000,50")
    expect(within(tabela).getByTestId("linha-2026-11").textContent).toContain("N/D")
  })

  it("renda indisponível: não conclui 'sem receitas'", async () => {
    const vazia = { ...analisesSintetica.renda_12m, meses: [], media: null }
    await abrir(com({ renda_12m: { ...vazia, indisponivel: true } }))
    expect(screen.getByText(/receitas dos últimos 12 meses: a fonte está indisponível/)).toBeInTheDocument()
    expect(screen.queryByText("Sem receitas registradas nos últimos 12 meses.")).not.toBeInTheDocument()
  })

  it("renda sem meses e fonte ok: 'Sem receitas registradas nos últimos 12 meses.'", async () => {
    await abrir(com({ renda_12m: { ...analisesSintetica.renda_12m, meses: [], media: null } }))
    expect(screen.getByText("Sem receitas registradas nos últimos 12 meses.")).toBeInTheDocument()
  })

  it("investimentos: barras dos 12 meses, linha da média, texto da API, zero em R$ 0,00 e mês sem dado em N/D", async () => {
    await abrir(analisesSintetica)
    expect(screen.getByRole("heading", { name: "Transferido para investimentos por mês (últimos 12 meses)" })).toBeInTheDocument()
    const grafico = screen.getByRole("img", { name: "Transferido para investimentos por mês (últimos 12 meses)" })
    expect(within(grafico).getByText("Média: R$ 750,25")).toBeInTheDocument()
    expect(grafico.querySelector(".recharts-reference-line")).not.toBeNull()
    expect(screen.getByText(analisesSintetica.investimentos_12m.descricao)).toBeInTheDocument()
    const tabela = screen.getByRole("table", { name: "Transferido para investimentos por mês" })
    expect(n(within(tabela).getByTestId("linha-2026-12").textContent)).toContain("R$ 1.500,50")
    expect(n(within(tabela).getByTestId("linha-2026-10").textContent)).toContain("R$ 0,00")
    expect(within(tabela).getByTestId("linha-2026-11").textContent).toContain("N/D")
  })

  it("investimentos: fonte que falhou não vira 'sem transferências'", async () => {
    const vazia = { ...analisesSintetica.investimentos_12m, meses: [], media: null }
    await abrir(com({ investimentos_12m: { ...vazia, indisponivel: true } }))
    expect(screen.getByText(/transferências para investimentos dos últimos 12 meses: a fonte está indisponível/)).toBeInTheDocument()
    expect(screen.queryByText("Sem transferências para investimentos registradas nos últimos 12 meses.")).not.toBeInTheDocument()
  })

  it("investimentos sem meses e fonte ok: diz que não há transferências registradas", async () => {
    await abrir(com({ investimentos_12m: { ...analisesSintetica.investimentos_12m, meses: [], media: null } }))
    expect(screen.getByText("Sem transferências para investimentos registradas nos últimos 12 meses.")).toBeInTheDocument()
  })

  it("despesas do mês: barras, linha da média, texto da API, zero em R$ e mês sem dado em N/D", async () => {
    await abrir(analisesSintetica)
    expect(screen.getByRole("heading", { name: "Despesas por mês (últimos 12 meses)" })).toBeInTheDocument()
    const grafico = screen.getByRole("img", { name: "Despesas por mês (últimos 12 meses)" })
    expect(n(within(grafico).getByText(/^Média:/).textContent)).toBe("Média: R$ 4.005,25")
    expect(grafico.querySelector(".recharts-reference-line")).not.toBeNull()
    expect(screen.getByText(analisesSintetica.despesa_12m.descricao)).toBeInTheDocument()
    const tabela = screen.getByRole("table", { name: "Despesas por mês" })
    expect(n(within(tabela).getByTestId("linha-2026-12").textContent)).toContain("R$ 7.515,75")
    expect(n(within(tabela).getByTestId("linha-2026-9").textContent)).toContain("R$ 0,00")
    expect(within(tabela).getByTestId("linha-2026-11").textContent).toContain("N/D")
  })

  it("despesas do mês indisponível: não conclui 'sem despesas'", async () => {
    await abrir(com({ despesa_12m: { ...analisesSintetica.despesa_12m, meses: [], media: null, indisponivel: true } }))
    expect(screen.getByText(/despesas dos últimos 12 meses: a fonte está indisponível/)).toBeInTheDocument()
    expect(screen.queryByText("Sem despesas registradas nos últimos 12 meses.")).not.toBeInTheDocument()
  })

  it("despesas do mês sem meses e fonte ok: 'Sem despesas registradas nos últimos 12 meses.'", async () => {
    await abrir(com({ despesa_12m: { ...analisesSintetica.despesa_12m, meses: [], media: null } }))
    expect(screen.getByText("Sem despesas registradas nos últimos 12 meses.")).toBeInTheDocument()
  })

  it("despesas do mês e despesa por dia têm cores diferentes", async () => {
    await abrir(analisesSintetica)
    const mes = screen.getByRole("img", { name: /^Despesas por mês/ })
    const dia = screen.getByRole("img", { name: /^Despesa média por dia/ })
    expect(mes.innerHTML).toContain("var(--cor-negativo)")
    expect(dia.innerHTML).toContain("var(--cor-despesa-dia)")
    expect(dia.innerHTML).not.toContain("var(--cor-negativo)")
  })

  it("despesa por dia: barras dos 12 meses, linha da média, texto da API e mês sem dado em N/D", async () => {
    await abrir(analisesSintetica)
    expect(screen.getByRole("heading", { name: "Despesa média por dia (últimos 12 meses)" })).toBeInTheDocument()
    const grafico = screen.getByRole("img", { name: "Despesa média por dia (últimos 12 meses)" })
    expect(within(grafico).getByText("Média: R$ 200,25")).toBeInTheDocument()
    expect(grafico.querySelector(".recharts-reference-line")).not.toBeNull()
    expect(screen.getByText(analisesSintetica.despesa_dia_12m.descricao)).toBeInTheDocument()
    const tabela = screen.getByRole("table", { name: "Despesa média por dia por mês" })
    expect(n(within(tabela).getByTestId("linha-2026-12").textContent)).toContain("R$ 250,50")
    expect(within(tabela).getByTestId("linha-2026-11").textContent).toContain("N/D")
  })

  it("despesa por dia indisponível: não conclui 'sem despesas'", async () => {
    await abrir(com({ despesa_dia_12m: { ...analisesSintetica.despesa_dia_12m, meses: [], media: null, indisponivel: true } }))
    expect(screen.getByText(/despesas dos últimos 12 meses: a fonte está indisponível/)).toBeInTheDocument()
    expect(screen.queryByText("Sem despesas registradas nos últimos 12 meses.")).not.toBeInTheDocument()
  })

  it("despesa por dia sem meses e fonte ok: 'Sem despesas registradas nos últimos 12 meses.'", async () => {
    await abrir(com({ despesa_dia_12m: { ...analisesSintetica.despesa_dia_12m, meses: [], media: null } }))
    expect(screen.getByText("Sem despesas registradas nos últimos 12 meses.")).toBeInTheDocument()
  })

  it("cartão sem meses e sem aviso: 'Sem lançamentos de Pagamento de Cartão para AAAA.'", async () => {
    await abrir(com({ cartao: { ...analisesSintetica.cartao, meses: [] } }))
    expect(screen.getByText("Sem lançamentos de 'Pagamento de Cartão' para 2026.")).toBeInTheDocument()
  })

  it("cartão indisponível: não conclui 'sem lançamentos'", async () => {
    await abrir(com({
      cartao: { ...analisesSintetica.cartao, meses: [], indisponivel: true },
      avisos: ["Fonte indisponível: gastos de cartão de 2026 (RuntimeError)."],
    }))
    expect(screen.queryByText(/Sem lançamentos de/)).not.toBeInTheDocument()
    expect(screen.getByText(/Não foi possível confirmar os lançamentos de cartão de 2026/)).toBeInTheDocument()
  })

  it("outra fonte falha, mas o cartão está vazio de verdade: continua 'Sem lançamentos'", async () => {
    await abrir(com({
      cartao: { ...analisesSintetica.cartao, meses: [] },
      avisos: ["Fonte indisponível: gastos por categoria de 2026 (RuntimeError)."],
    }))
    expect(screen.getByText("Sem lançamentos de 'Pagamento de Cartão' para 2026.")).toBeInTheDocument()
    expect(screen.queryByText(/Não foi possível confirmar os lançamentos/)).not.toBeInTheDocument()
  })

  it("nome de categoria longo quebra em vez de estourar o card", async () => {
    const longa = "Categoria com um nome bem comprido que não cabe numa linha só do card"
    await abrir(com({ kpis: { ...analisesSintetica.kpis, maior_categoria: { nome: longa, valor: 10, descricao: "x", tom: "info" } } }))
    const valor = within(screen.getByTestId("kpi-maior-categoria")).getByText(longa)
    expect(valor.className).toContain("break-words")
    expect(valor.className).not.toContain("whitespace-nowrap")
  })

  it("patrimônio: dois gráficos simples (investido e acumulado) e tabela", async () => {
    await abrir(analisesSintetica)
    expect(screen.getByRole("img", { name: "Investido por ano" })).toBeInTheDocument()
    expect(screen.getByRole("img", { name: "Acumulado investido" })).toBeInTheDocument()
    const tabela = screen.getByRole("table", { name: "Evolução do patrimônio investido" })
    for (const cab of ["Ano", "Investido no ano (R$)", "Acumulado investido (R$)"]) {
      expect(within(tabela).getByRole("button", { name: cab })).toBeInTheDocument()
    }
    expect(n(within(tabela).getByTestId("linha-2026").textContent)).toContain("R$ 25.000,50")
  })

  it("sem patrimônio, diz que não há dados históricos", async () => {
    await abrir(com({ patrimonio: [] }))
    expect(screen.getByText("Sem dados históricos disponíveis.")).toBeInTheDocument()
  })

  it("não diz mais que o chat financeiro segue no Streamlit", async () => {
    await abrir(analisesSintetica)
    expect(screen.queryByText("O chat financeiro segue no Streamlit.")).not.toBeInTheDocument()
  })

  it("mostra os avisos da API", async () => {
    await abrir(com({ avisos: ["Fonte indisponível: fluxo de caixa mensal (RuntimeError)."] }))
    expect(screen.getByText(/Fonte indisponível: fluxo de caixa mensal/)).toBeInTheDocument()
  })

  it("seletores de ano trazem os anos da API, do mais novo ao mais antigo, no ano consultado", async () => {
    await abrir(analisesSintetica)
    for (const rotulo of ["Ano das categorias", "Ano do cartão"]) {
      const sel = screen.getByLabelText(rotulo) as HTMLSelectElement
      expect([...sel.options].map((o) => o.value)).toEqual(["2026", "2025"])
      expect(sel.value).toBe("2026")
    }
  })

  it("seletor mostra o ano consultado mesmo fora de anos_disponiveis", async () => {
    await abrir(com({ categorias_ano: { ...analisesSintetica.categorias_ano, ano: 2030, anos_disponiveis: [], itens: [], grafico: [] } }))
    const sel = screen.getByLabelText("Ano das categorias") as HTMLSelectElement
    expect(sel.value).toBe("2030")
  })

  it("trocar o ano das categorias busca de novo com ano_categorias", async () => {
    const api = await abrir(analisesSintetica)
    fireEvent.change(screen.getByLabelText("Ano das categorias"), { target: { value: "2025" } })
    await waitFor(() => expect(api.ultima("analises")?.searchParams.get("ano_categorias")).toBe("2025"))
    expect(api.ultima("analises")?.searchParams.has("ano_cartao")).toBe(false)
    expect(window.location.hash).toContain("ano_cat=2025")
  })

  it("trocar o ano do cartão busca de novo com ano_cartao", async () => {
    const api = await abrir(analisesSintetica)
    fireEvent.change(screen.getByLabelText("Ano do cartão"), { target: { value: "2025" } })
    await waitFor(() => expect(api.ultima("analises")?.searchParams.get("ano_cartao")).toBe("2025"))
    expect(window.location.hash).toContain("ano_cartao=2025")
  })

  it("?ano_cat e ?ano_cartao na URL vão para a API", async () => {
    window.location.hash = "#/controle_financeiro?aba=analises&ano_cat=2025&ano_cartao=2024"
    const api = mockarApi({ analises: analisesSintetica })
    render(<Analises ano={2026} mes={12} />)
    await screen.findByTestId("kpi-poupanca")
    expect(api.ultima("analises")?.searchParams.get("ano_categorias")).toBe("2025")
    expect(api.ultima("analises")?.searchParams.get("ano_cartao")).toBe("2024")
  })

  it("ano inválido na URL cai no padrão da API (não manda o parâmetro)", async () => {
    window.location.hash = "#/controle_financeiro?aba=analises&ano_cat=lixo&ano_cartao=99999"
    const api = mockarApi({ analises: analisesSintetica })
    render(<Analises ano={2026} mes={12} />)
    await screen.findByTestId("kpi-poupanca")
    expect(api.ultima("analises")?.searchParams.has("ano_categorias")).toBe(false)
    expect(api.ultima("analises")?.searchParams.has("ano_cartao")).toBe(false)
  })

  it("503 mostra a mensagem da API", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({ detail: "Não foi possível carregar os lançamentos do mês." }), { status: 503 })))
    render(<Analises ano={2026} mes={12} />)
    expect(await screen.findByText(/Não foi possível carregar os lançamentos do mês/)).toBeInTheDocument()
  })
})
