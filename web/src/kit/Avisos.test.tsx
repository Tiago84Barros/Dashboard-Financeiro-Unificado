import { render, screen } from "@testing-library/react"
import { describe, expect, it } from "vitest"
import { Avisos } from "./Avisos"

describe("Avisos", () => {
  it("lista os avisos", () => {
    render(<Avisos avisos={["a", "b"]} />)
    expect(screen.getByLabelText("Avisos").querySelectorAll("li")).toHaveLength(2)
  })
  it("sem avisos não desenha nada", () => {
    const { container } = render(<Avisos avisos={[]} />)
    expect(container).toBeEmptyDOMElement()
  })
})
