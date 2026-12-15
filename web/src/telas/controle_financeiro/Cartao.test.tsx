import { StrictMode } from "react"
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { cartaoSintetica, mockarApi, opcoesCartaoSintetica } from "@/test/controle_financeiro"
import { Cartao } from "./Cartao"
import type { Cartao as Dados } from "./tipos"

// jsdom não mede layout: o ResponsiveContainer vira um contêiner de tamanho fixo.
vi.mock("recharts", async (original) => {
  const { comContainerFixo } = await import("@/test/recharts")
  return comContainerFixo(await original<typeof import("recharts")>())
})

const n = (s: string | null) => (s ?? "").replace(/ /g, " ")
const com = (resto: Partial<Dados>): Dados => ({ ...cartaoSintetica, ...resto })

async function abrir(dados: Dados = cartaoSintetica) {
  const api = mockarApi({ cartao: dados, opcoes: opcoesCartaoSintetica })
  render(<Cartao ano={2026} mes={12} />)
  await screen.findByText("Cartão de Crédito")
  await screen.findByText("Controle mensal da fatura, categorias de consumo, parcelas, estornos e tarifas.")
  // Os filtros entram um instante depois do corpo (a aba guarda a última resposta num efeito).
  if (!dados.vazio) await screen.findByLabelText("Ano")
  return api
}

const ultima = (api: ReturnType<typeof mockarApi>) => api.ultima("cartao")!.searchParams
/** Só as buscas da aba (o chat do cartão tem rota própria). */
const daAba = (api: ReturnType<typeof mockarApi>) => api.chamadas.filter((u) => u.pathname.endsWith("/cartao"))
/** O editor da fatura também tem um campo Categoria: os filtros se leem pelo grupo deles. */
const filtros = () => within(screen.getByRole("group", { name: "Filtros do cartão" }))

beforeEach(() => { window.location.hash = "#/controle_financeiro?aba=cartao_credito" })
afterEach(() => vi.unstubAllGlobals())

describe("aba Cartão de Crédito: estados", () => {
  it("mostra título, legenda, selo de procedência e o aviso fixo", async () => {
    await abrir()
    expect(screen.getByRole("heading", { name: "Cartão de Crédito" })).toBeTruthy()
    expect(screen.getByText("Controle mensal da fatura, categorias de consumo, parcelas, estornos e tarifas.")).toBeTruthy()
    expect(screen.getByText("Modo mock")).toBeTruthy()
    expect(screen.queryByText(/Streamlit/)).toBeNull()
    expect(screen.queryByText(/a categorizar/)).toBeNull()
  })

  it("avisa quantos lançamentos esperam categoria e abre o painel para categorizar", async () => {
    await abrir(com({ a_revisar: 4, a_revisar_linhas: [{ id: 21, compra: "2026-12-01", descricao: "LOJA TESTE", valor: 50 }] }))
    expect(screen.getByText("🏷️ 4 lançamento(s) a categorizar")).toBeTruthy()
    expect(await screen.findByRole("button", { name: "Salvar categorizações" })).toBeTruthy()
  })

  it("a gaveta dos lançamentos traz a tabela e o editor da fatura logo abaixo", async () => {
    await abrir()
    expect(screen.getByText("Editar lançamento da fatura")).toBeTruthy()
    expect(await screen.findByRole("button", { name: "Salvar alterações" })).toBeTruthy()
  })

  it("sem fatura importada: pede a importação e não mostra filtros nem seções", async () => {
    await abrir(com({ vazio: true, kpis: null }))
    expect(screen.getByText("Importe uma fatura em Configurações > Fatura do Cartão para visualizar os indicadores e gráficos do cartão.")).toBeTruthy()
    expect(screen.queryByLabelText("Ano")).toBeNull()
    expect(screen.queryByText("Para onde foi o dinheiro")).toBeNull()
  })

  it("filtro sem resultado: mensagem própria e os filtros continuam na tela", async () => {
    await abrir(com({ sem_resultado: true, kpis: null }))
    expect(screen.getByText("Nenhum lançamento encontrado para os filtros selecionados.")).toBeTruthy()
    expect(screen.getByLabelText("Ano")).toBeTruthy()
    expect(screen.queryByText("Para onde foi o dinheiro")).toBeNull()
  })

  it("filtros sem resultado: o botão limpa só os filtros do cartão e guarda o resto da URL", async () => {
    window.location.hash = "#/controle_financeiro?aba=cartao_credito&mes=2026-11&c_busca=zzz&c_cat=Mercado&c_parc=1"
    mockarApi({ cartao: com({ sem_resultado: true, kpis: null }) })
    render(<Cartao ano={2026} mes={11} />)
    fireEvent.click(await screen.findByRole("button", { name: "Limpar filtros" }))
    await waitFor(() => expect(window.location.hash).not.toContain("c_"))
    expect(window.location.hash).toContain("aba=cartao_credito")
    expect(window.location.hash).toContain("mes=2026-11")
  })

  it("estados vazios aparecem em caixa com título e avisam por status", async () => {
    await abrir(com({ vazio: true, kpis: null }))
    expect(screen.getByRole("status").textContent).toContain("Nenhuma fatura importada")
  })

  it("mostra os avisos da API", async () => {
    await abrir(com({ avisos: ["Aviso de exemplo do cartão."] }))
    expect(screen.getByText(/Aviso de exemplo do cartão\./)).toBeTruthy()
  })

  it("fatura em foco: total, comparação, categorias, comprometido e pontos de atenção; o resto em gavetas", async () => {
    await abrir()
    const titulos = screen.getAllByRole("heading", { level: 2 }).map((h) => h.textContent)
    expect(titulos).toEqual(["Cartão de Crédito", "Para onde foi o dinheiro", "Detalhes da fatura"])
    const foco = screen.getByRole("region", { name: "Fatura em foco" })
    expect(within(foco).getByText("Compras reais da fatura de Dez/2026")).toBeTruthy()
    expect(within(foco).getByText(/14,3% sobre Nov\/2026/)).toBeTruthy()
    expect(screen.getByRole("heading", { level: 3, name: "O que já está comprometido" })).toBeTruthy()
    const atencao = screen.getByRole("heading", { level: 3, name: "Pontos de atenção" }).parentElement!
    expect(within(atencao).getByRole("list", { name: "Insights automáticos" })).toBeTruthy()
    const gavetas = [...document.querySelectorAll("details > summary")].map((s) => s.textContent)
    expect(gavetas).toEqual(expect.arrayContaining([`Lançamentos da fatura (${cartaoSintetica.lancamentos.total})`,
      "Categorias e lojas em gráfico", `Compras parceladas (${cartaoSintetica.parcelas.linhas.length})`, "Tarifas, estornos e pagamentos",
      "Evolução mensal dos gastos no cartão", "Resumo completo da fatura", "💬 Chat do cartão"]))
    // Nada da fatura detalhada aparece aberto: as gavetas começam fechadas.
    for (const g of document.querySelectorAll("section details")) expect((g as HTMLDetailsElement).open).toBe(false)
  })

  it("API fora do ar: mostra a mensagem da API e o botão de tentar de novo, nunca 'Nenhuma fatura importada'", async () => {
    vi.stubGlobal("fetch", vi.fn(async () =>
      new Response(JSON.stringify({ detail: "Não foi possível carregar os lançamentos do cartão de crédito." }), { status: 503 })))
    render(<Cartao ano={2026} mes={12} />)
    expect(await screen.findByText(/Não foi possível carregar os lançamentos do cartão de crédito\./)).toBeTruthy()
    expect(screen.getByRole("button", { name: "Tentar de novo" })).toBeTruthy()
    expect(screen.queryByText(/Nenhuma fatura importada/)).toBeNull()
    expect(screen.queryByText(/Nada com estes filtros/)).toBeNull()
    // O cabeçalho e o aviso fixo não dependem da resposta.
    expect(screen.getByText("Controle mensal da fatura, categorias de consumo, parcelas, estornos e tarifas.")).toBeTruthy()
  })

  it("sem totais, sem 'vazio' e sem 'sem_resultado' (resposta incoerente): trata como filtro sem resultado", async () => {
    await abrir(com({ kpis: null, vazio: false, sem_resultado: false }))
    expect(screen.getByText("Nenhum lançamento encontrado para os filtros selecionados.")).toBeTruthy()
    expect(screen.queryByText("Para onde foi o dinheiro")).toBeNull()
    expect(screen.queryByText(/Nenhuma fatura importada/)).toBeNull()
  })
})

describe("aba Cartão de Crédito: filtros na URL", () => {
  it("sem filtro na URL, a busca leva só o mês do topo", async () => {
    const api = await abrir()
    expect([...ultima(api).keys()].sort()).toEqual(["ref_ano", "ref_mes"])
    expect(ultima(api).get("ref_ano")).toBe("2026")
    expect(ultima(api).get("ref_mes")).toBe("12")
  })

  it("mostra os oito filtros com o padrão que a API aplicou", async () => {
    await abrir()
    expect((screen.getByLabelText("Ano") as HTMLSelectElement).value).toBe("2026")
    expect((screen.getByLabelText("Mês de referência") as HTMLSelectElement).value).toBe("12")
    expect((screen.getByLabelText("Final do cartão") as HTMLSelectElement).value).toBe("Todos")
    expect((filtros().getByLabelText("Categoria") as HTMLSelectElement).value).toBe("Todas")
    expect((screen.getByLabelText("Tipo de lançamento") as HTMLSelectElement).value).toBe("Todos")
    expect(screen.getByLabelText("Buscar por descrição")).toBeTruthy()
    expect(screen.getByLabelText("Apenas parceladas")).toBeTruthy()
    expect(screen.getByLabelText("Valor mínimo")).toBeTruthy()
  })

  it("cada filtro vai para a URL (prefixo c_) e para a busca, e só o que mudou fica", async () => {
    const api = await abrir()
    fireEvent.change(await screen.findByLabelText("Final do cartão"), { target: { value: "2222" } })
    await waitFor(() => expect(ultima(api).get("final")).toBe("2222"))
    fireEvent.change(await filtros().findByLabelText("Categoria"), { target: { value: "Mercado" } })
    await waitFor(() => expect(ultima(api).get("categoria")).toBe("Mercado"))
    fireEvent.change(await screen.findByLabelText("Tipo de lançamento"), { target: { value: "estorno" } })
    await waitFor(() => expect(ultima(api).get("tipo")).toBe("estorno"))
    fireEvent.change(await screen.findByLabelText("Ano"), { target: { value: "2025" } })
    await waitFor(() => expect(ultima(api).get("ano")).toBe("2025"))
    fireEvent.change(await screen.findByLabelText("Mês de referência"), { target: { value: "todos" } })
    await waitFor(() => expect(ultima(api).get("mes")).toBe("todos"))
    fireEvent.click(await screen.findByLabelText("Apenas parceladas"))
    await waitFor(() => expect(ultima(api).get("parceladas")).toBe("true"))
    for (const c of ["c_final=2222", "c_cat=Mercado", "c_tipo=estorno", "c_ano=2025", "c_mes=todos", "c_parc=1"]) {
      expect(window.location.hash).toContain(c)
    }
    // Seis trocas em sequência: cada uma refaz a busca e remonta as oito seções com gráficos. Sozinho leva ~3 s;
    // com a suíte toda em paralelo passa dos 5 s padrão. Só este teste ganha prazo maior (os demais cabem no padrão).
  }, 20000)

  it("busca por descrição e valor mínimo seguem para a API", async () => {
    const api = await abrir()
    fireEvent.change(await screen.findByLabelText("Buscar por descrição"), { target: { value: "mercado" } })
    await waitFor(() => expect(ultima(api).get("texto")).toBe("mercado"))
    fireEvent.change(await screen.findByLabelText("Valor mínimo"), { target: { value: "120.5" } })
    await waitFor(() => expect(ultima(api).get("valor_minimo")).toBe("120.5"))
    expect(window.location.hash).toContain("c_busca=mercado")
    expect(window.location.hash).toContain("c_min=120.5")
  })

  it("voltar ao padrão limpa a chave: o ano padrão não fica na URL", async () => {
    const api = await abrir()
    fireEvent.change(await screen.findByLabelText("Ano"), { target: { value: "2025" } })
    await waitFor(() => expect(window.location.hash).toContain("c_ano=2025"))
    fireEvent.change(await screen.findByLabelText("Ano"), { target: { value: "2026" } })
    await waitFor(() => expect(ultima(api).has("ano")).toBe(false))
    expect(window.location.hash).not.toContain("c_ano")
  })

  it("escolher 'Todos' no ano grava c_ano=todos, porque o padrão não é 'Todos'", async () => {
    const api = await abrir()
    fireEvent.change(await screen.findByLabelText("Ano"), { target: { value: "todos" } })
    await waitFor(() => expect(ultima(api).get("ano")).toBe("todos"))
    expect(window.location.hash).toContain("c_ano=todos")
  })

  it("quando o padrão da API é 'Todos' (ano nulo), a URL limpa mostra 'Todos'", async () => {
    await abrir(com({ padroes: { ano: null, mes: null } }))
    expect((screen.getByLabelText("Ano") as HTMLSelectElement).value).toBe("todos")
    expect((screen.getByLabelText("Mês de referência") as HTMLSelectElement).value).toBe("todos")
  })

  it("link com ano na URL: uma só busca, o padrão vem na resposta e escolhê-lo limpa a chave", async () => {
    window.location.hash = "#/controle_financeiro?aba=cartao_credito&c_ano=2025"
    const api = mockarApi({ cartao: cartaoSintetica })
    render(<Cartao ano={2026} mes={12} />)
    await screen.findByText("Controle mensal da fatura, categorias de consumo, parcelas, estornos e tarifas.")
    const ano = (await screen.findByLabelText("Ano")) as HTMLSelectElement
    expect(ano.value).toBe("2025")
    expect(daAba(api)).toHaveLength(1)
    expect(ultima(api).get("ano")).toBe("2025")
    fireEvent.change(ano, { target: { value: "2026" } })
    await waitFor(() => expect(window.location.hash).not.toContain("c_ano"))
  })

  it("sob StrictMode: o padrão vem da resposta e a tela carrega com uma busca por montagem", async () => {
    window.location.hash = "#/controle_financeiro?aba=cartao_credito&c_ano=2026&c_mes=3"
    const api = mockarApi({ cartao: com({ padroes: { ano: 2025, mes: 8 } }) })
    render(<StrictMode><Cartao ano={2026} mes={12} /></StrictMode>)
    expect(await screen.findByText("Para onde foi o dinheiro")).toBeTruthy()
    // Link com ano e mês na URL: o filtro mostra o da URL; ao limpar a URL, volta ao padrão da resposta.
    expect((await screen.findByLabelText("Ano") as HTMLSelectElement).value).toBe("2026")
    expect((screen.getByLabelText("Mês de referência") as HTMLSelectElement).value).toBe("3")
    expect(daAba(api).every((u) => u.searchParams.get("ano") === "2026" && u.searchParams.get("mes") === "3")).toBe(true)
    window.location.hash = "#/controle_financeiro?aba=cartao_credito"
    await waitFor(() => expect((screen.getByLabelText("Ano") as HTMLSelectElement).value).toBe("2025"))
    expect((screen.getByLabelText("Mês de referência") as HTMLSelectElement).value).toBe("8")
  })

  it("valor desconhecido de tipo na URL vai para a API, que o trata como 'Todos'", async () => {
    window.location.hash = "#/controle_financeiro?aba=cartao_credito&c_tipo=lixo"
    const api = mockarApi({ cartao: cartaoSintetica })
    render(<Cartao ano={2026} mes={12} />)
    await screen.findByText("Controle mensal da fatura, categorias de consumo, parcelas, estornos e tarifas.")
    expect(ultima(api).get("tipo")).toBe("lixo")
  })

  it("valor inválido na URL não vai para a API (ela recusaria com 422)", async () => {
    window.location.hash = "#/controle_financeiro?aba=cartao_credito&c_ano=abc&c_mes=13&c_min=-5&c_parc=0"
    const api = mockarApi({ cartao: cartaoSintetica })
    render(<Cartao ano={2026} mes={12} />)
    await screen.findByText("Controle mensal da fatura, categorias de consumo, parcelas, estornos e tarifas.")
    expect([...ultima(api).keys()].sort()).toEqual(["ref_ano", "ref_mes"])
    expect(daAba(api)).toHaveLength(1)
  })

  it("texto longo da URL é cortado em 200 caracteres", async () => {
    window.location.hash = `#/controle_financeiro?aba=cartao_credito&c_busca=${"a".repeat(300)}`
    const api = mockarApi({ cartao: cartaoSintetica })
    render(<Cartao ano={2026} mes={12} />)
    await screen.findByText("Controle mensal da fatura, categorias de consumo, parcelas, estornos e tarifas.")
    expect(ultima(api).get("texto")).toBe("a".repeat(200))
  })

  it("trocar o mês do topo busca de novo com o novo mês", async () => {
    const api = mockarApi({ cartao: cartaoSintetica })
    const { rerender } = render(<Cartao ano={2026} mes={12} />)
    await screen.findByText("Controle mensal da fatura, categorias de consumo, parcelas, estornos e tarifas.")
    rerender(<Cartao ano={2026} mes={11} />)
    await waitFor(() => expect(ultima(api).get("ref_mes")).toBe("11"))
    await within(document.body).findByText("Controle mensal da fatura, categorias de consumo, parcelas, estornos e tarifas.")
  })
})

describe("aba Cartão de Crédito: números", () => {
  it("os KPIs mostram o valor formatado e o texto da API", async () => {
    await abrir()
    expect(n(screen.getByTestId("kpi-total-compras").textContent)).toContain("R$ 3.200,50")
    expect(screen.getByTestId("kpi-total-compras").textContent).toContain("12 compra(s) no filtro.")
    expect(n(screen.getByTestId("kpi-maior-compra").textContent)).toContain("R$ 900,00")
    expect(screen.getByTestId("kpi-maior-compra").textContent).toContain("LOJA EXEMPLO ELETRO")
    expect(screen.getByTestId("kpi-categoria-dominante").textContent).toContain("Mercado")
  })
})
