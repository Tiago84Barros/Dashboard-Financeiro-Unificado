import { fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"
import { mockarApi } from "@/test/cnpj"
import { mockarGravacao } from "@/test/gravacao"
import { BancoApp } from "./BancoApp"
import type { Banco } from "./tipos"

// Diagnóstico 100% sintético (repositório público).
const conectado: Banco = {
  conexao: { configurado: true, conectado: true, mock_mode: false, owner_configurado: true, avisos: [] },
  capacidade: {
    ok: true, nivel: "alerta", mensagem: "Mensagem sintética de atenção.",
    uso: { valor: "400.0 MB", detalhe: "80.0% da cota monitorada", tom: "warn" },
    limite: { valor: "500 MB", detalhe: "Plano Free do Supabase — ajustável por `SUPABASE_DB_LIMIT_MB`", tom: "info" },
    livre: { valor: "100.0 MB", detalhe: "Margem confortável, mas vale acompanhar", tom: "warn" },
    pct: 80, pct_texto: "80.0% da cota monitorada",
    maiores: [{ tabela: "tabela_um", mb: 12.345, bytes: 12944670 }, { tabela: "tabela_dois", mb: 1, bytes: 1048576 }],
  },
  schema: { total: 2, existentes: 1, ausentes: ["tabela_dois"] },
}

afterEach(() => vi.unstubAllGlobals())

describe("Banco de dados", () => {
  it("mostra conexão, capacidade, maiores tabelas e schema", async () => {
    const api = mockarApi({ banco: conectado })
    render(<BancoApp />)
    expect((await screen.findByTestId("banco-conexao")).textContent).toBe("Banco conectado")
    expect(api.ultima("banco")?.pathname).toBe("/api/configuracoes/banco")
    expect(screen.getByTestId("banco-modo").textContent).toBe("Dados reais")
    expect(screen.getByTestId("banco-owner").textContent).toBe("Usuário configurado")
    expect(screen.getByText("Mensagem sintética de atenção.")).toBeInTheDocument()
    expect(screen.getByTestId("kpi-uso").textContent).toContain("400.0 MB")
    expect(screen.getByTestId("kpi-livre").textContent).toContain("Margem confortável, mas vale acompanhar")
    expect(screen.getByRole("progressbar", { name: "Uso da cota do banco" })).toHaveAttribute("aria-valuenow", "80")
    const maiores = screen.getByRole("table", { name: "Maiores tabelas do banco" })
    expect(within(maiores).getByText("12.35")).toBeInTheDocument()
    expect(screen.getByTestId("schema-contagem").textContent).toBe("1/2 tabelas presentes")
    expect(screen.getByText("Ausentes: tabela_dois")).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Criar 1 tabela(s)" })).toBeInTheDocument()
    expect(screen.queryByRole("button", { name: /Importar/ })).toBeNull()
  })

  it("Criar tabelas pede confirmação, manda confirmar=true e relê", async () => {
    const api = mockarGravacao({ banco: conectado },
                               () => ({ corpo: { ok: true, mensagem: "Criadas: tabela_dois", criadas: ["tabela_dois"], erros: [] } }))
    render(<BancoApp />)
    fireEvent.click(await screen.findByRole("button", { name: "Criar 1 tabela(s)" }))
    expect(screen.getByRole("group", { name: "Criar no banco as 1 tabela(s) ausente(s)?" })).toBeInTheDocument()
    fireEvent.click(screen.getByRole("button", { name: "Cancelar" }))
    expect(api.posts).toHaveLength(0)
    fireEvent.click(screen.getByRole("button", { name: "Criar 1 tabela(s)" }))
    fireEvent.click(screen.getByRole("button", { name: "Sim, criar" }))
    expect(await screen.findByText("Criadas: tabela_dois")).toBeInTheDocument()
    expect(api.posts).toEqual([{ caminho: "/api/configuracoes/banco/criar-tabelas", corpo: { confirmar: true } }])
    await waitFor(() => expect(api.gets.filter((g) => g.endsWith("/banco"))).toHaveLength(2))
  })

  it("schema completo não oferece criar", async () => {
    mockarApi({ banco: { ...conectado, schema: { total: 2, existentes: 2, ausentes: [] } } })
    render(<BancoApp />)
    await screen.findByTestId("banco-schema")
    expect(screen.queryByRole("button", { name: /Criar/ })).toBeNull()
  })

  it("schema completo e avisos de ambiente", async () => {
    mockarApi({ banco: { ...conectado, schema: { total: 2, existentes: 2, ausentes: [] },
                         conexao: { ...conectado.conexao, mock_mode: true, owner_configurado: false, avisos: ["Defina VAR_TESTE."] } } })
    render(<BancoApp />)
    expect((await screen.findByTestId("banco-schema")).textContent).toBe("Schema completo ✓")
    expect(screen.getByTestId("banco-modo").textContent).toBe("Modo mock — dados simulados")
    expect(screen.getByTestId("banco-owner").textContent).toBe("OWNER_USER_ID ausente")
    expect(screen.getByText("Avisos de ambiente (1)")).toBeInTheDocument()
    expect(screen.getByText(/Defina VAR_TESTE\./)).toBeInTheDocument()
  })

  it("sem medição de uso mostra o aviso do Streamlit", async () => {
    mockarApi({ banco: { ...conectado, capacidade: { ok: false } } })
    render(<BancoApp />)
    expect(await screen.findByText(/Não foi possível medir o uso atual do banco/)).toBeInTheDocument()
    expect(screen.queryByTestId("kpi-uso")).toBeNull()
  })

  it("banco não configurado: só a conexão e a instrução", async () => {
    mockarApi({ banco: { conexao: { configurado: false, conectado: false, mock_mode: true, owner_configurado: false, avisos: [] },
                         capacidade: null, schema: null } })
    render(<BancoApp />)
    expect((await screen.findByTestId("banco-conexao")).textContent).toBe("Banco não configurado")
    expect(screen.getByText(/no arquivo/)).toBeInTheDocument()
    expect(screen.queryByText("Capacidade do banco")).toBeNull()
    expect(screen.queryByText("Integridade do schema")).toBeNull()
  })

  it("schema que não pôde ser verificado vira aviso, não número", async () => {
    mockarApi({ banco: { ...conectado, schema: null } })
    render(<BancoApp />)
    expect(await screen.findByText("Não foi possível verificar o schema agora.")).toBeInTheDocument()
    expect(screen.queryByTestId("schema-contagem")).toBeNull()
  })
})
