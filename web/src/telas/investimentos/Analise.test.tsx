import { fireEvent, render, screen, within } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import {
  acoesFixture, alertasFixture, chatGeralFixture, chatsDeClasse, baseInvFixture, editorPrecoMedioFixture, exteriorFixture, fiisFixture, tesouroFixture, desempenhoFixture, posicoesFixture, desempenhoVazioFixture, mockarApi, stressFixture, stressIndisponivelFixture, valuationPortfolioFixture, visaoGeralFixture, visaoGeralSemPosicoesFixture,
} from "@/test/investimentos"
import { moeda } from "@/lib/format"
import { Analise } from "./Analise"

vi.mock("recharts", async (original) => {
  const { comContainerFixo } = await import("@/test/recharts")
  return comContainerFixo(await original<typeof import("recharts")>())
})

beforeEach(() => { window.location.hash = "#/investimentos?aba=analise" })
afterEach(() => vi.unstubAllGlobals())

const abaAnalise = baseInvFixture.abas.find((a) => a.id === "analise")!

const montar = (corpos: Record<string, unknown> = {}) => {
  mockarApi({ "visao-geral": visaoGeralFixture, "chat-geral": chatGeralFixture, ...chatsDeClasse, desempenho: desempenhoFixture, posicoes: posicoesFixture, exterior: exteriorFixture, tesouro: tesouroFixture, stress: stressFixture, "valuation-portfolio": valuationPortfolioFixture, "preco-medio": editorPrecoMedioFixture, ...corpos })
  return render(<Analise aba={abaAnalise} />)
}

const abrirStress = async () => fireEvent.click(await screen.findByRole("tab", { name: "🌪️ Stress" }))

describe("Análise do Portfólio", () => {
  it("mostra o título e as sete subabas na ordem do Streamlit", async () => {
    montar()
    expect(screen.getByRole("heading", { name: "🔍 Análise do Portfólio" })).toBeInTheDocument()
    const trilho = screen.getByRole("tablist", { name: "Análise do Portfólio" })
    expect(within(trilho).getAllByRole("tab").map((t) => t.getAttribute("aria-label"))).toEqual(
      ["📋 Visão Geral", "📈 Ações", "🏢 FIIs", "🏦 Tesouro", "🌎 Exterior", "🔔 Alertas", "🌪️ Stress"])
    await screen.findByTestId("kpi-analise-investido")
  })

  it("subaba indisponível mostra a nota do Streamlit", async () => {
    mockarApi({ "visao-geral": visaoGeralFixture })
    const aba = { ...abaAnalise, subabas: abaAnalise.subabas!.map((s) => (s.id === "fiis" ? { ...s, disponivel: false } : s)) }
    render(<Analise aba={aba} />)
    fireEvent.click(screen.getByRole("tab", { name: "🏢 FIIs" }))
    expect(await screen.findByText("Esta subaba ainda está no modo legado (Streamlit).")).toBeInTheDocument()
  })
})

describe("Análise › Ações, FIIs e Alertas (subabas)", () => {
  it("cada subaba abre a sua tela", async () => {
    montar({ acoes: acoesFixture, fiis: fiisFixture, alertas: alertasFixture })
    fireEvent.click(screen.getByRole("tab", { name: "📈 Ações" }))
    expect(await screen.findByTestId("fund-AAAA3")).toBeInTheDocument()
    fireEvent.click(screen.getByRole("tab", { name: "🏢 FIIs" }))
    expect(await screen.findByTestId("fund-CCCC11")).toBeInTheDocument()
    fireEvent.click(screen.getByRole("tab", { name: "🔔 Alertas" }))
    expect(await screen.findByTestId("alerta-red")).toBeInTheDocument()
  })
})

describe("Análise › Exterior (subaba)", () => {
  it("a subaba Exterior abre a tela", async () => {
    montar()
    fireEvent.click(screen.getByRole("tab", { name: "🌎 Exterior" }))
    expect(await screen.findByTestId("confronto-USAA")).toBeInTheDocument()
  })
})

describe("Análise › Visão Geral", () => {
  it("quatro KPIs do resumo com valor e detalhe, e os cartões de classe", async () => {
    montar()
    expect(await screen.findByRole("heading", { name: "📋 Resumo do Portfólio" })).toBeInTheDocument()
    for (const k of visaoGeralFixture.kpis) {
      const card = screen.getByTestId(`kpi-analise-${k.id}`)
      expect(card).toHaveTextContent(k.titulo)
      expect(card).toHaveTextContent(k.valor)
      expect(card).toHaveTextContent(k.detalhe)
    }
    for (const c of visaoGeralFixture.classes) {
      const card = screen.getByTestId(`kpi-analise-${c.id}`)
      expect(card).toHaveTextContent(c.titulo)
      expect(card).toHaveTextContent(c.valor)
      expect(card).toHaveTextContent(c.detalhe)
      expect(card.style.borderLeft).toContain("4px solid")
    }
  })

  it("destaques nas três colunas, com as linhas", async () => {
    montar()
    expect(await screen.findByRole("heading", { name: "🏆 Destaques da Carteira" })).toBeInTheDocument()
    const val = screen.getByRole("list", { name: "🏆 Maior valorização mercado/custo" })
    expect(within(val).getAllByRole("listitem")).toHaveLength(2)
    expect(within(val).getAllByRole("listitem")[0]).toHaveTextContent("AAAA3")
    expect(within(val).getAllByRole("listitem")[0]).toHaveTextContent("▲ 50.0%")
    expect(within(val).getAllByRole("listitem")[0]).toHaveTextContent("R$ 5.000,00")
    const queda = screen.getByRole("list", { name: "📉 Maior queda mercado/custo" })
    expect(within(queda).getByText("▼ 20.0%").getAttribute("style")).toContain("var(--cor-negativo)")
    expect(screen.getByRole("list", { name: "⚖️ Maior Peso" })).toHaveTextContent("BBBB4")
  })

  it("rosca, Top 10 e as duas listas de concentração", async () => {
    montar()
    await screen.findByRole("heading", { name: "🥧 Distribuição por Classe de Ativo" })
    expect(screen.queryByRole("heading", { name: "⚠️ Alertas de Concentração" })).toBeNull()
    expect(screen.getByRole("heading", { name: "🥧 Distribuição por Classe de Ativo" })).toBeInTheDocument()
    expect(screen.getByRole("img", { name: "Distribuição por classe de ativo" })).toBeInTheDocument()
    expect(screen.getByRole("heading", { name: "🏆 Top 10 Posições por Custo" })).toBeInTheDocument()
    expect(screen.getByRole("img", { name: "Top 10 posições por custo" })).toBeInTheDocument()
    expect(screen.getByRole("heading", { name: "📊 Concentração" })).toBeInTheDocument()
    const cls = screen.getByRole("list", { name: "Por Classe de Ativo" })
    expect(within(cls).getAllByRole("listitem")[0]).toHaveTextContent("Ações")
    expect(within(cls).getAllByRole("listitem")[0]).toHaveTextContent("60.0%")
    expect(within(cls).getAllByRole("listitem")[0]).toHaveTextContent("R$ 6.000,00 · 2 ativos")
    const setor = screen.getByRole("list", { name: "Por Setor" })
    expect(within(setor).getAllByRole("listitem")).toHaveLength(2)
    expect(within(setor).getByText("10.0%").getAttribute("style")).toContain("var(--cor-info)")
  })

  it("notas, avisos e detalhe técnico", async () => {
    montar()
    expect(await screen.findByText(/Proventos indisponíveis no momento\./)).toBeInTheDocument()
    expect(screen.queryByText(/ainda está no modo legado/)).toBeNull()
    expect(screen.queryByText(/chat da carteira continua no Streamlit/)).toBeNull()
    expect(screen.getByText(/Proventos indisponíveis no momento\./).closest("ul")).toHaveAttribute("aria-label", "Avisos")
    const detalhe = screen.getByText("Sem cotações ao vivo: valores pelas cotações do snapshot XP.").closest("details")!
    expect(within(detalhe).getByText("Detalhe técnico")).toBeInTheDocument()
    expect(screen.queryByText("Nenhuma posição encontrada.")).toBeNull()
  })

  it("o chat da carteira fecha a Visão Geral, pela rota do chat", async () => {
    montar()
    const chat = await screen.findByRole("region", { name: "Chat da carteira" })
    expect(within(chat).getByRole("heading", { name: chatGeralFixture.titulo })).toBeInTheDocument()
    expect(within(chat).queryByRole("button", { name: "Sugestão sintética" })).toBeNull()
    expect(within(chat).getByRole("textbox", { name: "Sua pergunta" })).toBeInTheDocument()
    expect(within(chat).getByText("Opções de privacidade").closest("details")).not.toHaveAttribute("open")
    const urls = (fetch as unknown as { mock: { calls: string[][] } }).mock.calls.map((c) => c[0])
    expect(urls.some((u) => u.endsWith("/api/chat/carteira/geral"))).toBe(true)
  })

  it("sem posições o chat nem é pedido", async () => {
    montar({ "visao-geral": visaoGeralSemPosicoesFixture })
    await screen.findByText(visaoGeralSemPosicoesFixture.info_sem_posicoes!)
    expect(screen.queryByRole("region", { name: "Chat da carteira" })).toBeNull()
    const urls = (fetch as unknown as { mock: { calls: string[][] } }).mock.calls.map((c) => c[0])
    expect(urls.some((u) => u.includes("/api/chat/"))).toBe(false)
  })

  it("sem posições: mostra o recado, os vazios e o título dos destaques, sem alertas", async () => {
    montar({ "visao-geral": visaoGeralSemPosicoesFixture })
    expect(await screen.findByText("Nenhuma posição encontrada.")).toBeInTheDocument()
    expect(screen.getByText("Cotações não disponíveis no momento.").tagName).toBe("STRONG")
    expect(screen.getByRole("heading", { name: "🏆 Destaques da Carteira" })).toBeInTheDocument()
    expect(screen.queryByText(visaoGeralFixture.titulos_destaques.valorizacao)).toBeNull()
    expect(screen.queryByRole("heading", { name: "⚠️ Alertas de Concentração" })).toBeNull()
    expect(screen.getByText("Sem dados de alocação.")).toBeInTheDocument()
    expect(screen.getByText("Sem posições.")).toBeInTheDocument()
    expect(screen.getByText("Sem dados de setor.")).toBeInTheDocument()
    expect(screen.queryByRole("img")).toBeNull()
    expect(screen.queryByTestId("kpi-analise-classe-0")).toBeNull()
    expect(screen.queryByRole("heading", { name: "Valuation médio do portfólio" })).toBeNull()
  })

  it("com posições: o valuation médio vem depois das posições, por rota própria", async () => {
    montar()
    const titulo = await screen.findByRole("heading", { name: "Valuation médio do portfólio" })
    expect(await screen.findByTestId("kpi-valuation-dy")).toHaveTextContent("8.00%")
    const posicoes = await screen.findByRole("heading", { name: "🗂️ Posições da Carteira" })
    const destaques = screen.getByRole("heading", { name: "🏆 Destaques da Carteira" })
    expect(posicoes.compareDocumentPosition(titulo) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(titulo.compareDocumentPosition(destaques) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    const editor = await screen.findByText(/Preço médio informado por você · 1 ativo/)
    expect(titulo.compareDocumentPosition(editor) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(screen.queryByText(/editor de preço médio ainda está no Streamlit/)).toBeNull()
  })
})

describe("Análise › Stress", () => {
  it("título e subtítulo do Streamlit", async () => {
    montar()
    await abrirStress()
    expect(await screen.findByRole("heading", { name: "🌪️ Stress Tests Históricos" })).toBeInTheDocument()
    expect(screen.getByText("Quanto a carteira de hoje perderia se cada crise passada se repetisse agora — choques "
      + "calibrados em dados B3/BCB. Evento ainda em curso entra com o choque observado até agora.")).toBeInTheDocument()
  })

  it("faixa do pior cenário com as partes em negrito e o tom", async () => {
    montar()
    await abrirStress()
    const faixa = await screen.findByRole("note", { name: "Cenário mais severo para esta carteira" })
    expect(faixa).toHaveTextContent("Se Crise Alfa (2008) acontecesse hoje, a carteira cairia 30.0% — de R$ 10.000,00 para R$ 7.000,00")
    expect(within(faixa).getByText("Crise Alfa").tagName).toBe("STRONG")
    expect(within(faixa).getByText("30.0%").tagName).toBe("STRONG")
    expect(within(faixa).getByText("30.0%").getAttribute("style")).toContain("var(--cor-negativo)")
    expect(within(faixa).getByText("12 meses").getAttribute("style")).toContain("var(--cor-alerta)")
    expect(within(faixa).getByText(/acontecesse hoje/).tagName).not.toBe("STRONG")
  })

  it("três KPIs, gráfico, legenda do eixo e nota em curso", async () => {
    montar()
    await abrirStress()
    await screen.findByTestId("kpi-stress-queda")
    for (const k of stressFixture.kpis) {
      const card = screen.getByTestId(`kpi-stress-${k.id}`)
      expect(card).toHaveTextContent(k.titulo)
      expect(card).toHaveTextContent(k.valor)
      expect(card).toHaveTextContent(k.detalhe)
    }
    expect(screen.getByRole("heading", { name: "📉 Queda estimada por crise" })).toBeInTheDocument()
    expect(screen.getByRole("img", { name: "📉 Queda estimada por crise" })).toBeInTheDocument()
    expect(screen.getByText("Queda do valor de mercado da carteira atual")).toBeInTheDocument()
    expect(screen.getByText("Crise Beta", { selector: "strong" })).toBeInTheDocument()
    expect(screen.getByText(/está em curso: choques observados até agora/)).toBeInTheDocument()
  })

  it("tabelas com os cabeçalhos do Streamlit e números pelo format.ts", async () => {
    montar()
    await abrirStress()
    expect(await screen.findByRole("heading", { name: "🏦 Renda fixa por indexador — Crise Alfa" })).toBeInTheDocument()
    const idx = screen.getByRole("table", { name: "🏦 Renda fixa por indexador — Crise Alfa" })
    expect(within(idx).getAllByRole("columnheader").map((c) => c.textContent))
      .toEqual(["Indexador", "Valor hoje", "Valor pós-choque", "Queda", "Duration (anos)"])
    const linhaIdx = within(idx).getByTestId("linha-IPCA+")
    expect(within(linhaIdx).getAllByRole("cell").map((c) => c.textContent))
      .toEqual(["IPCA+", moeda(2000), moeda(1800), "10,0%", "3,0"])

    expect(screen.getByRole("heading", { name: "🎯 Onde a perda se concentra — Crise Alfa" })).toBeInTheDocument()
    expect(screen.getByText("Contribuição", { selector: "strong" })).toBeInTheDocument()
    const cls = screen.getByRole("table", { name: "🎯 Onde a perda se concentra — Crise Alfa" })
    expect(within(cls).getAllByRole("columnheader").map((c) => c.textContent))
      .toEqual(["Classe", "Valor hoje", "Valor pós-choque", "Queda", "Perda", "Contribuição"])
    expect(within(cls).getByRole("button", { name: "Queda" })).toHaveAttribute("title", "Queda percentual da própria classe.")
    expect(within(cls).getByRole("button", { name: "Contribuição" })).toHaveAttribute("title", "Participação da classe na perda total da carteira.")
    expect(within(within(cls).getByTestId("linha-Ações")).getAllByRole("cell").map((c) => c.textContent))
      .toEqual(["Ações", moeda(6000), moeda(4000), "-33,3%", moeda(2000), "67%"])

    const resumo = screen.getByText("📋 Todos os cenários em números")
    const cen = within(resumo.closest("details")!).getByRole("table")
    expect(within(cen).getAllByRole("columnheader").map((c) => c.textContent))
      .toEqual(["Cenário", "Período", "Valor hoje", "Valor pós-choque", "Queda", "Perda", "Recuperação"])
    expect(within(cen).getByRole("button", { name: "Recuperação" })).toHaveAttribute("title", "Vazio = evento em curso, recuperação não medida.")
    expect(within(within(cen).getByTestId("linha-Crise Alfa")).getAllByRole("cell").map((c) => c.textContent))
      .toEqual(["Crise Alfa", "2008", moeda(10000), moeda(7000), "-30,0%", moeda(3000), "12 meses"])
    expect(within(within(cen).getByTestId("linha-Crise Beta")).getAllByRole("cell").map((c) => c.textContent).at(-1)).toBe("")
  })

  it("como os números são calculados, avisos e detalhe técnico", async () => {
    montar()
    await abrirStress()
    const resumo = await screen.findByText("ℹ️ Como estes números são calculados")
    const itens = within(resumo.closest("details")!).getAllByRole("listitem")
    expect(itens).toHaveLength(5)
    expect(within(itens[0]).getByText("choque por classe de ativo").tagName).toBe("STRONG")
    expect(within(screen.getByRole("list", { name: "Avisos" })).getByText(/TIPCA2029: sem vencimento legível/)).toBeInTheDocument()
    const detalhe = screen.getByText("Detalhe técnico").closest("details")!
    expect(within(detalhe).getByText(/Tesouro Selic recebe o choque de pós-fixado/)).toBeInTheDocument()
  })

  it("indisponível mostra o texto e o aviso, sem KPIs nem gráfico", async () => {
    montar({ stress: stressIndisponivelFixture })
    await abrirStress()
    expect(await screen.findByText("Esta análise não está disponível no momento.")).toBeInTheDocument()
    expect(screen.getByRole("heading", { name: "🌪️ Stress Tests Históricos" })).toBeInTheDocument()
    expect(screen.getByText(/Fonte indisponível: stress tests \(Erro\)\./)).toBeInTheDocument()
    expect(screen.queryByTestId("kpi-stress-queda")).toBeNull()
    expect(screen.queryByRole("img")).toBeNull()
  })

  it("com posições, desenha Posições da Carteira depois do Desempenho; sem posições, não", async () => {
    montar()
    expect(await screen.findByRole("heading", { name: "🗂️ Posições da Carteira" })).toBeInTheDocument()
    expect(screen.getByTestId("pos-total")).toHaveTextContent("Total · 4 ativos")
  })

  it("sem posições na Visão Geral, a seção de Posições não é pedida nem desenhada", async () => {
    montar({ "visao-geral": visaoGeralSemPosicoesFixture })
    await screen.findByText(visaoGeralSemPosicoesFixture.info_sem_posicoes!)
    expect(screen.queryByRole("heading", { name: "🗂️ Posições da Carteira" })).toBeNull()
  })

  describe("Desempenho por Categoria", () => {
    it("mostra a seção com cartões na ordem do payload e botões de período", async () => {
      montar()
      const c1 = await screen.findByTestId("dcat-1")
      expect(c1).toHaveTextContent("1º Ações Brasil")
      expect(c1).toHaveTextContent("+20,0%")
      expect(screen.getByTestId("dcat-2")).toHaveTextContent("2º FIIs")
      expect(screen.getByTestId("dcat-2")).toHaveTextContent("-5,0%")
      const grupo = screen.getByRole("group", { name: "Período" })
      expect(within(grupo).getByRole("button", { name: "12M" })).toHaveAttribute("aria-pressed", "true")
      expect(within(grupo).getByRole("button", { name: "24M" })).toHaveAttribute("aria-pressed", "false")
      const categorias = screen.getByRole("group", { name: "Categoria do desempenho" })
      expect(within(categorias).getByRole("button", { name: "FIIs" })).toBeInTheDocument()
      expect(within(categorias).getByRole("button", { name: "Empresas Americanas" })).toBeInTheDocument()
      fireEvent.click(within(categorias).getByRole("button", { name: "FIIs" }))
      expect(screen.getByTestId("dcat-2")).toBeInTheDocument()
      expect(screen.queryByTestId("dcat-1")).toBeNull()
      expect(screen.queryByRole("list", { name: desempenhoFixture.eventos_titulo })).toBeNull()
      expect(screen.queryByText(desempenhoFixture.eventos[0].descricao)).toBeNull()
      expect(screen.getByText(desempenhoFixture.rodape)).toBeInTheDocument()
    })

    it("mostra a metodologia em details com tabela e legenda", async () => {
      montar()
      const resumo = await screen.findByText(desempenhoFixture.metodologia.titulo)
      const detalhes = resumo.closest("details")!
      expect(within(detalhes).getByRole("table")).toBeInTheDocument()
      expect(within(detalhes).getAllByText("Preços diários")).toHaveLength(2)
      expect(within(detalhes).getByText(desempenhoFixture.metodologia.caption)).toBeInTheDocument()
    })

    it("clicar em 24M pede ?periodo=24M e grava periodo_cat na URL", async () => {
      montar()
      await screen.findByTestId("dcat-1")
      fireEvent.click(within(screen.getByRole("group", { name: "Período" })).getByRole("button", { name: "24M" }))
      await vi.waitFor(() => {
        const urls = (fetch as unknown as { mock: { calls: string[][] } }).mock.calls.map((c) => c[0])
        expect(urls.some((u) => u.includes("/analise/desempenho?periodo=24M"))).toBe(true)
      })
      expect(window.location.hash).toContain("periodo_cat=24M")
    })

    it("sem séries mostra o texto vazio", async () => {
      montar({ desempenho: desempenhoVazioFixture })
      expect(await screen.findByText(desempenhoVazioFixture.vazio)).toBeInTheDocument()
      expect(screen.queryByTestId("dcat-1")).not.toBeInTheDocument()
    })

    it("não aparece sem posições", async () => {
      montar({ "visao-geral": visaoGeralSemPosicoesFixture })
      await screen.findByText(visaoGeralSemPosicoesFixture.info_sem_posicoes!)
      expect(screen.queryByRole("group", { name: "Período" })).not.toBeInTheDocument()
    })
  })
})
