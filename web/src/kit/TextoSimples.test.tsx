import { render, screen, within } from "@testing-library/react"
import { describe, expect, it } from "vitest"
import { TextoSimples } from "./TextoSimples"

describe("TextoSimples", () => {
  it("monta negrito, itálico, lista numerada e lista com marcadores", () => {
    const { container } = render(<TextoSimples texto={"**Título**\n\n1. **A** — um\n2. B com *ênfase*\n\n- x\n- y"} />)
    expect(container.querySelector("strong")?.textContent).toBe("Título")
    const ol = container.querySelector("ol")!
    expect(within(ol).getAllByRole("listitem")).toHaveLength(2)
    expect(within(ol).getAllByRole("listitem")[0].querySelector("strong")?.textContent).toBe("A")
    expect(container.querySelector("em")?.textContent).toBe("ênfase")
    expect(within(container.querySelector("ul")!).getAllByRole("listitem")).toHaveLength(2)
  })

  it("mostra HTML como texto literal, sem criar elemento", () => {
    const { container } = render(<TextoSimples texto="<b>não</b>" />)
    expect(screen.getByText("<b>não</b>")).toBeTruthy()
    expect(container.querySelector("b")).toBeNull()
  })

  it("ignora linhas em branco e separa parágrafo, lista com marcadores e lista numerada", () => {
    const { container } = render(<TextoSimples texto={"a\n\n- b\n- c\n\n1. d"} />)
    expect(container.querySelectorAll("p")).toHaveLength(1)
    expect(container.querySelectorAll("ul > li")).toHaveLength(2)
    expect(container.querySelectorAll("ol > li")).toHaveLength(1)
  })
})
