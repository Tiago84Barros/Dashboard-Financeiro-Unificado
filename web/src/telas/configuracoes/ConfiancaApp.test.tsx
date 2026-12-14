import { fireEvent, render, screen, within } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"
import { mockarApi } from "@/test/cnpj"
import type { Confianca, MedicaoConfianca } from "./tipos"
import { ConfiancaApp } from "./ConfiancaApp"

// Medição 100% sintética (repositório público).
const base = { faixas: { alta: 75, media: 55 }, validade_dias: 7, sem_afirmacao: ["Configurações"] }

const medicao: MedicaoConfianca = {
  medido_em: "2026-12-01T09:00:00+00:00",
  medido_em_texto: "01/12/2026 06:00",
  idade: "ha 3 horas",
  vencida: false,
  secoes_medidas: 2,
  secoes_total: 3,
  geral: { pct: 68.4, faixa: "Media" },
  contagem_faixas: { Alta: 1, Baixa: 1, "Nao medido": 1 },
  secoes: [
    { secao: "Seção A", pct: 90, faixa: "Alta", cobertura: 0.5,
      componentes: [
        { nome: "Componente X", pct: 90, evidencia: "Evidência X." },
        { nome: "Componente Y", pct: null, evidencia: "Tabela de teste ausente." },
      ],
      notas: ["Nota de teste."], fora_da_nota: ["Subaba Teste"] },
    { secao: "Seção B", pct: 40, faixa: "Baixa", cobertura: 1,
      componentes: [{ nome: "Componente Z", pct: 40, evidencia: "LOJA TESTE" }], notas: [], fora_da_nota: [] },
    { secao: "Seção C", pct: null, faixa: "Nao medido", cobertura: 0,
      componentes: [{ nome: "Componente W", pct: null, evidencia: "sem dado" }], notas: [], fora_da_nota: [] },
  ],
  rigor: {
    dimensoes: ["Pergunta 1", "Pergunta 2"],
    motores: {
      "Motor A": { "Pergunta 1": { ok: true, detalhe: "passou" }, "Pergunta 2": { ok: false, detalhe: "falhou" } },
      "Motor B": { "Pergunta 1": { ok: null, detalhe: "não declarada" }, "Pergunta 2": { ok: null, detalhe: "não apurada" } },
    },
  },
}

const comMedicao = (m: Partial<MedicaoConfianca> = {}): Confianca => ({ ...base, medicao: { ...medicao, ...m } })

afterEach(() => vi.unstubAllGlobals())

describe("Grau de Confiança", () => {
  it("sem medição gravada, explica e manda medir no modo legado, sem botão de medir", async () => {
    const api = mockarApi({ confianca: { ...base, medicao: null } })
    render(<ConfiancaApp />)
    expect((await screen.findByText(/Nenhuma medição gravada ainda/)).textContent).toContain("no modo legado (Streamlit)")
    expect(api.ultima("confianca")?.pathname).toBe("/api/configuracoes/confianca")
    expect(screen.queryByRole("button")).toBeNull()
  })

  it("mostra carimbo, número geral e contagem por faixa", async () => {
    mockarApi({ confianca: comMedicao() })
    render(<ConfiancaApp />)
    const carimbo = await screen.findByTestId("confianca-carimbo")
    expect(carimbo.textContent).toContain("01/12/2026 06:00")
    expect(carimbo.textContent).toContain("ha 3 horas")
    expect(carimbo.textContent).toContain("7 dias")
    expect(carimbo.textContent).toContain("2 de 3")
    expect(screen.getByTestId("confianca-geral").textContent).toBe("68%")
    expect(screen.getByText("Confiança Média")).toBeInTheDocument()
    expect(screen.getByText("Confiança Alta · 1 seção")).toBeInTheDocument()
    expect(screen.getByText("Não medido · 1 seção")).toBeInTheDocument()
    expect(screen.queryByText(/Confiança Média ·/)).toBeNull()
    expect(screen.queryByRole("note")).toBeNull()
    expect(screen.queryByRole("button")).toBeNull()
  })

  it("não medido aparece nomeado, nunca como zero", async () => {
    mockarApi({ confianca: comMedicao() })
    render(<ConfiancaApp />)
    const a = await screen.findByRole("article", { name: "Seção A" })
    expect(within(a).getByText("não medido")).toBeInTheDocument()
    expect(within(a).getByText(/apoiado em 50% do peso avaliado/)).toBeInTheDocument()
    expect(within(a).getByText("⚠ Nota de teste.")).toBeInTheDocument()
    expect(within(a).getByText("Fora desta nota: Subaba Teste.")).toBeInTheDocument()
    const c = screen.getByRole("article", { name: "Seção C" })
    expect(within(c).getByText("—")).toBeInTheDocument()
    expect(within(c).getByText("Nenhum componente desta seção pôde ser medido.")).toBeInTheDocument()
    expect(c.textContent).not.toContain("0%")
    const b = screen.getByRole("article", { name: "Seção B" })
    expect(b.textContent).not.toContain("apoiado em")
    expect(screen.getByText("Configurações")).toBeInTheDocument()
  })

  it("medição vencida ganha o aviso para recalcular", async () => {
    mockarApi({ confianca: comMedicao({ vencida: true, idade: "ha 10 dias" }) })
    render(<ConfiancaApp />)
    expect(await screen.findByRole("note")).toHaveTextContent("Medição de mais de 7 dias")
  })

  it("tabela de rigor com ✓, ✗ e —; some quando não há rigor", async () => {
    mockarApi({ confianca: comMedicao() })
    const { unmount } = render(<ConfiancaApp />)
    const tabela = await screen.findByTestId("confianca-rigor")
    const linhas = within(tabela).getAllByRole("row")
    expect(linhas[1].textContent).toContain("✓passou")
    expect(linhas[1].textContent).toContain("—não declarada")
    expect(linhas[2].textContent).toContain("✗falhou")
    unmount()
    vi.unstubAllGlobals()
    mockarApi({ confianca: comMedicao({ rigor: null }) })
    render(<ConfiancaApp />)
    await screen.findByTestId("confianca-geral")
    expect(screen.queryByTestId("confianca-rigor")).toBeNull()
    expect(screen.getByText("Como ler")).toBeInTheDocument()
    expect(screen.getByText("≥ 75%")).toBeInTheDocument()
  })

  it("erro da API mostra o alerta com nova tentativa", async () => {
    mockarApi({})
    render(<ConfiancaApp />)
    const alerta = await screen.findByRole("alert")
    expect(alerta).toHaveTextContent("Não foi possível carregar")
    fireEvent.click(within(alerta).getByRole("button", { name: "Tentar de novo" }))
  })
})
