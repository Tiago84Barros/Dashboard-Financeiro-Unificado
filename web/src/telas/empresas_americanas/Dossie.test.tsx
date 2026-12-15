import { afterEach, describe, expect, it, vi } from "vitest"
import { cleanup, fireEvent, render, screen } from "@testing-library/react"
import { ConteudoDossieEua, DossieEmpresaEua } from "./Dossie"
import type { DossieEua } from "./tipos"

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

// Tudo sintético: ticker USAA, textos inventados.
const dossie: DossieEua = {
  symbol: "USAA", disponivel: true, vazio: null,
  avisos: ["COBERTURA: sem fluxo de caixa de 2 anos"], detalhes: [],
  selo: { rotulo: "Crescimento", tom: "info" },
  classificacao: "Receita cresce com margem estável.",
  flags: { risco: ["Dívida acima de 4x EBITDA"], contexto: ["CONTEXTO: setor cíclico"] },
  tese: ["Margem alta", "Caixa líquido"], invalidacao: ["Margem abaixo de 10%"],
}

function abrir() {
  const det = screen.getByTestId("dossie-eua") as HTMLDetailsElement
  det.open = true
  fireEvent(det, new Event("toggle"))
}

describe("ConteudoDossieEua", () => {
  it("mostra selo, motivo, bandeiras por severidade e as duas listas", () => {
    render(<ConteudoDossieEua d={dossie} />)
    expect(screen.getByTestId("selo-dossie").textContent).toBe("Crescimento")
    expect(screen.getByText("Receita cresce com margem estável.")).toBeTruthy()
    expect(screen.getByRole("alert").textContent).toBe("Dívida acima de 4x EBITDA")
    expect(screen.getByText("CONTEXTO: setor cíclico")).toBeTruthy()
    expect(screen.getByText("⚠️ COBERTURA: sem fluxo de caixa de 2 anos")).toBeTruthy()
    expect(screen.getByText("Tese / pontos fortes")).toBeTruthy()
    expect(screen.getByText("Caixa líquido")).toBeTruthy()
    expect(screen.getByText("Margem abaixo de 10%")).toBeTruthy()
  })

  it("dossiê indisponível vira estado vazio com o aviso e sem selo", () => {
    render(<ConteudoDossieEua d={{ ...dossie, disponivel: false, selo: null,
      vazio: "Esta análise não está disponível no momento.",
      avisos: ["Dossiê indisponível para USAA: sem dados"], flags: { risco: [], contexto: [] }, tese: [],
      invalidacao: [] }} />)
    expect(screen.getByRole("status").textContent).toBe("Esta análise não está disponível no momento.")
    expect(screen.getByText("⚠️ Dossiê indisponível para USAA: sem dados")).toBeTruthy()
    expect(screen.queryByTestId("selo-dossie")).toBeNull()
  })
})

describe("DossieEmpresaEua", () => {
  it("só pede o dossiê quando a seção é aberta", async () => {
    const fn = vi.fn(async (_u: string) => new Response(JSON.stringify(dossie)))
    vi.stubGlobal("fetch", fn)
    render(<DossieEmpresaEua symbol="USAA" />)
    expect(fn).not.toHaveBeenCalled()
    abrir()
    expect(await screen.findByTestId("selo-dossie")).toBeTruthy()
    expect(new URL(String(fn.mock.calls[0][0]), "http://localhost").pathname)
      .toBe("/api/empresas-americanas/empresa/USAA/dossie")
  })

  it("falha da API mostra o erro com nova tentativa", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({ detail: "Falhou." }), { status: 500 })))
    render(<DossieEmpresaEua symbol="USAA" />)
    abrir()
    expect(await screen.findByText("Tentar de novo")).toBeTruthy()
  })
})
