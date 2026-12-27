import { useId, useRef, useState, type FormEvent } from "react"
import { TextoResposta } from "./TextoResposta"
import { TextoSimples } from "./TextoSimples"

/** Textos da conversa que a API manda (GET); nada aqui é decidido no navegador. */
export interface ChatInfo {
  titulo: string
  /** Texto de abertura (chat do Portfólio B3); os chats da carteira não têm. */
  intro?: string
  tem_posicoes: boolean
  disponivel: boolean
  mensagem_indisponivel: string
  sugestoes: string[]
  placeholder: string
  espera: string
  /** Opção de valores em reais e o cartão que a explica: só nos chats da carteira. */
  rotulo_reais?: string
  ajuda_reais?: string
  cartao?: Record<"percentual" | "reais", { titulo: string; texto: string }>
  /** Quantas mensagens a memória guarda; o texto delas não volta à tela. */
  lembradas: number
  aviso_memoria: string | null
  /** O dado pode ir a uma IA gratuita: só nos chats pessoais, quando a API manda. */
  aviso_ia?: string | null
  /** Botão do dossiê da classe (só nas sub-abas de classe da carteira). */
  dossie?: { rotulo: string; ajuda: string; pedido: string; espera: string } | null
}

export interface RespostaChat {
  resposta: string
  aviso_ancoragem: string | null
  aviso_memoria: string | null
  lembradas: number
}

interface Mensagem { papel: "user" | "assistant"; texto: string; aviso?: string | null }

interface Props {
  info: ChatInfo
  enviar: (pergunta: string, valoresReais: boolean) => Promise<RespostaChat>
  limpar: () => Promise<unknown>
  /** Gera o dossiê da classe; o botão só aparece com ele e com ``info.dossie``. */
  gerarDossie?: (valoresReais: boolean) => Promise<RespostaChat>
  /** Nome da seção para leitores de tela (padrão: "Chat da carteira"). */
  rotulo?: string
  compacto?: boolean
}

const suave = { color: "var(--texto-suave)" }
const botao = "rounded-md border px-3 py-1.5 text-sm disabled:opacity-50"
const corBotao = { borderColor: "var(--borda)", background: "var(--cartao)", color: "var(--texto)" }

/** Chat da carteira. Como no Streamlit, a tela mostra só as mensagens desta
 * visita; a memória guardada vai à LLM pela API, nunca ao navegador. */
export function Chat({ info, enviar, limpar, gerarDossie, rotulo = "Chat da carteira", compacto = false }: Props) {
  const [mensagens, setMensagens] = useState<Mensagem[]>([])
  const [reais, setReais] = useState(false)
  const [texto, setTexto] = useState("")
  const [ocupado, setOcupado] = useState(false)
  const [espera, setEspera] = useState(info.espera)
  const [erro, setErro] = useState<string | null>(null)
  const [avisoMemoria, setAvisoMemoria] = useState(info.aviso_memoria)
  const fim = useRef<HTMLDivElement>(null)
  const idReais = useId()

  if (!info.tem_posicoes) return null

  const titulo = (
    <>
      <h3 className="mb-3 text-base font-semibold">{info.titulo}</h3>
      {info.intro && <p className="mb-3 text-sm" style={suave}>{info.intro}</p>}
    </>
  )
  if (!info.disponivel) {
    return (
      <section aria-label={rotulo} className="mt-8 border-t pt-6" style={{ borderColor: "var(--borda)" }}>
        {titulo}
        <p role="status" className="text-sm" style={suave}>{info.mensagem_indisponivel}</p>
      </section>
    )
  }

  /** Um turno: o texto do usuário entra, a resposta da API vem depois. */
  async function turno(textoUsuario: string, chamar: () => Promise<RespostaChat>,
                       textoEspera: string, devolver: string) {
    setErro(null)
    setOcupado(true)
    setEspera(textoEspera)
    setMensagens((m) => [...m, { papel: "user", texto: textoUsuario }])
    setTexto("")
    try {
      const r = await chamar()
      setMensagens((m) => [...m, { papel: "assistant", texto: r.resposta, aviso: r.aviso_ancoragem }])
      setAvisoMemoria(r.aviso_memoria)
    } catch (e) {
      // Pedido sem resposta não fica na conversa (como no Streamlit).
      setMensagens((m) => m.slice(0, -1))
      setTexto(devolver)
      setErro(e instanceof Error ? e.message : String(e))
    } finally {
      setOcupado(false)
      requestAnimationFrame(() => fim.current?.scrollIntoView?.({ block: "nearest" }))
    }
  }

  async function perguntar(pergunta: string) {
    const limpa = pergunta.trim()
    if (!limpa || ocupado) return
    await turno(limpa, () => enviar(limpa, reais), info.espera, limpa)
  }

  async function dossie() {
    if (!info.dossie || !gerarDossie || ocupado) return
    // O pedido é fixo e vem da API; nada do campo de texto vai junto.
    const rascunho = texto
    await turno(info.dossie.pedido, () => gerarDossie(reais), info.dossie.espera, rascunho)
  }

  async function apagar() {
    setErro(null)
    setOcupado(true)
    try {
      await limpar()
      setMensagens([])
      setAvisoMemoria(null)
    } catch (e) {
      setErro(e instanceof Error ? e.message : String(e))
    } finally {
      setOcupado(false)
    }
  }

  function aoEnviar(ev: FormEvent) {
    ev.preventDefault()
    void perguntar(texto)
  }

  const cartao = info.cartao?.[reais ? "reais" : "percentual"]
  return (
    <section aria-label={rotulo} className="mt-8 border-t pt-6" style={{ borderColor: "var(--borda)" }}>
      {titulo}
      {compacto && info.rotulo_reais && (
        <details className="mb-3 text-sm">
          <summary className="cursor-pointer" style={suave}>Opções de privacidade</summary>
          <label htmlFor={idReais} className="mt-2 flex items-center gap-2" title={info.ajuda_reais}>
            <input id={idReais} type="checkbox" checked={reais} disabled={ocupado}
                   onChange={(e) => setReais(e.target.checked)} />
            {info.rotulo_reais}
          </label>
          {cartao && <p className="mt-2 text-xs" style={suave}>{cartao.texto}</p>}
        </details>
      )}
      {!compacto && info.rotulo_reais && (
        <label htmlFor={idReais} className="flex items-center gap-2 text-sm" title={info.ajuda_reais}>
          <input id={idReais} type="checkbox" checked={reais} disabled={ocupado}
                 onChange={(e) => setReais(e.target.checked)} />
          {info.rotulo_reais}
        </label>
      )}
      {!compacto && cartao && (
        <div data-testid="chat-cartao" className="my-3 rounded-lg border border-l-[3px] px-3.5 py-3"
             style={{ background: "var(--cartao)", borderColor: "var(--borda)", borderLeftColor: "var(--cor-invest)" }}>
          <p className="mb-1 text-[0.8rem] font-bold">{cartao.titulo}</p>
          <p className="text-xs leading-relaxed" style={suave}>{cartao.texto}</p>
        </div>
      )}
      <div className="flex flex-wrap items-start gap-2">
        {!compacto && info.sugestoes.map((s) => (
          <button key={s} type="button" className={botao} style={corBotao} disabled={ocupado}
                  onClick={() => void perguntar(s)}>
            {s}
          </button>
        ))}
        {info.dossie && gerarDossie && (
          <button type="button" className={`${botao} ml-auto font-semibold`} style={corBotao}
                  disabled={ocupado} title={info.dossie.ajuda} onClick={() => void dossie()}>
            {info.dossie.rotulo}
          </button>
        )}
        <button type="button" className={`${botao} ${info.dossie && gerarDossie ? "" : "ml-auto"}`}
                style={corBotao} disabled={ocupado} onClick={() => void apagar()}>
          🗑️ Limpar chat
        </button>
      </div>

      <div aria-live="polite" className="mt-4 space-y-3">
        {mensagens.map((m, i) => (
          <div key={i} data-papel={m.papel}
               className={m.papel === "user" ? "ml-auto max-w-[85%] rounded-lg px-3 py-2" : "rounded-lg border px-3 py-2"}
               style={m.papel === "user" ? { background: "var(--cartao)" } : { borderColor: "var(--borda)" }}>
            <span className="sr-only">{m.papel === "user" ? "Você:" : "Resposta:"}</span>
            {m.papel === "user" ? <TextoSimples texto={m.texto} /> : <TextoResposta texto={m.texto} />}
            {m.aviso && <p className="mt-2 text-xs" style={suave}>{m.aviso}</p>}
          </div>
        ))}
        {ocupado && <p role="status" className="text-sm" style={suave}>{espera}</p>}
        <div ref={fim} />
      </div>
      {erro && <p role="alert" className="mt-3 text-sm" style={{ color: "var(--cor-negativo)" }}>{erro}</p>}
      {avisoMemoria && <p className="mt-3 text-xs" style={suave}>{avisoMemoria}</p>}
      {info.aviso_ia && <p className="mt-3 text-xs" style={suave}>{info.aviso_ia}</p>}

      <form onSubmit={aoEnviar} className="mt-4 flex gap-2">
        <input type="text" aria-label="Sua pergunta" value={texto} maxLength={4000}
               placeholder={info.placeholder} disabled={ocupado}
               onChange={(e) => setTexto(e.target.value)}
               className="min-w-0 flex-1 rounded-md border px-3 py-2 text-sm"
               style={corBotao} />
        <button type="submit" className={botao} style={corBotao} disabled={ocupado || !texto.trim()}>
          Enviar
        </button>
      </form>
    </section>
  )
}
