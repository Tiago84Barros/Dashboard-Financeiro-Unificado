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
    expect(within(sec).getByRole("table", { name: "Qualidade por classe" })).toHaveTextContent("sem leitura")
    // As classes em barras; a tabela com os mesmos números abre num botão.
    expect(within(sec).queryByRole("table", { name: "Distribuição por classe" })).not.toBeInTheDocument()
    expect(within(sec).getAllByText("Estratégia")).toHaveLength(2)
    fireEvent.click(within(sec).getByRole("button", { name: "Mostrar valores" }))
    fireEvent.click(within(sec).getByRole("button", { name: "Como ler" }))
    const dist = within(sec).getByRole("table", { name: "Distribuição por classe" })
    expect(within(dist).getByText("+30,0 pp")).toHaveTextContent("(acentuada)")
    expect(within(dist).getByText("-30,0 pp")).not.toHaveTextContent("(acentuada)")
    expect(within(sec).getByText("Ações acima do modelo.")).toBeInTheDocument()
    expect(within(sec).getByRole("note")).toHaveTextContent("Um ativo sem leitura de qualidade.")
    expect(within(sec).getByText("Base dos pesos: carteira inteira.")).toBeInTheDocument()
  })

  it("seções: substituições abertas com o par que entra; divergência vazia diz por quê", () => {
    render(<Confronto c={confrontoFixture!} />)
    const subst = screen.getByText("🔁 Substituições sugeridas no mesmo segmento (1)").closest("details")!
    expect(subst.open).toBe(true)
    expect(within(subst).getByText("CCCC3")).toBeInTheDocument()
    expect(within(subst).getByText("troca por")).toBeInTheDocument()
    expect(within(subst).getByText("Sem substituto claramente superior no segmento")).toBeInTheDocument()
    expect(within(subst).getByText("DDDD3: pior no preço")).toBeInTheDocument()
    const div = screen.getByText("⚖️ Divergências de peso e o porquê (0)").closest("details")!
    expect(div.open).toBe(false)
    expect(within(div).getByText(/Nenhum ativo da sua carteira diverge/)).toBeInTheDocument()
    const cand = screen.getByText("➕ Ativos do modelo fora da sua carteira (1 candidato)").closest("details")!
    expect(within(cand).getByText("Peso no modelo 4,0% · qualidade forte")).toBeInTheDocument()
  })

  it("indisponível: só o título e o motivo curto, sem seções", () => {
    render(<Confronto c={{ titulo_secao: "🌐 Sua carteira × Portfólio Global", titulo: "Sua carteira × modelo",
                           disponivel: false, texto: "Não disponível." }} />)
    expect(screen.getByText("Não disponível.")).toBeInTheDocument()
    expect(screen.queryByRole("table")).not.toBeInTheDocument()
    expect(document.querySelectorAll("details")).toHaveLength(0)
  })
})
