import { type FormEvent, useId, useState } from "react"
import { useDados } from "@/hooks/useDados"
import { Avisos } from "@/kit/Avisos"
import { TextoSimples } from "@/kit/TextoSimples"
import { classeBotao, classeCampo, estiloBotao, estiloCampo, estiloPrimario, estiloSuave } from "@/telas/configuracoes/estilos"
import { MostraRecado, type Recado } from "@/telas/configuracoes/ui"
import type { Tom } from "@/types"
import { DetalhesTecnicos } from "@/kit/DetalhesTecnicos"
import { AporteTempo } from "./AporteTempo"
import { ProgressoDivisao } from "./ProgressoDivisao"
import { EncaixeQueda } from "./EncaixeQueda"
import { EstrategiaFormulario } from "./EstrategiaFormulario"
import {
  buscarEstrategia, concluirEstrategia, descartarEstrategia, enviarMensagemEstrategia, iniciarEstrategia,
  salvarRespostasEstrategia,
  type EstrategiaPayload, type RascunhoEstrategia, type RecadoEstrategia, type RespostaGravacao,
  type SituacaoEstrategia, type ValorCampo, type VigenteEstrategia,
} from "./estrategiaApi"

// 🎯 Estratégia de Investimentos na web (decisão do usuário de 13/12/2026: "tudo vai para a web"). Espelha
// views/configuracoes_estrategia.py: a mesma situação, a mesma entrevista e o mesmo formulário. Toda regra
// (progresso, validação, alertas, o que a IA registra) vem pronta da API.

const MODO_CHAT = "💬 Entrevista"
const MODO_FORM = "📝 Revisar respostas"

const TOM_DO_RECADO: Record<RecadoEstrategia["tipo"], Tom> = { success: "positivo", warning: "alerta", info: "info" }

function mensagem(e: unknown) {
  return e instanceof Error ? e.message : String(e)
}

function Lista({ itens, cor }: { itens: string[]; cor?: string }) {
  return (
    <ul className="mt-1 list-disc pl-5" style={cor ? { color: cor } : undefined}>
      {itens.map((t, i) => <li key={i}>{t}</li>)}
    </ul>
  )
}

function Situacao({ s }: { s: SituacaoEstrategia }) {
  return (
    <div className="space-y-1 text-sm">
      <p>
        {s.icone} <strong>{s.rotulo}</strong>
        {s.versao !== null && ` · versão ${s.versao}`}
        {s.concluida_em && ` · concluída em ${s.concluida_em}`}
        {s.editando_versao !== null && ` · editando a versão ${s.editando_versao} (a atual continua valendo até você concluir)`}
      </p>
      <p>{s.rotulo_progresso}</p>
      <div role="progressbar" aria-label={s.rotulo_progresso} aria-valuemin={0} aria-valuemax={100}
           aria-valuenow={Math.round(s.pct)} className="h-2 w-full overflow-hidden rounded-full"
           style={{ background: "var(--borda)" }}>
        <div className="h-full" style={{ width: `${Math.min(100, Math.max(0, s.pct))}%`, background: "var(--cor-info)" }} />
      </div>
      {s.contagem && <p className="text-xs" style={estiloSuave}>{s.contagem}</p>}
    </div>
  )
}

function Alertas({ alertas }: { alertas: string[] }) {
  if (alertas.length === 0) return null
  return (
    <div className="rounded-md border px-3 py-2 text-sm" style={{ borderColor: "var(--cor-info)" }}>
      Pontos de atenção (não impedem concluir):
      <Lista itens={alertas} />
    </div>
  )
}

function Erros({ titulo, erros }: { titulo: string; erros: string[] }) {
  if (erros.length === 0) return null
  return (
    <div role="alert" className="rounded-md border px-3 py-2 text-sm" style={{ borderColor: "var(--cor-negativo)" }}>
      {titulo}
      <Lista itens={erros} cor="var(--cor-negativo)" />
    </div>
  )
}

function Vigente({ v, ocupado, editar }: { v: VigenteEstrategia; ocupado: boolean; editar: () => void }) {
  return (
    <div className="space-y-3">
      {v.precisa_revisao && (
        <div className="rounded-md border px-3 py-2 text-sm" style={{ borderColor: "var(--cor-alerta)" }}>
          Esta estratégia precisa de revisão antes de voltar a servir de premissa:
          <Lista itens={v.motivos} />
        </div>
      )}
      <Alertas alertas={v.alertas} />
      <div className="overflow-x-auto">
        <table className="w-full text-left text-sm">
          <caption className="sr-only">Respostas da estratégia</caption>
          <thead>
            <tr style={estiloSuave}>
              {["Grupo", "Campo", "Resposta", "Origem"].map((c) => <th key={c} className="py-1 pr-3 font-medium">{c}</th>)}
            </tr>
          </thead>
          <tbody>
            {v.respostas.map((r, i) => (
              <tr key={i} className="border-t" style={{ borderColor: "var(--borda)" }}>
                <td className="py-1 pr-3">{r.Grupo}</td>
                <td className="py-1 pr-3">{r.Campo}</td>
                <td className="py-1 pr-3">{r.Resposta}</td>
                <td className="py-1 pr-3">{r.Origem}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <button type="button" className={classeBotao} style={estiloPrimario} disabled={ocupado} onClick={editar}>
        ✏️ Editar estratégia
      </button>
    </div>
  )
}

function Entrevista({ r, ocupado, enviar }: {
  r: RascunhoEstrategia; ocupado: boolean; enviar: (texto: string) => Promise<boolean>
}) {
  const e = r.entrevista
  const [texto, setTexto] = useState("")
  const [pendente, setPendente] = useState<string | null>(null)

  async function aoEnviar(ev: FormEvent) {
    ev.preventDefault()
    const limpo = texto.trim()
    if (!limpo || ocupado) return
    setPendente(limpo)
    setTexto("")
    const ok = await enviar(limpo)
    setPendente(null)
    if (!ok) setTexto(limpo)
  }

  return (
    <div className="space-y-3">
      {e.llm_disponivel
        ? <p className="text-xs" style={estiloSuave}>A IA registra só o que você disser; nada é suposto.</p>
        : <p role="status" className="rounded-md border px-3 py-2 text-sm" style={{ borderColor: "var(--cor-info)" }}>
            A entrevista com a IA não está disponível no momento. Você ainda pode preencher tudo em <strong>{MODO_FORM}</strong>.
          </p>}
      {e.aviso_ia && <p className="text-xs" style={estiloSuave}>{e.aviso_ia}</p>}
      <details className="rounded-md border px-3 py-2" style={{ borderColor: "var(--borda)" }}>
        <summary className="cursor-pointer text-sm font-medium">📊 O que a IA vê das suas finanças</summary>
        <p className="mt-2 text-xs" style={estiloSuave}>{e.perfil_legenda}</p>
        {e.perfil && <div className="mt-2 text-sm"><TextoSimples texto={e.perfil} /></div>}
      </details>
      <div aria-live="polite" className="space-y-3">
        {e.mensagens.map((m, i) => (
          <div key={i} data-papel={m.papel}
               className={m.papel === "user" ? "ml-auto max-w-[85%] rounded-lg px-3 py-2" : "rounded-lg border px-3 py-2"}
               style={m.papel === "user" ? { background: "var(--cartao)" } : { borderColor: "var(--borda)" }}>
            <span className="sr-only">{m.papel === "user" ? "Você:" : "IA:"}</span>
            <TextoSimples texto={m.texto} />
          </div>
        ))}
        {pendente && (
          <div data-papel="user" className="ml-auto max-w-[85%] rounded-lg px-3 py-2" style={{ background: "var(--cartao)" }}>
            <span className="sr-only">Você:</span>
            <TextoSimples texto={pendente} />
          </div>
        )}
        {pendente && <p role="status" className="text-sm" style={estiloSuave}>Lendo sua resposta...</p>}
      </div>
      {e.limite_atingido
        ? <p className="text-xs" style={estiloSuave}>
            A entrevista chegou ao limite de {e.max_turnos} respostas. Ajuste o que faltar em <strong>{MODO_FORM}</strong>.
          </p>
        : e.llm_disponivel && (
          <form onSubmit={(ev) => void aoEnviar(ev)} className="flex gap-2">
            <input type="text" aria-label="Sua resposta" placeholder="Sua resposta" value={texto} maxLength={4000}
                   disabled={ocupado} onChange={(ev) => setTexto(ev.target.value)}
                   className={`min-w-0 flex-1 ${classeCampo}`} style={estiloCampo} />
            <button type="submit" className={classeBotao} style={estiloBotao} disabled={ocupado || !texto.trim()}>
              Enviar
            </button>
          </form>
        )}
    </div>
  )
}

/**
 * O formulário guarda o que a pessoa digita a partir do rascunho em que nasceu. Se a entrevista grava uma
 * resposta e a tela relê o rascunho, a chave muda e o formulário renasce com os valores gravados; sem isso,
 * salvar mandaria os valores velhos e apagaria a resposta recém-gravada. A revisão entra na chave porque é
 * ela que o formulário manda ao salvar: a API recusa o envio de um formulário que mostra um rascunho velho.
 */
function chaveDoFormulario(r: RascunhoEstrategia): string {
  return `${r.id}:${r.revisao}:${JSON.stringify(r.campos.map((c) => [c.chave, c.valor]))}`
}

function Rascunho({ r, ocupado, modo, setModo, enviar, salvar, concluir, descartar, erros }: {
  r: RascunhoEstrategia
  ocupado: boolean
  modo: string
  setModo: (m: string) => void
  enviar: (texto: string) => Promise<boolean>
  salvar: (revisao: string | null, valores: Record<string, ValorCampo>) => void
  concluir: () => void
  descartar: () => void
  erros: { titulo: string; itens: string[] } | null
}) {
  const nomeModo = useId()
  const [confirmado, setConfirmado] = useState(false)
  return (
    <div className="space-y-4">
      <div role="radiogroup" aria-label="Como continuar" className="flex flex-wrap gap-4 text-sm">
        {[MODO_CHAT, MODO_FORM].map((m) => (
          <label key={m} className="flex items-center gap-1.5">
            <input type="radio" name={nomeModo} checked={modo === m} onChange={() => setModo(m)} />
            {m}
          </label>
        ))}
      </div>
      {modo === MODO_CHAT
        ? <Entrevista r={r} ocupado={ocupado} enviar={enviar} />
        : <EstrategiaFormulario key={chaveDoFormulario(r)} rascunho={r} ocupado={ocupado}
                                salvar={(valores) => salvar(r.revisao, valores)} />}
      {erros && <Erros titulo={erros.titulo} erros={erros.itens} />}
      <Alertas alertas={r.alertas} />
      {!r.minimos_completos && r.faltantes.length > 0 && (
        <p className="text-xs" style={estiloSuave}>Para concluir falta: {r.faltantes.join(", ")}.</p>
      )}
      <div className="grid gap-3 sm:grid-cols-2">
        <button type="button" className={classeBotao} style={estiloPrimario}
                disabled={ocupado || !r.minimos_completos} onClick={concluir}>
          ✅ Concluir estratégia
        </button>
        <div className="space-y-2">
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={confirmado} disabled={ocupado}
                   onChange={(ev) => setConfirmado(ev.target.checked)} />
            {r.rotulo_descartar} (não há como desfazer)
          </label>
          <button type="button" className={`${classeBotao} w-full`} style={estiloBotao}
                  disabled={ocupado || !confirmado} onClick={() => { setConfirmado(false); descartar() }}>
            🗑️ {r.rotulo_descartar}
          </button>
        </div>
      </div>
    </div>
  )
}

function Conteudo({ p, ocupado, modo, setModo, acoes, erros }: {
  p: EstrategiaPayload
  ocupado: boolean
  modo: string
  setModo: (m: string) => void
  acoes: {
    iniciar: () => void
    enviar: (texto: string) => Promise<boolean>
    salvar: (revisao: string | null, valores: Record<string, ValorCampo>) => void
    concluir: (id: string) => void
    descartar: (id: string) => void
  }
  erros: { titulo: string; itens: string[] } | null
}) {
  if (p.tabela_ausente) {
    return (
      <>
        {p.info && <p role="status" className="text-sm">{p.info}</p>}
        <Avisos avisos={p.avisos} />
      </>
    )
  }
  const r = p.rascunho ?? null
  const v = p.vigente ?? null
  // Muda quando a estratégia muda: os painéis de conta releem o que está salvo.
  const revisao = r ? `${r.id}:${r.revisao}` : `v${v?.versao}`
  return (
    <div className="space-y-4">
      {p.situacao && <Situacao s={p.situacao} />}
      {r ? (
        <Rascunho r={r} ocupado={ocupado} modo={modo} setModo={setModo} enviar={acoes.enviar} salvar={acoes.salvar}
                  concluir={() => acoes.concluir(r.id)} descartar={() => acoes.descartar(r.id)} erros={erros} />
      ) : v ? (
        <Vigente v={v} ocupado={ocupado} editar={acoes.iniciar} />
      ) : (
        <div className="space-y-2">
          <p className="text-xs" style={estiloSuave}>
            Uma entrevista curta, uma pergunta por vez. Dá para parar e continuar depois; nada vale para a análise até
            você concluir.
          </p>
          <button type="button" className={classeBotao} style={estiloPrimario} disabled={ocupado} onClick={acoes.iniciar}>
            ▶️ Iniciar configuração
          </button>
        </div>
      )}
      {(r || v) && (
        <>
          <ProgressoDivisao edicao revisao={revisao} ocupado={ocupado} salvar={r ? acoes.salvar : undefined} />
          <EncaixeQueda revisao={revisao} ocupado={ocupado} salvar={r ? acoes.salvar : undefined} />
          <AporteTempo revisao={revisao} ocupado={ocupado} salvar={r ? acoes.salvar : undefined} />
        </>
      )}
      {p.texto_ia && (
        <details className="rounded-md border px-3 py-2" style={{ borderColor: "var(--borda)" }}>
          <summary className="cursor-pointer text-sm font-medium">Como a IA vai ler sua estratégia</summary>
          {p.texto_ia.rascunho && (
            <p className="mt-2 text-xs" style={estiloSuave}>Isto é o rascunho. A análise lê a versão concluída.</p>
          )}
          <pre className="mt-2 whitespace-pre-wrap text-xs">{p.texto_ia.texto}</pre>
        </details>
      )}
      <Avisos avisos={p.avisos} />
      <DetalhesTecnicos detalhes={p.detalhes} />
    </div>
  )
}

/**
 * A estratégia inteira: situação, entrevista ou formulário, concluir e descartar.
 * `aoConcluir` avisa a tela de cima (a Inteligência dos Ativos reavalia o portão e reabre a análise).
 */
export function Estrategia({ aoConcluir }: { aoConcluir?: (texto: string) => void }) {
  const { estado, recarregar } = useDados(buscarEstrategia)
  const [ultimo, setUltimo] = useState<EstrategiaPayload | null>(null)
  const [ocupado, setOcupado] = useState(false)
  const [recado, setRecado] = useState<Recado>(null)
  const [erros, setErros] = useState<{ titulo: string; itens: string[] } | null>(null)
  const [modo, setModo] = useState(MODO_CHAT)

  // Ao recarregar depois de gravar, a tela segue mostrando o último estado (a conversa não pisca).
  if (estado.tipo === "ok" && estado.dados !== ultimo) setUltimo(estado.dados)
  const dados = estado.tipo === "ok" ? estado.dados : ultimo

  async function gravar(acao: () => Promise<RespostaGravacao | unknown>, tituloErro: string,
                        depois?: (r: RespostaGravacao) => void): Promise<boolean> {
    if (ocupado) return false
    setOcupado(true)
    setRecado(null)
    setErros(null)
    try {
      const r = (await acao()) as RespostaGravacao
      if (r && r.ok === false) {
        setErros({ titulo: tituloErro, itens: r.erros ?? [] })
        return false
      }
      if (r?.recado) setRecado({ tom: TOM_DO_RECADO[r.recado.tipo] ?? "info", texto: r.recado.texto })
      depois?.(r)
      recarregar()
      return true
    } catch (e) {
      setRecado({ tom: "negativo", texto: mensagem(e) })
      return false
    } finally {
      setOcupado(false)
    }
  }

  const acoes = {
    iniciar: () => { setModo(MODO_CHAT); void gravar(iniciarEstrategia, "") },
    enviar: (texto: string) => {
      const id = dados?.rascunho?.id
      return id ? gravar(() => enviarMensagemEstrategia(id, texto), "") : Promise.resolve(false)
    },
    salvar: (revisao: string | null, valores: Record<string, ValorCampo>) => {
      const id = dados?.rascunho?.id
      if (id) void gravar(() => salvarRespostasEstrategia(id, revisao, valores), "Não foi salvo:")
    },
    concluir: (id: string) => {
      void gravar(() => concluirEstrategia(id), "Não foi possível concluir:",
                  (r) => { if (r.recado) aoConcluir?.(r.recado.texto) })
    },
    descartar: (id: string) => { void gravar(() => descartarEstrategia(id), "") },
  }

  if (!dados) {
    if (estado.tipo === "erro") {
      return (
        <div role="alert" className="space-y-2 text-sm">
          <p>{estado.mensagem}</p>
          <button type="button" className={classeBotao} style={estiloBotao} onClick={recarregar}>Tentar de novo</button>
        </div>
      )
    }
    return <p role="status" className="text-sm" style={estiloSuave}>Carregando…</p>
  }

  return (
    <div className="space-y-3">
      <MostraRecado recado={recado} />
      {estado.tipo === "erro" && (
        <p role="alert" className="text-sm" style={{ color: "var(--cor-negativo)" }}>{estado.mensagem}</p>
      )}
      <Conteudo p={dados} ocupado={ocupado} modo={modo} setModo={setModo} acoes={acoes} erros={erros} />
    </div>
  )
}
