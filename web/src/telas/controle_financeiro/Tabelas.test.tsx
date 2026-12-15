import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { conciliacaoSintetica, extratosSintetica, mockarApi, tabelasSintetica } from "@/test/controle_financeiro"
import { Tabelas } from "./Tabelas"
import type { Tabelas as Dados } from "./tipos"

const n = (s: string | null) => (s ?? "").replace(/ /g, " ")
const semPares = { ...conciliacaoSintetica, pares: [], total: 0 }
const com = (resto: Partial<Dados>): Dados => ({ ...tabelasSintetica, ...resto })

async function abrir(tabelas: Dados = tabelasSintetica, extras: Record<string, unknown> = {}) {
  const api = mockarApi({ tabelas, conciliacao: semPares, extratos: extratosSintetica, ...extras })
  render(<Tabelas ano={2026} mes={12} />)
  await screen.findByTestId("kpi-total-filtrado")
  return api
}

beforeEach(() => { window.location.hash = "#/controle_financeiro?aba=tabelas" })
afterEach(() => vi.unstubAllGlobals())

describe("aba Tabelas: consulta de lançamentos", () => {
  it("mostra o selo de procedência: dado de demonstração nunca passa por real", async () => {
    await abrir()
    expect(screen.getByText("Modo mock")).toBeTruthy()
    cleanup()
    await abrir(com({ meta: { fonte_rotulo: "Dados reais", fonte_tom: "positivo" as const } }))
    expect(screen.getByText("Dados reais")).toBeTruthy()
    expect(screen.queryByText("Modo mock")).toBeNull()
  })

  it("sem filtro na URL, a busca não leva parâmetro nenhum (vale o padrão da API)", async () => {
    const api = await abrir()
    expect([...api.ultima("tabelas")!.searchParams.keys()]).toEqual([])
  })

  it("mostra os 4 KPIs com o texto e a quantidade da API", async () => {
    await abrir()
    const total = screen.getByTestId("kpi-total-filtrado")
    expect(total.textContent).toContain("Total Filtrado")
    expect(n(total.textContent)).toContain("R$ 14.700,50")
    expect(total.textContent).toContain("4 lançamento(s) selecionado(s)")
    const entradas = screen.getByTestId("kpi-entradas")
    expect(n(entradas.textContent)).toContain("R$ 10.000,00")
    expect(entradas.textContent).toContain("Receitas no período, qualquer que seja o tipo marcado")
    expect(entradas.innerHTML).toContain("var(--cor-positivo)")
    const saidas = screen.getByTestId("kpi-saidas")
    expect(n(saidas.textContent)).toContain("R$ 3.200,50")
    expect(saidas.textContent).toContain("Despesas no período, qualquer que seja o tipo marcado")
    expect(saidas.innerHTML).toContain("var(--cor-negativo)")
    const inv = screen.getByTestId("kpi-investimentos")
    expect(n(inv.textContent)).toContain("R$ 1.500,00")
    expect(inv.textContent).toContain("Aportes no período, qualquer que seja o tipo marcado")
  })

  it("a quantidade do KPI vem da API, não do tamanho da lista cortada", async () => {
    await abrir(com({ kpis: { ...tabelasSintetica.kpis, total_filtrado: { valor: 99, quantidade: 530 } }, total: 530 }))
    expect(screen.getByTestId("kpi-total-filtrado").textContent).toContain("530 lançamento(s) selecionado(s)")
  })

  const doze = com({
    linhas: Array.from({ length: 12 }, (_, i) => ({ ...tabelasSintetica.linhas[0], id: `m${i + 1}`, descricao: `Lançamento ${i + 1}` })),
    total: 12,
  })
  const linhasNaTela = () => within(screen.getByRole("table", { name: "Lançamentos" })).getAllByTestId(/^linha-m/)

  it("sem filtro, mostra só os 10 mais recentes e o botão abre todos", async () => {
    await abrir(doze)
    expect(linhasNaTela()).toHaveLength(10)
    expect(screen.queryByTestId("linha-m11")).not.toBeInTheDocument()
    expect(screen.getByText(/Mostrando os 10 lançamentos mais recentes/)).toBeInTheDocument()
    fireEvent.click(screen.getByRole("button", { name: "Mostrar todos (12)" }))
    expect(linhasNaTela()).toHaveLength(12)
    expect(screen.queryByRole("button", { name: /Mostrar todos/ })).not.toBeInTheDocument()
    // A legenda da API continua dizendo quantos vieram.
    expect(screen.getByText("12 lançamento(s) encontrado(s).")).toBeInTheDocument()
  })

  it("com qualquer filtro na URL, mostra todas as linhas que a API devolveu", async () => {
    window.location.hash = "#/controle_financeiro?aba=tabelas&t_tipo=Despesas"
    await abrir(doze)
    expect(linhasNaTela()).toHaveLength(12)
    expect(screen.queryByRole("button", { name: /Mostrar todos/ })).not.toBeInTheDocument()
  })

  it("até 10 linhas, não há corte nem botão", async () => {
    await abrir()
    expect(screen.queryByRole("button", { name: /Mostrar todos/ })).not.toBeInTheDocument()
    expect(screen.queryByText(/Mostrando os/)).not.toBeInTheDocument()
  })

  it("tabela com as seis colunas de dado e a de ações, na ordem", async () => {
    await abrir()
    const tabela = screen.getByRole("table", { name: "Lançamentos" })
    expect(within(tabela).getAllByRole("columnheader").map((c) => c.textContent)).toEqual(
      ["Data", "Descrição", "Categoria", "Tipo", "Valor", "Conta", "Ações"])
    expect(within(tabela).getAllByTestId(/^linha-l/)).toHaveLength(4)
  })

  it("valor com sinal pelo tom e cor pelo tom; descrição com title completo", async () => {
    await abrir()
    const entrada = within(screen.getByTestId("linha-l1")).getAllByRole("cell")
    expect(entrada.map((c) => n(c.textContent))).toEqual(
      ["05/12/2026", "Salário exemplo", "Salário", "entrada", "+R$ 10.000,00", "Conta A", "Editar"])
    expect(entrada[4].getAttribute("style")).toContain("var(--cor-positivo)")
    const saida = within(screen.getByTestId("linha-l2")).getAllByRole("cell")
    expect(n(saida[4].textContent)).toBe("-R$ 3.200,50")
    expect(saida[4].getAttribute("style")).toContain("var(--cor-negativo)")
    const aporte = within(screen.getByTestId("linha-l3")).getAllByRole("cell")
    expect(n(aporte[4].textContent)).toBe("R$ 1.500,00")
    expect(aporte[4].getAttribute("style")).toContain("var(--cor-info)")
    expect(saida[1].getAttribute("title")).toBe(tabelasSintetica.linhas[1].descricao)
    expect(saida[1].textContent).toBe(tabelasSintetica.linhas[1].descricao)
  })

  it("dado ausente vira N/D e transferência usa a cor neutra", async () => {
    await abrir()
    const celulas = within(screen.getByTestId("linha-l4")).getAllByRole("cell")
    expect(celulas[0].textContent).toBe("N/D")
    expect(celulas[4].textContent).toBe("N/D")
    expect(celulas[4].getAttribute("style")).toContain("var(--texto-suave)")
  })

  it("legenda: N lançamento(s) encontrado(s) abaixo do teto", async () => {
    await abrir()
    expect(screen.getByText("4 lançamento(s) encontrado(s).")).toBeInTheDocument()
    expect(screen.queryByText(/Exibindo/)).not.toBeInTheDocument()
  })

  it("legenda: Exibindo 200 de N registros no teto, com N da API", async () => {
    await abrir(com({ total: 530, limite: 200 }))
    expect(screen.getByText("Exibindo 200 de 530 registros.")).toBeInTheDocument()
  })

  it("exatamente no teto também usa a legenda de corte (como o Streamlit)", async () => {
    await abrir(com({ total: 200, limite: 200 }))
    expect(screen.getByText("Exibindo 200 de 200 registros.")).toBeInTheDocument()
  })

  it("sem lançamentos: mostra a mensagem, mantém os KPIs e os filtros", async () => {
    await abrir(com({ linhas: [], total: 0, kpis: { total_filtrado: { valor: 0, quantidade: 0 }, entradas: 0, saidas: 0, investimentos: 0 } }))
    expect(screen.getByText("Nenhum lançamento com os filtros aplicados.")).toBeInTheDocument()
    expect(screen.queryByRole("table", { name: "Lançamentos" })).not.toBeInTheDocument()
    expect(screen.getByTestId("kpi-total-filtrado").textContent).toContain("0 lançamento(s) selecionado(s)")
    expect(await screen.findByLabelText("Tipo")).toBeInTheDocument()
  })

  it("mostra os avisos da API e o aviso do que ainda segue no Streamlit", async () => {
    await abrir(com({ avisos: ["Fonte parcial."] }))
    expect(screen.getByText(/Fonte parcial\./)).toBeInTheDocument()
    expect(screen.getByText('Lançamentos: crie no botão "Novo lançamento" do topo e edite pelo "Editar" de cada linha. Os extratos importados se revisam no "Revisar um movimento" logo acima. A fatura do cartão se categoriza e edita na aba Cartão de Crédito.')).toBeInTheDocument()
  })
})

describe("aba Tabelas: filtros", () => {
  const ultima = (api: ReturnType<typeof mockarApi>) => api.ultima("tabelas")!.searchParams

  it("os seletores mostram as opções da API; ano padrão é o mais recente", async () => {
    await abrir()
    const tipo = (await screen.findByLabelText("Tipo")) as HTMLSelectElement
    expect([...tipo.options].map((o) => o.value)).toEqual(["Todos", "Receitas", "Despesas", "Investimentos"])
    const cat = screen.getByLabelText("Categoria") as HTMLSelectElement
    expect([...cat.options].map((o) => o.value)).toEqual(["Todas", "Aluguel", "Aporte", "Mercado", "Salário"])
    const ano = screen.getByLabelText("Ano") as HTMLSelectElement
    expect([...ano.options].map((o) => o.value)).toEqual(["todos", "2026", "2025"])
    expect(ano.value).toBe("2026")
    const mes = screen.getByLabelText("Mês da consulta") as HTMLSelectElement
    expect(mes.options).toHaveLength(13)
    expect(mes.options[1].textContent).toBe("01 - Janeiro")
    expect(mes.value).toBe("todos")
  })

  it("trocar o tipo busca de novo com o parâmetro e grava na URL", async () => {
    const api = await abrir()
    fireEvent.change(await screen.findByLabelText("Tipo"), { target: { value: "Despesas" } })
    await waitFor(() => expect(ultima(api).get("tipo")).toBe("Despesas"))
    expect(window.location.hash).toContain("t_tipo=Despesas")
  })

  it("trocar categoria, ano e mês busca de novo; 'todos' no ano vai na query", async () => {
    const api = await abrir()
    fireEvent.change(await screen.findByLabelText("Categoria"), { target: { value: "Mercado" } })
    await waitFor(() => expect(ultima(api).get("categoria")).toBe("Mercado"))
    fireEvent.change(await screen.findByLabelText("Ano"), { target: { value: "2025" } })
    await waitFor(() => expect(ultima(api).get("ano")).toBe("2025"))
    fireEvent.change(await screen.findByLabelText("Mês da consulta"), { target: { value: "3" } })
    await waitFor(() => expect(ultima(api).get("mes")).toBe("3"))
    fireEvent.change(await screen.findByLabelText("Ano"), { target: { value: "todos" } })
    await waitFor(() => expect(ultima(api).get("ano")).toBe("todos"))
    expect(window.location.hash).toContain("t_ano=todos")
    expect(window.location.hash).toContain("t_cat=Mercado")
    expect(window.location.hash).toContain("t_mes=3")
  })

  it("voltar ao padrão tira o parâmetro da URL e da busca", async () => {
    window.location.hash = "#/controle_financeiro?aba=tabelas&t_tipo=Despesas"
    const api = await abrir()
    expect(ultima(api).get("tipo")).toBe("Despesas")
    fireEvent.change(await screen.findByLabelText("Tipo"), { target: { value: "Todos" } })
    await waitFor(() => expect(ultima(api).has("tipo")).toBe(false))
    expect(window.location.hash).not.toContain("t_tipo")
  })

  it("a busca na descrição grava t_busca depois da pausa e vai como texto", async () => {
    const api = await abrir()
    fireEvent.change(await screen.findByLabelText("Buscar na descrição"), { target: { value: "mercado" } })
    await waitFor(() => expect(ultima(api).get("texto")).toBe("mercado"))
    expect(window.location.hash).toContain("t_busca=mercado")
  })

  it("'Incluir fatura' vai como incluir_fatura=true", async () => {
    const api = await abrir()
    fireEvent.click(await screen.findByLabelText("Incluir fatura de cartão (fluxo futuro)"))
    await waitFor(() => expect(ultima(api).get("incluir_fatura")).toBe("true"))
    expect(window.location.hash).toContain("t_fatura=1")
  })

  it("a URL com filtros vira a primeira busca e os campos refletem a URL", async () => {
    window.location.hash = "#/controle_financeiro?aba=tabelas&t_ano=2025&t_mes=11&t_cat=Mercado&t_busca=pix&t_fatura=1"
    const api = await abrir(com({ filtros: { ...tabelasSintetica.filtros, ano: 2025, mes: 11, categoria: "Mercado", texto: "pix", incluir_fatura: true },
                                    opcoes: { ...tabelasSintetica.opcoes, dias: [3] } }))
    const p = api.chamadas.find((u) => u.pathname.endsWith("/tabelas"))!.searchParams
    expect(Object.fromEntries(p)).toEqual({ ano: "2025", mes: "11", categoria: "Mercado", texto: "pix", incluir_fatura: "true" })
    expect((await screen.findByLabelText("Ano") as HTMLSelectElement).value).toBe("2025")
    expect((screen.getByLabelText("Mês da consulta") as HTMLSelectElement).value).toBe("11")
    expect((screen.getByLabelText("Buscar na descrição") as HTMLInputElement).value).toBe("pix")
    expect((screen.getByLabelText("Incluir fatura de cartão (fluxo futuro)") as HTMLInputElement).checked).toBe(true)
  })

  it("valores inválidos na URL não vão para a API e os campos caem no padrão", async () => {
    window.location.hash = "#/controle_financeiro?aba=tabelas&t_tipo=lixo&t_ano=abc&t_mes=13&t_dia=0"
    const api = await abrir()
    expect([...api.chamadas.find((u) => u.pathname.endsWith("/tabelas"))!.searchParams.keys()]).toEqual([])
    expect((await screen.findByLabelText("Tipo") as HTMLSelectElement).value).toBe("Todos")
    expect((screen.getByLabelText("Ano") as HTMLSelectElement).value).toBe("2026")
  })

  it("busca mais longa que o teto da API é cortada, não vira 422", async () => {
    window.location.hash = `#/controle_financeiro?aba=tabelas&t_busca=${"a".repeat(300)}`
    const api = await abrir()
    expect(api.chamadas.find((u) => u.pathname.endsWith("/tabelas"))!.searchParams.get("texto")).toHaveLength(200)
  })

  it("o seletor de dia só aparece com ano e mês aplicados", async () => {
    await abrir()
    await screen.findByLabelText("Tipo")
    expect(screen.queryByLabelText("Dia")).not.toBeInTheDocument()
  })

  it("com ano e mês aplicados, mostra o dia com as opções da API", async () => {
    window.location.hash = "#/controle_financeiro?aba=tabelas&t_mes=12"
    const api = await abrir(com({ filtros: { ...tabelasSintetica.filtros, mes: 12 }, opcoes: { ...tabelasSintetica.opcoes, dias: [3, 5, 10] } }))
    const dia = (await screen.findByLabelText("Dia")) as HTMLSelectElement
    expect([...dia.options].map((o) => o.value)).toEqual(["todos", "3", "5", "10"])
    fireEvent.change(dia, { target: { value: "5" } })
    await waitFor(() => expect(ultima(api).get("dia")).toBe("5"))
    expect(window.location.hash).toContain("t_dia=5")
  })

  it("ano 'Todos' esconde o dia mesmo com mês escolhido", async () => {
    await abrir(com({ filtros: { ...tabelasSintetica.filtros, ano: null, mes: 12 } }))
    await screen.findByLabelText("Tipo")
    expect(screen.queryByLabelText("Dia")).not.toBeInTheDocument()
  })

  it("os filtros continuam montados enquanto a nova busca roda (o campo de busca não perde o foco)", async () => {
    await abrir()
    const campo = await screen.findByLabelText("Buscar na descrição")
    campo.focus()
    fireEvent.change(await screen.findByLabelText("Tipo"), { target: { value: "Receitas" } })
    expect(screen.getByLabelText("Buscar na descrição")).toBe(campo)
    await screen.findByTestId("kpi-total-filtrado")
    expect(screen.getByLabelText("Buscar na descrição")).toBe(campo)
    expect(document.activeElement).toBe(campo)
  })
})

describe("aba Tabelas: integração com conciliação e extratos", () => {
  it("a conciliação usa o mês do topo da tela; os extratos, o ano e o mês aplicados à consulta", async () => {
    const api = await abrir(com({ filtros: { ...tabelasSintetica.filtros, ano: 2025, mes: 11 } }))
    await screen.findByText("Extratos bancários importados")
    await waitFor(() => expect(api.ultima("extratos")).toBeDefined())
    expect(api.ultima("conciliacao")!.searchParams.get("ano")).toBe("2026")
    expect(api.ultima("conciliacao")!.searchParams.get("mes")).toBe("12")
    expect(api.ultima("extratos")!.searchParams.get("ano")).toBe("2025")
    expect(api.ultima("extratos")!.searchParams.get("mes")).toBe("11")
  })

  it("consulta sem mês aplicado: os extratos vão só com o ano", async () => {
    const api = await abrir()
    await waitFor(() => expect(api.ultima("extratos")).toBeDefined())
    expect(api.ultima("extratos")!.searchParams.get("ano")).toBe("2026")
    expect(api.ultima("extratos")!.searchParams.has("mes")).toBe(false)
  })

  it("sem lançamentos na consulta, os extratos continuam aparecendo", async () => {
    await abrir(com({ linhas: [], total: 0 }))
    expect(await screen.findByRole("table", { name: "Extratos bancários importados" })).toBeInTheDocument()
  })

  it("mudar um filtro da consulta não refaz a busca dos extratos (mesmo ano e mês)", async () => {
    const api = await abrir()
    await waitFor(() => expect(api.ultima("extratos")).toBeDefined())
    const dosExtratos = () => api.chamadas.filter((u) => u.pathname.endsWith("/extratos")).length
    const antes = dosExtratos()
    fireEvent.change(await screen.findByLabelText("Tipo"), { target: { value: "Receitas" } })
    await screen.findByTestId("kpi-total-filtrado")
    await waitFor(() => expect(api.ultima("tabelas")!.searchParams.get("tipo")).toBe("Receitas"))
    expect(dosExtratos()).toBe(antes)
  })

  it("categoria gigante na URL é cortada em 200 caracteres (a API recusaria com 422)", async () => {
    window.location.hash = `#/controle_financeiro?aba=tabelas&t_cat=${"a".repeat(300)}&x_banco=${"b".repeat(300)}`
    const api = await abrir()
    await waitFor(() => expect(api.ultima("extratos")).toBeDefined())
    expect(api.ultima("tabelas")!.searchParams.get("categoria")).toHaveLength(200)
    expect(api.ultima("extratos")!.searchParams.get("banco")).toHaveLength(200)
  })

  it("mostra a conciliação quando há pares", async () => {
    await abrir(tabelasSintetica, { conciliacao: conciliacaoSintetica })
    expect(await screen.findByText(/2 possível\(is\) lançamento\(s\) em dobro no mês/)).toBeInTheDocument()
  })
})

describe("aba Tabelas: erros", () => {
  it("422 com detail em lista cai na mensagem padrão, sem inventar texto", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({ detail: [{ loc: ["query", "ano"], msg: "x", type: "y" }] }), { status: 422 })))
    render(<Tabelas ano={2026} mes={12} />)
    expect((await screen.findAllByText(/A API respondeu 422\./)).length).toBeGreaterThan(0)
    expect(screen.getAllByRole("button", { name: "Tentar de novo" }).length).toBeGreaterThan(0)
  })

  it("503 mostra a mensagem fixa da API, nunca tabela vazia", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({ detail: "Não foi possível carregar os lançamentos." }), { status: 503 })))
    render(<Tabelas ano={2026} mes={12} />)
    expect((await screen.findAllByText(/Não foi possível carregar os lançamentos\./)).length).toBeGreaterThan(0)
    expect(screen.queryByText("Nenhum lançamento com os filtros aplicados.")).not.toBeInTheDocument()
  })
})
