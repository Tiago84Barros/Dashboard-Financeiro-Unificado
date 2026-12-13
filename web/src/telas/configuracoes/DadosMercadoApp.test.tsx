import { fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"
import { mockarApi } from "@/test/cnpj"
import { mockarGravacao } from "@/test/gravacao"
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
  executaveis: [{ job: "job_teste", nome: "Fonte de teste" }, { job: "job_dois", nome: "Fonte dois" }],
}

const execucao = {
  tom: "alerta", mensagem: "Concluído com falhas: 1 ok, 1 com erro.",
  detalhes: [
    { icone: "✅", nome: "job_teste", inseridos: 12, falhas: 0, tempo: "1.5s", erro: "" },
    { icone: "❌", nome: "job_dois", inseridos: 0, falhas: 1, tempo: "0.2s", erro: "falhou em https://exemplo.test/?k=***" },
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

  it("Atualizar tudo manda forcar=false, mostra o resultado por job e relê a aba", async () => {
    const api = mockarGravacao({ "dados-mercado": completo }, () => ({ corpo: execucao }))
    render(<DadosMercadoApp />)
    fireEvent.click(await screen.findByRole("button", { name: "🔄 Atualizar tudo" }))
    expect(await screen.findByText("Concluído com falhas: 1 ok, 1 com erro.")).toBeInTheDocument()
    expect(api.posts).toEqual([{ caminho: "/api/configuracoes/dados-mercado/executar", corpo: { forcar: false } }])
    const saida = screen.getByTestId("saida-acao")
    expect(within(saida).getByText("Detalhes por job")).toBeInTheDocument()
    expect(within(saida).getByText(/1 falhas · 0\.2s/)).toBeInTheDocument()
    expect(within(saida).getByText("Erro: falhou em https://exemplo.test/?k=***")).toBeInTheDocument()
    await waitFor(() => expect(api.gets.filter((g) => g.endsWith("/dados-mercado"))).toHaveLength(2))
    // A releitura não apaga o resultado.
    expect(screen.getByText("Concluído com falhas: 1 ok, 1 com erro.")).toBeInTheDocument()
  })

  it("Forçar atualização e a fonte individual mandam o corpo certo", async () => {
    const api = mockarGravacao({ "dados-mercado": completo }, () => ({ corpo: { ...execucao, tom: "ok", mensagem: "Tudo certo." } }))
    render(<DadosMercadoApp />)
    const forcar = await screen.findByRole("button", { name: "⚡ Forçar atualização" })
    expect(forcar).toHaveAttribute("title", "Ignora o controle de frequência e executa todos os jobs agora")
    fireEvent.click(forcar)
    await screen.findByText("Tudo certo.")
    fireEvent.click(screen.getByRole("button", { name: "Fonte dois" }))
    await waitFor(() => expect(api.posts).toHaveLength(2))
    expect(api.posts.map((p) => p.corpo)).toEqual([{ forcar: true }, { fonte: "job_dois" }])
  })

  it("erro da API (ocupado) vira recado, sem quebrar a aba", async () => {
    mockarGravacao({ "dados-mercado": completo },
                   () => ({ status: 409, corpo: { detail: "Já existe uma execução em andamento." } }))
    render(<DadosMercadoApp />)
    fireEvent.click(await screen.findByRole("button", { name: "🔄 Atualizar tudo" }))
    expect((await screen.findByRole("alert")).textContent).toContain("Já existe uma execução em andamento.")
    expect(screen.getByTestId("kpi-fontes-ok")).toBeInTheDocument()
  })

  it("sem banco, explica a configuração e mostra só a explicação", async () => {
    mockarApi({ "dados-mercado": { explicacao, disponivel: false, pipeline_pronto: false } })
    render(<DadosMercadoApp />)
    expect(await screen.findByText(/para habilitar o pipeline de dados/)).toBeInTheDocument()
    expect(screen.queryByTestId("kpi-fontes-ok")).toBeNull()
    expect(screen.getByText("Fonte de teste")).toBeInTheDocument()
    expect(screen.queryByRole("button")).toBeNull()
  })

  it("sem as tabelas do pipeline, Inicializar pede confirmação e Cancelar não grava", async () => {
    const api = mockarGravacao({ "dados-mercado": { explicacao, disponivel: true, pipeline_pronto: false } },
                               () => ({ corpo: { ok: true, mensagem: "Pipeline inicializado.", criadas: [], erros: [] } }))
    render(<DadosMercadoApp />)
    expect(await screen.findByText(/As tabelas do pipeline ainda não foram criadas/)).toBeInTheDocument()
    expect(screen.queryByRole("button", { name: /Atualizar tudo/ })).toBeNull()
    fireEvent.click(screen.getByRole("button", { name: "Inicializar pipeline" }))
    fireEvent.click(screen.getByRole("button", { name: "Cancelar" }))
    expect(api.posts).toHaveLength(0)
    fireEvent.click(screen.getByRole("button", { name: "Inicializar pipeline" }))
    fireEvent.click(screen.getByRole("button", { name: "Sim, criar as tabelas" }))
    expect(await screen.findByText("Pipeline inicializado.")).toBeInTheDocument()
    expect(api.posts).toEqual([{ caminho: "/api/configuracoes/dados-mercado/inicializar", corpo: { confirmar: true } }])
  })

  it("falha ao inicializar lista os erros mascarados", async () => {
    mockarGravacao({ "dados-mercado": { explicacao, disponivel: true, pipeline_pronto: false } },
                   () => ({ corpo: { ok: false, mensagem: "Erros ao criar schema:", criadas: [], erros: ["erro em ***"] } }))
    render(<DadosMercadoApp />)
    fireEvent.click(await screen.findByRole("button", { name: "Inicializar pipeline" }))
    fireEvent.click(screen.getByRole("button", { name: "Sim, criar as tabelas" }))
    expect(await screen.findByText("Erros ao criar schema:")).toBeInTheDocument()
    expect(screen.getByText("erro em ***")).toBeInTheDocument()
  })

  it("banco fora do ar não vira tabelas não criadas", async () => {
    mockarApi({ "dados-mercado": { explicacao, disponivel: true, pipeline_pronto: false, conferido: false } })
    render(<DadosMercadoApp />)
    expect(await screen.findByText(/Não foi possível consultar o banco agora/)).toBeInTheDocument()
    expect(screen.queryByText(/ainda não foram criadas/)).toBeNull()
    expect(screen.queryByRole("button")).toBeNull()
  })

  it("registro vazio mostra as mensagens do Streamlit", async () => {
    mockarApi({ "dados-mercado": { ...completo, fontes: [], log: [], executaveis: [] } })
    render(<DadosMercadoApp />)
    expect(await screen.findByText(/Nenhuma fonte registrada ainda\. Clique em/)).toBeInTheDocument()
    expect(screen.queryByText("▶ Executar fonte individualmente")).toBeNull()
    expect(screen.getByText("Nenhum log registrado.")).toBeInTheDocument()
  })
})
