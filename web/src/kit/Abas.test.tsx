import { act, fireEvent, render, screen } from "@testing-library/react"
import { beforeEach, describe, expect, it } from "vitest"
import { Abas } from "./Abas"

const abas = [
  { id: "um", rotulo: "Um", conteudo: <p>conteúdo um</p> },
  { id: "dois", rotulo: "Dois", conteudo: <p>conteúdo dois</p> },
]

describe("Abas", () => {
  beforeEach(() => { window.location.hash = "#/tela" })

  it("abre na primeira aba e só monta o conteúdo dela", () => {
    render(<Abas rotulo="Seções" abas={abas} />)
    expect(screen.getByRole("tab", { name: "Um" }).getAttribute("aria-selected")).toBe("true")
    expect(screen.getByText("conteúdo um")).toBeInTheDocument()
    expect(screen.queryByText("conteúdo dois")).not.toBeInTheDocument()
  })
  it("primeiro nível é segmentado; subaba vira etiqueta", () => {
    render(<><Abas rotulo="Seções" abas={abas} /><Abas rotulo="Detalhe" abas={abas} nome="subaba" /></>)
    expect(screen.getByRole("tablist", { name: "Seções" }).className).toBe("abas-segmentadas")
    expect(screen.getByRole("tablist", { name: "Detalhe" }).className).toBe("abas-etiquetas")
  })
  it("ícone do rótulo sai da vista, mas o nome acessível continua inteiro", () => {
    render(<Abas rotulo="Seções" abas={[{ id: "x", rotulo: "📊 Painel", conteudo: <p>x</p> }]} />)
    const aba = screen.getByRole("tab", { name: "📊 Painel" })
    expect(aba.textContent).toBe("Painel")
  })
  it("lista vazia não quebra e não renderiza nada", () => {
    const { container } = render(<Abas rotulo="Seções" abas={[]} />)
    expect(container).toBeEmptyDOMElement()
  })
  it("clicar numa aba troca o conteúdo e grava a escolha na URL", async () => {
    render(<Abas rotulo="Seções" abas={abas} />)
    fireEvent.click(screen.getByRole("tab", { name: "Dois" }))
    expect(await screen.findByText("conteúdo dois")).toBeInTheDocument()
    expect(window.location.hash).toBe("#/tela?aba=dois")
  })
  it("a URL manda: aba da query abre direto, e id inválido cai na primeira", async () => {
    window.location.hash = "#/tela?aba=dois"
    const { unmount } = render(<Abas rotulo="Seções" abas={abas} />)
    expect(screen.getByText("conteúdo dois")).toBeInTheDocument()
    unmount()
    window.location.hash = "#/tela?aba=nao_existe"
    render(<Abas rotulo="Seções" abas={abas} />)
    expect(screen.getByText("conteúdo um")).toBeInTheDocument()
  })
  const tecla = (rotulo: string, key: string) =>
    fireEvent.keyDown(screen.getByRole("tab", { name: rotulo }), { key })
  const confere = (rotulo: string, id: string) => {
    const aba = screen.getByRole("tab", { name: rotulo })
    expect(aba.getAttribute("aria-selected")).toBe("true")
    expect(window.location.hash).toBe(`#/tela?aba=${id}`)
    expect(document.activeElement).toBe(aba)
  }
  const tres = [...abas, { id: "tres", rotulo: "Três", conteudo: <p>conteúdo três</p> }]

  it("seta direita seleciona a próxima aba, grava na URL e move o foco", async () => {
    render(<Abas rotulo="Seções" abas={abas} />)
    tecla("Um", "ArrowRight")
    expect(await screen.findByText("conteúdo dois")).toBeInTheDocument()
    confere("Dois", "dois")
  })
  it("seta esquerda seleciona a aba anterior e move o foco", async () => {
    window.location.hash = "#/tela?aba=dois"
    render(<Abas rotulo="Seções" abas={abas} />)
    tecla("Dois", "ArrowLeft")
    expect(await screen.findByText("conteúdo um")).toBeInTheDocument()
    confere("Um", "um")
  })
  it("seta direita na última aba volta para a primeira", async () => {
    window.location.hash = "#/tela?aba=dois"
    render(<Abas rotulo="Seções" abas={abas} />)
    tecla("Dois", "ArrowRight")
    expect(await screen.findByText("conteúdo um")).toBeInTheDocument()
    confere("Um", "um")
  })
  it("seta esquerda na primeira aba vai para a última", async () => {
    render(<Abas rotulo="Seções" abas={abas} />)
    tecla("Um", "ArrowLeft")
    expect(await screen.findByText("conteúdo dois")).toBeInTheDocument()
    confere("Dois", "dois")
  })
  it("End vai para a última aba", async () => {
    render(<Abas rotulo="Seções" abas={tres} />)
    tecla("Um", "End")
    expect(await screen.findByText("conteúdo três")).toBeInTheDocument()
    confere("Três", "tres")
  })
  it("Home vai para a primeira aba", async () => {
    window.location.hash = "#/tela?aba=tres"
    render(<Abas rotulo="Seções" abas={tres} />)
    tecla("Três", "Home")
    expect(await screen.findByText("conteúdo um")).toBeInTheDocument()
    confere("Um", "um")
  })
  it("não rouba o foco no primeiro render nem ao clicar", async () => {
    render(<Abas rotulo="Seções" abas={abas} />)
    expect(document.activeElement).toBe(document.body)
    fireEvent.click(screen.getByRole("tab", { name: "Dois" }))
    expect(await screen.findByText("conteúdo dois")).toBeInTheDocument()
    expect(document.activeElement).toBe(document.body)
  })
  it("usa o nome do parâmetro pedido (subabas)", async () => {
    render(<Abas rotulo="Subseções" abas={abas} nome="subaba" />)
    fireEvent.click(screen.getByRole("tab", { name: "Dois" }))
    await act(async () => {})
    expect(window.location.hash).toBe("#/tela?subaba=dois")
  })
})
