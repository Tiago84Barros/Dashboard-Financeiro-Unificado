import { describe, expect, it, vi } from "vitest"
import { fireEvent, render, screen, waitFor } from "@testing-library/react"
import { Chat, type ChatInfo, type RespostaChat } from "./Chat"

const caixa = () => screen.getByRole("textbox", { name: "Sua pergunta" })
function digitarEEnviar(texto: string) {
  fireEvent.change(caixa(), { target: { value: texto } })
  fireEvent.submit(caixa().closest("form")!)
}

const info: ChatInfo = {
  titulo: "💬 Converse sobre a carteira",
  tem_posicoes: true,
  disponivel: true,
  mensagem_indisponivel: "Indisponível agora.",
  sugestoes: ["Sugestão um", "Sugestão dois"],
  placeholder: "Pergunte algo",
  espera: "Consultando…",
  rotulo_reais: "Incluir valores em reais",
  ajuda_reais: "ajuda",
  cartao: {
    percentual: { titulo: "Cartão %", texto: "Valores em reais não vão." },
    reais: { titulo: "Cartão R$", texto: "Os valores em reais vão junto." },
  },
  lembradas: 4,
  aviso_memoria: null,
}
const resposta = { resposta: "Resposta **forte**", aviso_ancoragem: null, aviso_memoria: null, lembradas: 6 }

describe("Chat", () => {
  it("sem posições não desenha nada", () => {
    const { container } = render(<Chat info={{ ...info, tem_posicoes: false }} enviar={vi.fn()} limpar={vi.fn()} />)
    expect(container).toBeEmptyDOMElement()
  })

  it("sem provedor mostra só o título e o aviso", () => {
    render(<Chat info={{ ...info, disponivel: false }} enviar={vi.fn()} limpar={vi.fn()} />)
    expect(screen.getByText(info.titulo)).toBeInTheDocument()
    expect(screen.getByText("Indisponível agora.")).toBeInTheDocument()
    expect(screen.queryByRole("textbox")).toBeNull()
    expect(screen.queryByText("Sugestão um")).toBeNull()
  })

  it("mostra o aviso da IA gratuita também no modo compacto, e só quando a API manda", () => {
    const aviso = "Aviso sintético da IA gratuita."
    const { rerender } = render(<Chat info={{ ...info, aviso_ia: aviso }} enviar={vi.fn()} limpar={vi.fn()} />)
    expect(screen.getByText(aviso)).toBeInTheDocument()
    rerender(<Chat info={{ ...info, aviso_ia: aviso }} enviar={vi.fn()} limpar={vi.fn()} compacto />)
    expect(screen.getByText(aviso)).toBeInTheDocument()
    rerender(<Chat info={info} enviar={vi.fn()} limpar={vi.fn()} />)
    expect(screen.queryByText(aviso)).toBeNull()
  })

  it("sem opção de reais nem cartão mostra a introdução e pergunta só o texto", () => {
    const enviar = vi.fn().mockResolvedValue(resposta)
    const semReais = { ...info, intro: "Introdução sintética.", rotulo_reais: undefined,
                       ajuda_reais: undefined, cartao: undefined }
    render(<Chat info={semReais} enviar={enviar} limpar={vi.fn()} />)
    expect(screen.getByText("Introdução sintética.")).toBeInTheDocument()
    expect(screen.queryByRole("checkbox")).toBeNull()
    expect(screen.queryByTestId("chat-cartao")).toBeNull()
    digitarEEnviar("Qual o peso?")
    expect(enviar).toHaveBeenCalledWith("Qual o peso?", false)
  })

  it("abre vazio, com reais desmarcados e o cartão de percentuais", () => {
    render(<Chat info={info} enviar={vi.fn()} limpar={vi.fn()} />)
    expect(screen.getByRole("checkbox", { name: info.rotulo_reais })).not.toBeChecked()
    expect(screen.getByText("Cartão %")).toBeInTheDocument()
    expect(screen.queryByText("Resposta:")).toBeNull()
    expect(screen.getByRole("textbox", { name: "Sua pergunta" })).toHaveAttribute("placeholder", "Pergunte algo")
  })

  it("marcar reais troca o cartão e vai junto na pergunta", async () => {
    const enviar = vi.fn().mockResolvedValue(resposta)
    render(<Chat info={info} enviar={enviar} limpar={vi.fn()} />)
    fireEvent.click(screen.getByRole("checkbox", { name: info.rotulo_reais }))
    expect(screen.getByText("Cartão R$")).toBeInTheDocument()
    fireEvent.change(caixa(), { target: { value: "  Como estou?  " } })
    fireEvent.click(screen.getByRole("button", { name: "Enviar" }))
    expect(enviar).toHaveBeenCalledWith("Como estou?", true)
  })

  it("pergunta digitada mostra a pergunta e a resposta formatada, sem HTML cru", async () => {
    const enviar = vi.fn().mockResolvedValue({ ...resposta, resposta: "<b>x</b> e **forte**", aviso_ancoragem: "Aviso de âncora" })
    const { container } = render(<Chat info={info} enviar={enviar} limpar={vi.fn()} />)
    digitarEEnviar("Pergunta A")
    expect(await screen.findByText("forte")).toHaveProperty("tagName", "STRONG")
    expect(container.querySelector("b")).toBeNull()
    expect(screen.getByText("Pergunta A")).toBeInTheDocument()
    expect(screen.getByText("Aviso de âncora")).toBeInTheDocument()
    expect(enviar).toHaveBeenCalledWith("Pergunta A", false)
    expect(screen.getByRole("textbox", { name: "Sua pergunta" })).toHaveValue("")
  })

  it("sugestão vira pergunta", async () => {
    const enviar = vi.fn().mockResolvedValue(resposta)
    render(<Chat info={info} enviar={enviar} limpar={vi.fn()} />)
    fireEvent.click(screen.getByRole("button", { name: "Sugestão dois" }))
    expect(enviar).toHaveBeenCalledWith("Sugestão dois", false)
    expect(await screen.findByText("forte")).toBeInTheDocument()
  })

  it("enquanto espera mostra o texto de espera e trava os botões", async () => {
    let soltar!: (r: typeof resposta) => void
    const enviar = vi.fn().mockReturnValue(new Promise((r) => { soltar = r }))
    render(<Chat info={info} enviar={enviar} limpar={vi.fn()} />)
    fireEvent.click(screen.getByRole("button", { name: "Sugestão um" }))
    expect(screen.getByRole("status")).toHaveTextContent("Consultando…")
    expect(screen.getByRole("button", { name: "Sugestão dois" })).toBeDisabled()
    expect(screen.getByRole("button", { name: /Limpar chat/ })).toBeDisabled()
    soltar(resposta)
    await waitFor(() => expect(screen.queryByRole("status")).toBeNull())
  })

  it("falha tira a pergunta da conversa, devolve o texto e mostra o erro", async () => {
    const enviar = vi.fn().mockRejectedValue(new Error("Não foi possível responder agora."))
    render(<Chat info={info} enviar={enviar} limpar={vi.fn()} />)
    digitarEEnviar("Pergunta B")
    expect(await screen.findByRole("alert")).toHaveTextContent("Não foi possível responder agora.")
    expect(screen.queryByText("Pergunta B")).toBeNull()
    expect(screen.getByRole("textbox", { name: "Sua pergunta" })).toHaveValue("Pergunta B")
  })

  it("aviso de memória: o do GET aparece e o da resposta o substitui", async () => {
    const enviar = vi.fn().mockResolvedValue({ ...resposta, aviso_memoria: "Memória falhou na gravação." })
    render(<Chat info={{ ...info, aviso_memoria: "Memória falhou na leitura." }} enviar={enviar} limpar={vi.fn()} />)
    expect(screen.getByText("Memória falhou na leitura.")).toBeInTheDocument()
    fireEvent.click(screen.getByRole("button", { name: "Sugestão um" }))
    expect(await screen.findByText("Memória falhou na gravação.")).toBeInTheDocument()
    expect(screen.queryByText("Memória falhou na leitura.")).toBeNull()
  })

  it("limpar apaga a conversa da tela depois que a API confirma", async () => {
    const enviar = vi.fn().mockResolvedValue(resposta)
    const limpar = vi.fn().mockResolvedValue({ ok: true })
    render(<Chat info={info} enviar={enviar} limpar={limpar} />)
    fireEvent.click(screen.getByRole("button", { name: "Sugestão um" }))
    await screen.findByText("forte")
    fireEvent.click(screen.getByRole("button", { name: /Limpar chat/ }))
    expect(limpar).toHaveBeenCalledTimes(1)
    await waitFor(() => expect(screen.queryByText("forte")).toBeNull())
  })

  it("limpar que falha mantém a conversa e mostra o erro", async () => {
    const enviar = vi.fn().mockResolvedValue(resposta)
    const limpar = vi.fn().mockRejectedValue(new Error("Memória indisponível."))
    render(<Chat info={info} enviar={enviar} limpar={limpar} />)
    fireEvent.click(screen.getByRole("button", { name: "Sugestão um" }))
    await screen.findByText("forte")
    fireEvent.click(screen.getByRole("button", { name: /Limpar chat/ }))
    expect(await screen.findByRole("alert")).toHaveTextContent("Memória indisponível.")
    expect(screen.getByText("forte")).toBeInTheDocument()
  })

  it("Enviar fica travado com caixa vazia", () => {
    render(<Chat info={info} enviar={vi.fn()} limpar={vi.fn()} />)
    expect(screen.getByRole("button", { name: "Enviar" })).toBeDisabled()
  })

  describe("dossiê da classe", () => {
    const comDossie: ChatInfo = { ...info, dossie: {
      rotulo: "📑 Gerar dossiê da classe", ajuda: "Doze seções da classe",
      pedido: "Gerar o dossiê completo desta classe.", espera: "Montando o dossiê…" } }
    const botaoDossie = () => screen.getByRole("button", { name: "📑 Gerar dossiê da classe" })

    it("sem gerador ou sem dossiê na API não mostra o botão", () => {
      const { unmount } = render(<Chat info={comDossie} enviar={vi.fn()} limpar={vi.fn()} />)
      expect(screen.queryByRole("button", { name: /dossiê/ })).toBeNull()
      unmount()
      render(<Chat info={info} enviar={vi.fn()} limpar={vi.fn()} gerarDossie={vi.fn()} />)
      expect(screen.queryByRole("button", { name: /dossiê/ })).toBeNull()
    })

    it("pede o dossiê com a escolha dos reais e mostra pedido e resposta", async () => {
      let soltar: (r: RespostaChat) => void = () => {}
      const gerar = vi.fn(() => new Promise<RespostaChat>((ok) => { soltar = ok }))
      const enviar = vi.fn()
      render(<Chat info={comDossie} enviar={enviar} limpar={vi.fn()} gerarDossie={gerar} />)
      expect(botaoDossie()).toHaveAttribute("title", "Doze seções da classe")
      fireEvent.click(screen.getByRole("checkbox", { name: info.rotulo_reais }))
      fireEvent.change(caixa(), { target: { value: "rascunho" } })
      fireEvent.click(botaoDossie())
      expect(gerar).toHaveBeenCalledWith(true)
      expect(enviar).not.toHaveBeenCalled()
      expect(screen.getByRole("status")).toHaveTextContent("Montando o dossiê…")
      expect(screen.getByText("Gerar o dossiê completo desta classe.")).toBeInTheDocument()
      expect(botaoDossie()).toBeDisabled()
      soltar({ ...resposta, resposta: "Dossiê sintético", aviso_ancoragem: "aviso do dossiê" })
      expect(await screen.findByText("Dossiê sintético")).toBeInTheDocument()
      expect(screen.getByText("aviso do dossiê")).toBeInTheDocument()
      expect(screen.queryByRole("status")).toBeNull()
    })

    it("falha tira o pedido da conversa, mostra o erro e devolve o rascunho", async () => {
      const gerar = vi.fn().mockRejectedValue(new Error("Não foi possível gerar o dossiê agora."))
      render(<Chat info={comDossie} enviar={vi.fn()} limpar={vi.fn()} gerarDossie={gerar} />)
      fireEvent.change(caixa(), { target: { value: "rascunho" } })
      fireEvent.click(botaoDossie())
      expect(await screen.findByRole("alert")).toHaveTextContent("Não foi possível gerar o dossiê agora.")
      expect(screen.queryByText("Gerar o dossiê completo desta classe.")).toBeNull()
      await waitFor(() => expect(caixa()).toHaveValue("rascunho"))
    })

    it("a pergunta seguinte volta ao texto de espera do chat", async () => {
      const gerar = vi.fn().mockResolvedValue(resposta)
      const enviar = vi.fn(() => new Promise<typeof resposta>(() => {}))
      render(<Chat info={comDossie} enviar={enviar} limpar={vi.fn()} gerarDossie={gerar} />)
      fireEvent.click(botaoDossie())
      await waitFor(() => expect(screen.queryByRole("status")).toBeNull())
      digitarEEnviar("E agora?")
      expect(screen.getByRole("status")).toHaveTextContent("Consultando…")
    })
  })
})
