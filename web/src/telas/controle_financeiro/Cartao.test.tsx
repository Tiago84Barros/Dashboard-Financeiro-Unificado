import { fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { cartaoSintetica, mockarApi } from "@/test/controle_financeiro"
import { Cartao } from "./Cartao"
import type { Cartao as Dados } from "./tipos"

// jsdom não mede layout: o ResponsiveContainer vira um contêiner de tamanho fixo.
vi.mock("recharts", async (original) => {
  const { comContainerFixo } = await import("@/test/recharts")
  return comContainerFixo(await original<typeof import("recharts")>())
})

// Vários testes mexem em 6 filtros em sequência (cada um refaz a busca): com a suíte inteira rodando em paralelo, 5 s é pouco.
vi.setConfig({ testTimeout: 20000 })

const n = (s: string | null) => (s ?? "").replace(/ /g, " ")
const com = (resto: Partial<Dados>): Dados => ({ ...cartaoSintetica, ...resto })

async function abrir(dados: Dados = cartaoSintetica) {
  const api = mockarApi({ cartao: dados })
  render(<Cartao ano={2026} mes={12} />)
  await screen.findByText("Cartão de Crédito")
  await screen.findByText(/continuam no Streamlit/)
  // Os filtros entram um instante depois do corpo (a aba guarda a última resposta num efeito).
  if (!dados.vazio) await screen.findByLabelText("Ano")
  return api
}

const ultima = (api: ReturnType<typeof mockarApi>) => api.ultima("cartao")!.searchParams
const chamada = (api: ReturnType<typeof mockarApi>, f: (u: URL) => boolean) => api.chamadas.find(f)

beforeEach(() => { window.location.hash = "#/controle_financeiro?aba=cartao_credito" })
afterEach(() => vi.unstubAllGlobals())

describe("aba Cartão de Crédito: estados", () => {
  it("mostra título, legenda, selo de procedência e o aviso fixo", async () => {
    await abrir()
    expect(screen.getByRole("heading", { name: "Cartão de Crédito" })).toBeTruthy()
    expect(screen.getByText("Controle mensal da fatura, categorias de consumo, parcelas, estornos e tarifas.")).toBeTruthy()
    expect(screen.getByText("Modo mock")).toBeTruthy()
    expect(screen.getByText(/Categorizar lançamentos, editar e o chat do cartão continuam no Streamlit\./)).toBeTruthy()
    expect(screen.queryByText(/a categorizar/)).toBeNull()
  })

  it("avisa quantos lançamentos esperam categoria (feito no Streamlit)", async () => {
    await abrir(com({ a_revisar: 4 }))
    expect(screen.getByText(/4 lançamento\(s\) a categorizar \(feito no Streamlit\)\./)).toBeTruthy()
  })

  it("sem fatura importada: pede a importação e não mostra filtros nem seções", async () => {
    await abrir(com({ vazio: true, kpis: null }))
    expect(screen.getByText("Importe uma fatura em Configurações > Fatura do Cartão para visualizar os indicadores e gráficos do cartão.")).toBeTruthy()
    expect(screen.queryByLabelText("Ano")).toBeNull()
    expect(screen.queryByText("Resumo executivo da fatura")).toBeNull()
  })

  it("filtro sem resultado: mensagem própria e os filtros continuam na tela", async () => {
    await abrir(com({ sem_resultado: true, kpis: null }))
    expect(screen.getByText("Nenhum lançamento encontrado para os filtros selecionados.")).toBeTruthy()
    expect(screen.getByLabelText("Ano")).toBeTruthy()
    expect(screen.queryByText("Resumo executivo da fatura")).toBeNull()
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

  it("mostra as seções, na ordem", async () => {
    await abrir()
    const titulos = screen.getAllByRole("heading", { level: 2 }).map((h) => h.textContent)
    expect(titulos).toEqual(["Cartão de Crédito", "Resumo executivo da fatura", "Gráficos principais",
      "Compras parceladas", "Tarifas, estornos e pagamentos", "Evolução mensal dos gastos no cartão",
      "Tabela detalhada de lançamentos"])
    // Os insights ficam logo abaixo do resumo (o que o usuário precisa ver primeiro), antes dos gráficos.
    const resumo = screen.getByText("Resumo executivo da fatura").closest("section")!
    expect(within(resumo).getByRole("list", { name: "Insights automáticos" })).toBeTruthy()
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
    expect((screen.getByLabelText("Categoria") as HTMLSelectElement).value).toBe("Todas")
    expect((screen.getByLabelText("Tipo de lançamento") as HTMLSelectElement).value).toBe("Todos")
    expect(screen.getByLabelText("Buscar por descrição")).toBeTruthy()
    expect(screen.getByLabelText("Apenas parceladas")).toBeTruthy()
    expect(screen.getByLabelText("Valor mínimo")).toBeTruthy()
  })

  it("cada filtro vai para a URL (prefixo c_) e para a busca, e só o que mudou fica", async () => {
    const api = await abrir()
    fireEvent.change(await screen.findByLabelText("Final do cartão"), { target: { value: "2222" } })
    await waitFor(() => expect(ultima(api).get("final")).toBe("2222"))
    fireEvent.change(await screen.findByLabelText("Categoria"), { target: { value: "Mercado" } })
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
  })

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
    await abrir(com({ filtros: { ...cartaoSintetica.filtros, ano: null, mes: null } }))
    expect((screen.getByLabelText("Ano") as HTMLSelectElement).value).toBe("todos")
    expect((screen.getByLabelText("Mês de referência") as HTMLSelectElement).value).toBe("todos")
  })

  it("link com ano na URL: busca o padrão uma vez e escolher o padrão limpa a chave", async () => {
    window.location.hash = "#/controle_financeiro?aba=cartao_credito&c_ano=2025"
    const api = mockarApi({ cartao: cartaoSintetica })
    render(<Cartao ano={2026} mes={12} />)
    await screen.findByText(/continuam no Streamlit/)
    await waitFor(() => expect(api.chamadas.some((u) => !u.searchParams.has("ano"))).toBe(true))
    expect(chamada(api, (u) => u.searchParams.get("ano") === "2025")).toBeDefined()
    expect(api.chamadas).toHaveLength(2)
    fireEvent.change(await screen.findByLabelText("Ano"), { target: { value: "2026" } })
    await waitFor(() => expect(window.location.hash).not.toContain("c_ano"))
  })

  it("valor inválido na URL não vai para a API (ela recusaria com 422)", async () => {
    window.location.hash = "#/controle_financeiro?aba=cartao_credito&c_tipo=lixo&c_ano=abc&c_mes=13&c_min=-5&c_parc=0"
    const api = mockarApi({ cartao: cartaoSintetica })
    render(<Cartao ano={2026} mes={12} />)
    await screen.findByText(/continuam no Streamlit/)
    expect([...ultima(api).keys()].sort()).toEqual(["ref_ano", "ref_mes"])
    expect(api.chamadas).toHaveLength(1)
  })

  it("texto longo da URL é cortado em 200 caracteres", async () => {
    window.location.hash = `#/controle_financeiro?aba=cartao_credito&c_busca=${"a".repeat(300)}`
    const api = mockarApi({ cartao: cartaoSintetica })
    render(<Cartao ano={2026} mes={12} />)
    await screen.findByText(/continuam no Streamlit/)
    expect(ultima(api).get("texto")).toBe("a".repeat(200))
  })

  it("trocar o mês do topo busca de novo com o novo mês", async () => {
    const api = mockarApi({ cartao: cartaoSintetica })
    const { rerender } = render(<Cartao ano={2026} mes={12} />)
    await screen.findByText(/continuam no Streamlit/)
    rerender(<Cartao ano={2026} mes={11} />)
    await waitFor(() => expect(ultima(api).get("ref_mes")).toBe("11"))
    await within(document.body).findByText(/continuam no Streamlit/)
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
