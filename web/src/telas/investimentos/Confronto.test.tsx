import { fireEvent, render, screen, within } from "@testing-library/react"
import { describe, expect, it } from "vitest"
import { confrontoFixture } from "@/test/investimentos"
import { Confronto } from "./Confronto"

describe("Confronto com o Portfólio Global (4g2)", () => {
  it("mostra os quatro indicadores, as tabelas por classe, as leituras e o aviso", () => {
    render(<Confronto c={confrontoFixture!} />)
    const sec = screen.getByRole("region", { name: "🌐 Sua carteira × Portfólio Global" })
    expect(within(sec).getByText("Qualidade média · sua carteira")).toBeInTheDocument()
    expect(within(sec).getByText("(2,1)")).toBeInTheDocument()
    expect(within(sec).getByText("5,0%")).toBeInTheDocument()
    expect(within(sec).getByText("da base já em ativos do modelo")).toBeInTheDocument()
    // As classes em pizza; as tabelas com os números exatos abrem num botão.
    expect(within(sec).queryByRole("table")).not.toBeInTheDocument()
    for (const p of ["Sua carteira hoje", "Carteira modelo", "Sua estratégia"])
      expect(within(sec).getByRole("img", { name: `${p}: divisão por classe` })).toBeInTheDocument()
    const dif = within(sec).getByRole("list", { name: "Diferença para o modelo, por classe" })
    expect(within(dif).getByText("+30,0 pp")).toHaveTextContent("(diferença acentuada)")
    expect(within(dif).getByText("-30,0 pp")).not.toHaveTextContent("acentuada")
    expect(within(sec).queryByText("Ações acima do modelo.")).not.toBeInTheDocument()
    fireEvent.click(within(sec).getByRole("button", { name: "Ações · Mudar" }))
    fireEvent.click(within(sec).getByRole("button", { name: "Mostrar valores" }))
    fireEvent.click(within(sec).getByRole("button", { name: "Como ler" }))
    expect(within(sec).getByRole("table", { name: "Qualidade por classe" })).toHaveTextContent("sem leitura")
    const dist = within(sec).getByRole("table", { name: "Distribuição por classe" })
    expect(within(dist).getByText("+30,0 pp")).toHaveTextContent("(acentuada)")
    expect(within(dist).getByText("-30,0 pp")).not.toHaveTextContent("(acentuada)")
    expect(within(sec).getByText("Ações acima do modelo.")).toBeInTheDocument()
    expect(within(sec).getByRole("note")).toHaveTextContent("Um ativo sem leitura de qualidade.")
    expect(within(sec).getByText("Base dos pesos: carteira inteira.")).toBeInTheDocument()
  })

  it("classe que falta na conta vira fatia cinza; pizza sem dado não aparece", () => {
    const c = confrontoFixture!
    render(<Confronto c={{ ...c, distribuicao: c.distribuicao!.map((l) => ({ ...l, valores: { ...l.valores, real: 40, estrategia: null } })) }} />)
    expect(screen.getByText("Fora destas classes")).toBeInTheDocument()
    expect(screen.queryByRole("img", { name: "Sua estratégia: divisão por classe" })).not.toBeInTheDocument()
  })

  it("alvo ausente em uma classe não vira zero: a pizza avisa qual falta", () => {
    const c = confrontoFixture!
    render(<Confronto c={{ ...c, distribuicao: c.distribuicao!.map((l) => l.rotulo === "Renda fixa"
      ? { ...l, valores: { ...l.valores, estrategia: null }, estrategia: "—" } : l) }} />)
    expect(screen.getByRole("img", { name: "Sua estratégia: divisão por classe" })).toBeInTheDocument()
    expect(screen.getByText("Sem alvo conhecido: Renda fixa.")).toBeInTheDocument()
    expect(screen.getByText("Sem alvo conhecido ou fora destas classes")).toBeInTheDocument()
    expect(screen.queryByText("Fora destas classes")).not.toBeInTheDocument()
  })

  it("seções começam fechadas; cada uma abre num botão, com o porquê sob pedido", () => {
    render(<Confronto c={confrontoFixture!} />)
    expect(screen.queryByText("CCCC3")).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole("button", { name: "🔁 Substituições sugeridas no mesmo segmento (1)" }))
    expect(screen.getByText("CCCC3")).toBeInTheDocument()
    expect(screen.getByText("troca por")).toBeInTheDocument()
    expect(screen.getByText("Sem substituto claramente superior no segmento")).toBeInTheDocument()
    expect(screen.queryByText("DDDD3: pior no preço")).not.toBeInTheDocument()
    screen.getAllByRole("button", { name: "Por quê?" }).forEach((x) => fireEvent.click(x))
    expect(screen.getByText("DDDD3: pior no preço")).toBeInTheDocument()
    fireEvent.click(screen.getByRole("button", { name: "⚖️ Divergências de peso e o porquê (0)" }))
    expect(screen.getByText(/Nenhum ativo da sua carteira diverge/)).toBeInTheDocument()
    expect(screen.queryByText("CCCC3")).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole("button", { name: "➕ Ativos do modelo fora da sua carteira (1 candidato)" }))
    expect(screen.getByText("Peso no modelo 4,0% · qualidade forte")).toBeInTheDocument()
  })

  it("indisponível: só o título e o motivo curto, sem seções", () => {
    render(<Confronto c={{ titulo_secao: "🌐 Sua carteira × Portfólio Global", titulo: "Sua carteira × modelo",
                           disponivel: false, texto: "Não disponível." }} />)
    expect(screen.getByText("Não disponível.")).toBeInTheDocument()
    expect(screen.queryByRole("table")).not.toBeInTheDocument()
    expect(document.querySelectorAll("details")).toHaveLength(0)
  })
})
