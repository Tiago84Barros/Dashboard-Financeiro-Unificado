import { render, screen, within } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"
import { mockarApi } from "@/test/cnpj"
import { DadosMercadoApp } from "./DadosMercadoApp"
import type { DadosMercado } from "./tipos"

// Registro 100% sintético (repositório público).
const explicacao: DadosMercado["explicacao"] = {
  linhas: [{ nome: "Fonte de teste", detalhe: "cotações sintéticas", frequencia: "Diária" }],
  nota: "Nota sintética sobre o que não roda sozinho.",
}

const completo: DadosMercado = {
  explicacao, disponivel: true, pipeline_pronto: true,
  resumo: { ok: 2, precisam: 1, total: 3, ultima: "10/12/2026 09:00", detalhe_ok: "3 fontes ativas monitoradas",
            detalhe_precisam: "1 fonte(s) exigem atenção", tom_precisam: "warn" },
  fontes: [
    { "O que atualiza": "job_teste", "Frequência": "Diária", Status: "✅ Atualizado", "Última OK": "10/12/2026 09:00", Registros: 12, Erro: "—" },
    { "O que atualiza": "job_dois", "Frequência": "Semanal", Status: "❌ Erro", "Última OK": "—", Registros: 0, Erro: "falhou em https://exemplo.test/?k=***" },
  ],
  log: [
    { "Início": "10/12/2026 09:00", Job: "job_teste", Status: "✅ success", Inserts: 12, Falhas: 0, Tempo: "1.5s", Erro: "—" },
  ],
}

afterEach(() => vi.unstubAllGlobals())

describe("Dados de mercado", () => {
  it("mostra os três cartões, as fontes e o log lidos da API", async () => {
    const api = mockarApi({ "dados-mercado": completo })
    render(<DadosMercadoApp />)
    expect((await screen.findByTestId("kpi-fontes-ok")).textContent).toContain("2")
    expect(screen.getByTestId("kpi-fontes-precisam").textContent).toContain("1 fonte(s) exigem atenção")
    expect(screen.getByTestId("kpi-fontes-ultima").textContent).toContain("10/12/2026 09:00")
    expect(api.ultima("dados-mercado")?.pathname).toBe("/api/configuracoes/dados-mercado")
    const fontes = screen.getByRole("table", { name: "Fontes monitoradas" })
    expect(within(fontes).getByText("job_dois")).toBeInTheDocument()
    expect(within(fontes).getByText("falhou em https://exemplo.test/?k=***")).toBeInTheDocument()
    expect(within(screen.getByRole("table", { name: "Execuções recentes" })).getByText("job_teste")).toBeInTheDocument()
    expect(screen.getByText("Nota sintética sobre o que não roda sozinho.")).toBeInTheDocument()
  })

  it("não tem botão que roda a atualização", async () => {
    mockarApi({ "dados-mercado": completo })
    render(<DadosMercadoApp />)
    await screen.findByTestId("kpi-fontes-ok")
    expect(screen.queryByRole("button", { name: /Atualizar|Forçar|Executar|Inicializar/ })).toBeNull()
    expect(screen.getByText(/Somente leitura\./)).toBeInTheDocument()
  })

  it("sem banco, explica a configuração e mostra só a explicação", async () => {
    mockarApi({ "dados-mercado": { explicacao, disponivel: false, pipeline_pronto: false } })
    render(<DadosMercadoApp />)
    expect(await screen.findByText(/para habilitar o pipeline de dados/)).toBeInTheDocument()
    expect(screen.queryByTestId("kpi-fontes-ok")).toBeNull()
    expect(screen.getByText("Fonte de teste")).toBeInTheDocument()
  })

  it("sem as tabelas do pipeline, avisa e não oferece criar", async () => {
    mockarApi({ "dados-mercado": { explicacao, disponivel: true, pipeline_pronto: false } })
    render(<DadosMercadoApp />)
    expect(await screen.findByText(/As tabelas do pipeline ainda não foram criadas/)).toBeInTheDocument()
    expect(screen.queryByRole("button", { name: /Inicializar/ })).toBeNull()
  })

  it("banco fora do ar não vira tabelas não criadas", async () => {
    mockarApi({ "dados-mercado": { explicacao, disponivel: true, pipeline_pronto: false, conferido: false } })
    render(<DadosMercadoApp />)
    expect(await screen.findByText(/Não foi possível consultar o banco agora/)).toBeInTheDocument()
    expect(screen.queryByText(/ainda não foram criadas/)).toBeNull()
    expect(screen.queryByRole("button", { name: /Inicializar/ })).toBeNull()
  })

  it("registro vazio mostra as mensagens do Streamlit", async () => {
    mockarApi({ "dados-mercado": { ...completo, fontes: [], log: [] } })
    render(<DadosMercadoApp />)
    expect(await screen.findByText("Nenhuma fonte registrada ainda.")).toBeInTheDocument()
    expect(screen.getByText("Nenhum log registrado.")).toBeInTheDocument()
  })
})
