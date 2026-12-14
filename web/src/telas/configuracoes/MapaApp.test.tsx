import { fireEvent, render, screen, within } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { mockarApi } from "@/test/cnpj"
import type { Mapa } from "./tipos"
import { MapaApp } from "./MapaApp"
import { TelaConfiguracoes } from "./Tela"

// Árvore 100% sintética (repositório público).
const mapa: Mapa = {
  data_mapa: "01/12/2026",
  numeros: { telas: 2, partes: 7, so_admin: 1 },
  raiz: {
    nome: "App Teste", explicacao: "Raiz.", so_admin: false, bastidores: false,
    filhos: [
      { nome: "Tela Alfa", resumo: "Resumo da alfa", grupo: "Grupo Um", cor: 1, so_admin: false, bastidores: false,
        filhos: [
          { nome: "Extrato Ação", resumo: "Lista os lançamentos", explicacao: "Explica o extrato.", so_admin: true, bastidores: false, filhos: [] },
          { nome: "Ramo Fundo", resumo: "Tem filhos", so_admin: false, bastidores: false,
            filhos: [{ nome: "Folha Funda", explicacao: "Bem no fundo.", so_admin: false, bastidores: false, filhos: [] }] },
        ] },
      { nome: "Tela Beta", resumo: "Resumo da beta", grupo: "Grupo Dois", cor: 2, so_admin: false, bastidores: false,
        filhos: [{ nome: "Parte Beta", explicacao: "Fala de extrato também.", so_admin: false, bastidores: false, filhos: [] }] },
      { nome: "Bastidores", resumo: "Por trás", cor: 9, so_admin: false, bastidores: true,
        filhos: [{ nome: "Rotina", so_admin: false, bastidores: false, filhos: [] }] },
    ],
  },
}

beforeEach(() => { window.location.hash = "#/configuracoes" })
afterEach(() => vi.unstubAllGlobals())

describe("Mapa do App", () => {
  it("mostra os números do topo, as telas do menu e a data do mapa", async () => {
    const api = mockarApi({ mapa })
    render(<MapaApp />)
    expect((await screen.findByTestId("mapa-telas")).textContent).toContain("2")
    expect(screen.getByTestId("mapa-partes").textContent).toContain("7")
    expect(screen.getByTestId("mapa-admin").textContent).toContain("1")
    expect(api.ultima("mapa")?.pathname).toBe("/api/configuracoes/mapa")
    expect(screen.getByText("Tela Alfa")).toBeInTheDocument()
    expect(screen.getByText("Grupo Um")).toBeInTheDocument()
    expect(screen.getByText(/em 01\/12\/2026\./)).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Abrir Tela Alfa: 2 partes" })).toHaveTextContent("2 partes ›")
  })

  it("bastidores e tudo abaixo deles saem tracejados", async () => {
    mockarApi({ mapa })
    render(<MapaApp />)
    await screen.findByText("Bastidores")
    const caixas = screen.getAllByRole("listitem").filter((li) => li.dataset.testid?.startsWith("mapa-caixa-"))
    const bast = caixas.find((li) => li.textContent?.includes("Bastidores"))!
    expect(bast.style.borderStyle).toBe("dashed")
    expect(caixas.find((li) => li.textContent?.includes("Tela Alfa"))!.style.borderStyle).toBe("solid")
    fireEvent.click(screen.getByRole("button", { name: "Abrir Bastidores: 1 parte" }))
    expect(screen.getByTestId("mapa-atual").style.borderStyle).toBe("dashed")
    const rotina = screen.getAllByRole("listitem").find((li) => li.textContent?.includes("Rotina"))!
    expect(rotina.style.borderStyle).toBe("dashed")
  })

  it("abre um ramo, lê e fecha a folha, desce mais e volta pela trilha", async () => {
    mockarApi({ mapa })
    render(<MapaApp />)
    fireEvent.click(await screen.findByRole("button", { name: "Abrir Tela Alfa: 2 partes" }))
    const atual = screen.getByTestId("mapa-atual")
    expect(within(atual).getByText("Tela Alfa")).toBeInTheDocument()
    expect(within(atual).getByText("2 partes abaixo")).toBeInTheDocument()
    const extrato = screen.getAllByRole("listitem").find((li) => li.textContent?.includes("Extrato Ação"))!
    expect(within(extrato).getByText("só administrador")).toBeInTheDocument()

    const ler = screen.getByRole("button", { name: "Ler Extrato Ação" })
    expect(ler).toHaveAttribute("aria-expanded", "false")
    expect(screen.queryByText("Explica o extrato.")).not.toBeInTheDocument()
    fireEvent.click(ler)
    expect(screen.getByText("Explica o extrato.")).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Fechar Extrato Ação" })).toHaveAttribute("aria-expanded", "true")
    fireEvent.click(screen.getByRole("button", { name: "Fechar Extrato Ação" }))
    expect(screen.queryByText("Explica o extrato.")).not.toBeInTheDocument()

    fireEvent.click(screen.getByRole("button", { name: "Abrir Ramo Fundo: 1 parte" }))
    const trilha = screen.getByRole("navigation", { name: "Caminho no mapa" })
    expect(within(trilha).getByText("Ramo Fundo")).toHaveAttribute("aria-current", "location")
    fireEvent.click(within(trilha).getByRole("button", { name: "‹ Voltar" }))
    expect(within(screen.getByTestId("mapa-atual")).getByText("Tela Alfa")).toBeInTheDocument()
    fireEvent.click(within(screen.getByRole("navigation", { name: "Caminho no mapa" })).getByRole("button", { name: "Dashboard Financeiro" }))
    expect(screen.queryByRole("button", { name: "‹ Voltar" })).not.toBeInTheDocument()
  })

  it("nível sem filhos diz que é a última parte do ramo", async () => {
    mockarApi({ mapa: { ...mapa, numeros: { telas: 0, partes: 0, so_admin: 0 }, raiz: { ...mapa.raiz, filhos: [] } } })
    render(<MapaApp />)
    expect(await screen.findByText("Esta é a última parte deste ramo.")).toBeInTheDocument()
  })

  it("busca sem acento, nome primeiro, e leva até a parte achada já aberta", async () => {
    mockarApi({ mapa })
    render(<MapaApp />)
    const busca = await screen.findByRole("searchbox", { name: "Procurar no mapa" })
    fireEvent.change(busca, { target: { value: "e" } })
    expect(screen.queryByTestId("mapa-achados")).not.toBeInTheDocument()
    fireEvent.change(busca, { target: { value: "EXTRATO acao" } })
    expect(within(screen.getByTestId("mapa-achados")).getByText("1 parte encontrada")).toBeInTheDocument()
    fireEvent.change(busca, { target: { value: "extrato" } })
    const achados = screen.getByTestId("mapa-achados")
    expect(within(achados).getByText("2 partes encontradas")).toBeInTheDocument()
    const botoes = within(achados).getAllByRole("button")
    expect(botoes[0].textContent).toContain("Extrato Ação")
    expect(botoes[0].textContent).toContain("Tela Alfa")
    expect(botoes[1].textContent).toContain("Parte Beta")
    fireEvent.click(botoes[0])
    expect(screen.queryByTestId("mapa-achados")).not.toBeInTheDocument()
    expect(within(screen.getByTestId("mapa-atual")).getByText("Tela Alfa")).toBeInTheDocument()
    expect(screen.getByText("Explica o extrato.")).toBeInTheDocument()

    fireEvent.change(busca, { target: { value: "tela alfa" } })
    expect(within(screen.getByTestId("mapa-achados")).getByText("Tela do menu")).toBeInTheDocument()
    fireEvent.change(busca, { target: { value: "zzzz" } })
    expect(screen.getByText("Nada encontrado. Tente outra palavra.")).toBeInTheDocument()
  })

  it("mapa fora do ar mostra o erro com nova tentativa", async () => {
    mockarApi({})
    render(<MapaApp />)
    expect(await screen.findByRole("alert")).toHaveTextContent("Não foi possível carregar")
  })
})

describe("Tela de Configurações", () => {
  it("abre com o cabeçalho, as abas na ordem do Streamlit e o aviso do que falta migrar", async () => {
    mockarApi({ mapa, confianca: { faixas: { alta: 75, media: 55 }, validade_dias: 7, sem_afirmacao: [], medicao: null } })
    render(<TelaConfiguracoes />)
    expect(screen.getByRole("heading", { name: "Central de Configurações" })).toBeInTheDocument()
    const aviso = screen.getByText(/continuam no app Streamlit/).textContent ?? ""
    expect(aviso).toContain("As abas Geral, Atualização de dados, Dados de mercado, Banco de dados e Segurança gravam")
    // A fatura do cartão já importa pela web; só as outras importações seguem no Streamlit.
    expect(aviso).toContain("a fatura do cartão, o extrato bancário e o extrato da empresa")
    expect(aviso).toContain("extrato da empresa (CNPJ) já importam pela web; investimentos continuam no app Streamlit")
    for (const migrada of ["Grau de Confiança", "Restrições", "Documentação", "atualizam", "criam tabelas"]) expect(aviso).not.toContain(migrada)
    expect(screen.getAllByRole("tab").map((a) => a.textContent)).toEqual(["⚙️ Geral", "🎯 Grau de Confiança", "🧭 Restrições", "🔁 Atualização de dados", "🔄 Dados de mercado", "🗄️ Banco de dados", "🔒 Segurança", "🗺️ Mapa do App", "📚 Documentação"])
    fireEvent.click(screen.getByRole("tab", { name: "🗺️ Mapa do App" }))
    expect(await screen.findByTestId("mapa-telas")).toBeInTheDocument()
  })
})
