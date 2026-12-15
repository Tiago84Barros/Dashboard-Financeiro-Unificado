import { fireEvent, render, screen } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"
import { BaixarJson } from "./BaixarJson"

afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals() })

describe("BaixarJson", () => {
  it("baixa o conteúdo da API como JSON, com o nome de arquivo da API", async () => {
    const blobs: Blob[] = []
    vi.stubGlobal("URL", { ...URL, createObjectURL: vi.fn((b: Blob) => { blobs.push(b); return "blob:teste" }),
                           revokeObjectURL: vi.fn() })
    const nomes: string[] = []
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (this: HTMLAnchorElement) {
      nomes.push(this.download)
    })
    const conteudo = { status: "proposta_para_revisao", can_publish: false,
                       items: [{ ticker: "CCCC11", weight: 0.25 }], reasons: ["Ressalva sintética."] }
    render(<BaixarJson dados={{ rotulo: "Baixar composição para revisão", arquivo: "fii_review_composicao.json", conteudo }} />)
    fireEvent.click(screen.getByRole("button", { name: /Baixar composição para revisão/ }))
    expect(nomes).toEqual(["fii_review_composicao.json"])
    expect(blobs[0].type).toBe("application/json")
    expect(JSON.parse(await blobs[0].text())).toEqual(conteudo)
    expect(URL.revokeObjectURL).toHaveBeenCalledWith("blob:teste")
  })
})
