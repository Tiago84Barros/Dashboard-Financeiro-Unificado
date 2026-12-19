import { useEffect, useId, useRef, useState, type ReactNode } from "react"
import { useDados } from "@/hooks/useDados"
import { KpiCard } from "@/kit/KpiCard"
import { corDoTom } from "@/lib/tons"
import type { Tom } from "@/types"
import { buscarClaudeCode, buscarRestricoes, decidirRestricao } from "./api"
import { classeBotao, estiloPrimario } from "./estilos"
import type { FiltroRestricoes, ItemRestricao, Restricoes } from "./tipos"

/**
 * 🧭 Restrições: a fila de lacunas que `core.lacunas.painel` funde (log local
 * + nuvem), a mesma de `views/configuracoes_restricoes.py`. Contagens, filtro,
 * rótulos, datas e as opções da "Decisão" vêm prontos da API; aqui só se
 * desenha. A "Decisão" grava pela rota com token, com `painel.decidir` -- a
 * mesma função do Streamlit. "Corrigir com o Claude Code" mostra o pedido e
 * os links que `core.lacunas.claude_code` monta (os mesmos do Streamlit):
 * nada é enviado sem o clique do usuário.
 */

const estiloSuave = { color: "var(--texto-suave)" }
const cartao = { borderColor: "var(--borda)", background: "var(--cartao)" }
const TOM: Record<string, Tom> = { danger: "negativo", warning: "alerta", info: "info", ok: "positivo" }
const tomDe = (t: string): Tom => TOM[t] ?? "neutro"
const ESPERA_BUSCA_MS = 300
const MAX_OBSERVACAO = 400

function Banda({ titulo, texto, selo, children }: { titulo: string; texto: string; selo: string; children: ReactNode }) {
  return (
    <section className="space-y-3">
      <header className="flex flex-wrap items-baseline justify-between gap-2">
        <div>
          <h3 className="text-lg font-semibold">{titulo}</h3>
          <p className="text-sm" style={estiloSuave}>{texto}</p>
        </div>
        <span className="rounded-full border px-2 py-0.5 text-xs" style={{ borderColor: "var(--borda)", ...estiloSuave }}>{selo}</span>
      </header>
      {children}
    </section>
  )
}

function CardFila({ total, children }: { total: number; children: ReactNode }) {
  const [estado, setEstado] = useState<"inicial" | "aberto" | "recolhido">("inicial")
  const painel = useId()
  const aberto = estado === "aberto"
  return (
    <section className="rounded-xl border p-4" style={cartao}>
      <h3>
        <button type="button" aria-expanded={aberto} aria-controls={painel}
                onClick={() => setEstado(aberto ? "recolhido" : "aberto")}
                className="flex w-full flex-wrap items-center gap-2 text-left">
          <span className="mr-auto text-lg font-semibold">Fila de itens</span>
          <span className="rounded-full border px-2 py-0.5 text-xs" style={{ borderColor: "var(--borda)", ...estiloSuave }}>{total} no log</span>
          <span aria-hidden="true" style={estiloSuave}>{aberto ? "▾" : "▸"}</span>
        </button>
      </h3>
      <div id={painel} hidden={!aberto} className="mt-3 space-y-3">
        {estado !== "inicial" && children}
      </div>
    </section>
  )
}

function Chip({ rotulo, valor, tom }: { rotulo: string; valor: string; tom: Tom }) {
  return (
    <div className="rounded-md border px-3 py-1.5 text-sm" style={{ ...cartao, borderColor: corDoTom(tom) }}>
      <dt className="text-[11px] uppercase tracking-wide" style={estiloSuave}>{rotulo}</dt>
      <dd className="font-medium" style={{ color: tom === "neutro" ? undefined : corDoTom(tom) }}>{valor}</dd>
    </div>
  )
}

function Selo({ texto, tom }: { texto: string; tom: Tom }) {
  return (
    <span className="rounded-full border px-2 py-0.5 text-xs font-medium" style={{ borderColor: corDoTom(tom), color: corDoTom(tom) }}>
      {texto}
    </span>
  )
}

function Mensagem({ item }: { item: ItemRestricao }) {
  if (!item.mensagem_partes.length) return <>—</>
  return <>{item.mensagem_partes.map((p, i) => (p.negrito ? <strong key={i}>{p.texto}</strong> : <span key={i}>{p.texto}</span>))}</>
}

function Campo({ rotulo, children }: { rotulo: string; children: ReactNode }) {
  return (
    <div>
      <dt className="text-[11px] uppercase tracking-wide" style={estiloSuave}>{rotulo}</dt>
      <dd className="text-sm break-words [overflow-wrap:anywhere]">{children}</dd>
    </div>
  )
}

function Ficha({ item }: { item: ItemRestricao }) {
  return (
    <article data-testid="restricoes-ficha" className="space-y-3 rounded-lg border p-4"
             style={{ ...cartao, borderLeft: `4px solid ${corDoTom(tomDe(item.tom))}` }}>
      <p className="text-base"><Mensagem item={item} /></p>
      <div className="flex flex-wrap gap-2">
        <Selo texto={item.natureza} tom={tomDe(item.tom)} />
        <Selo texto={item.status_rotulo} tom="neutro" />
        {item.reincidente && <Selo texto="reincidente" tom="negativo" />}
      </div>
      <dl className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        <Campo rotulo="Onde">{item.tela}<br /><code>{item.modulo || "—"}</code></Campo>
        <Campo rotulo="Código"><code>{item.codigo || "(sem código)"}</code></Campo>
        {item.entidade && <Campo rotulo="Ativo">{item.entidade}</Campo>}
        <Campo rotulo="Ocorrências">{item.ocorrencias} no total · {item.ocorrencias_14d} em 14 dias</Campo>
        <Campo rotulo="Primeira vez">{item.primeira_vez}</Campo>
        <Campo rotulo="Última vez">{item.ultima_vez}</Campo>
        {item.contexto && <Campo rotulo="Contexto">{item.contexto}</Campo>}
        {item.pr_url && <Campo rotulo="PR">{item.pr_url}</Campo>}
        {item.nota_triagem && <Campo rotulo="Nota da triagem">{item.nota_triagem}</Campo>}
      </dl>
    </article>
  )
}

interface Gravado { tom: Tom; mensagem: string }

/** Formulário da decisão. Nasce de novo a cada item (e depois de gravar), com a decisão vigente. */
function Decisao({ item, opcoes, gravando, enviar }: {
  item: ItemRestricao
  opcoes: Restricoes["decisoes"]
  gravando: boolean
  enviar: (status: string, observacao: string) => void
}) {
  const [status, setStatus] = useState(item.decisao)
  const [observacao, setObservacao] = useState("")
  return (
    <form className="space-y-3 rounded-lg border p-4" style={cartao} aria-label="Decisão sobre o item"
          onSubmit={(e) => { e.preventDefault(); enviar(status, observacao) }}>
      <label className="flex flex-col gap-1 text-sm">
        <span style={estiloSuave}>Decisão</span>
        <select value={status} onChange={(e) => setStatus(e.target.value)} disabled={gravando}
                className="rounded-md border px-2 py-1.5" style={{ ...cartao, color: "var(--texto)" }}>
          {opcoes.map((o) => <option key={o.status} value={o.status}>{o.texto}</option>)}
        </select>
      </label>
      <label className="flex flex-col gap-1 text-sm">
        <span style={estiloSuave}>Observação (opcional)</span>
        <textarea value={observacao} onChange={(e) => setObservacao(e.target.value)} maxLength={MAX_OBSERVACAO} rows={3}
                  disabled={gravando} placeholder="Por que esta decisão? Fica gravada no log, junto da data."
                  className="rounded-md border px-2 py-1.5" style={{ ...cartao, color: "var(--texto)" }} />
      </label>
      <button type="submit" disabled={gravando} className={classeBotao} style={estiloPrimario}>
        {gravando ? "Gravando…" : "Registrar decisão"}
      </button>
    </form>
  )
}

function Fila({ dados, versao, recarregar }: { dados: Restricoes; versao: number; recarregar: () => void }) {
  const { itens, total } = dados
  const [escolhido, setEscolhido] = useState<string | null>(null)
  const [gravando, setGravando] = useState(false)
  const [gravado, setGravado] = useState<Gravado | null>(null)
  const [rodada, setRodada] = useState(0)
  if (!itens.length) {
    return (
      <div className="space-y-1">
        <p className="text-sm" style={estiloSuave}>0 de {total} registros.</p>
        <p role="note" className="text-sm">Nenhum registro atende a esses filtros — filtro estreito parece ausência de problema.</p>
      </div>
    )
  }
  const item = itens.find((i) => i.impressao === escolhido) ?? itens[0]
  const escolher = (impressao: string) => { setEscolhido(impressao); setGravado(null) }
  const enviar = async (status: string, observacao: string) => {
    if (gravando) return
    setGravando(true)
    setGravado(null)
    try {
      const obs = observacao.trim()
      const r = await decidirRestricao({ impressao: item.impressao, status, ...(obs ? { observacao: obs } : {}) })
      setGravado({ tom: r.ok ? "positivo" : "negativo", mensagem: r.mensagem })
      if (r.ok) {
        setEscolhido(item.impressao)
        setRodada((n) => n + 1)
        recarregar()
      }
    } catch (e) {
      setGravado({ tom: "negativo", mensagem: e instanceof Error ? e.message : String(e) })
    } finally {
      setGravando(false)
    }
  }
  return (
    <div className="space-y-4">
      <div className="max-h-[28rem] overflow-auto rounded-lg border" style={cartao} data-testid="restricoes-fila">
        <table className="w-full text-sm">
          <thead className="sticky top-0" style={{ background: "var(--cartao)" }}>
            <tr className="text-left" style={estiloSuave}>
              {["!", "Tela", "Natureza", "Situação", "Mensagem", "Ativo", "Vezes (14d)", "Última vez"].map((c) => (
                <th key={c} scope="col" className="px-3 py-2 font-medium" title={c === "!" ? "⚠ reincidente: voltou depois de resolvida." : undefined}>{c}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {itens.map((i) => {
              const ativo = i.impressao === item.impressao
              return (
                <tr key={i.impressao} aria-selected={ativo} onClick={() => escolher(i.impressao)}
                    className="cursor-pointer border-t align-top"
                    style={{ borderColor: "var(--borda)", background: ativo ? "var(--fundo)" : undefined }}>
                  <td className="px-3 py-2">{i.reincidente ? "⚠" : ""}</td>
                  <td className="px-3 py-2 whitespace-nowrap">{i.tela}</td>
                  <td className="px-3 py-2 whitespace-nowrap" style={{ color: corDoTom(tomDe(i.tom)) }}>{i.natureza}</td>
                  <td className="px-3 py-2 whitespace-nowrap">{i.situacao}</td>
                  <td className="px-3 py-2">
                    <button type="button" className="text-left hover:underline" onClick={() => escolher(i.impressao)}>
                      {i.mensagem || "—"}
                    </button>
                  </td>
                  <td className="px-3 py-2">{i.entidade}</td>
                  <td className="px-3 py-2 text-right tabular-nums">{i.ocorrencias_14d}</td>
                  <td className="px-3 py-2 whitespace-nowrap">{i.ultima_vez}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
      <p className="text-sm" style={estiloSuave}>{itens.length} de {total} registros.</p>
      <Banda titulo="Detalhe" texto="Clique numa linha da fila para ver a ficha do item e decidir o que fazer com ele."
             selo="A decisão grava no log">
        <Ficha item={item} />
        {gravado && (
          <p role={gravado.tom === "positivo" ? "status" : "alert"} className="rounded-md border px-3 py-2 text-sm"
             style={{ borderColor: corDoTom(gravado.tom), color: corDoTom(gravado.tom) }}>
            {gravado.mensagem}
          </p>
        )}
        <Decisao key={`${item.impressao}|${item.decisao}|${rodada}`} item={item} opcoes={dados.decisoes} gravando={gravando} enviar={enviar} />
      </Banda>
      {/* A versão da fila entra na chave: depois de uma decisão ou de um Recarregar, o pedido
          é remontado com a situação e a observação novas (e um pedido que falhou é tentado de novo). */}
      <ClaudeCode key={`${item.impressao}|${versao}`} impressao={item.impressao} />
    </div>
  )
}

function ClaudeCode({ impressao }: { impressao: string }) {
  const { estado } = useDados(() => buscarClaudeCode(impressao), impressao)
  const [copiado, setCopiado] = useState<"ok" | "falhou" | null>(null)
  const copiar = async (texto: string) => {
    try {
      await navigator.clipboard.writeText(texto)
      setCopiado("ok")
    } catch {
      setCopiado("falhou")
    }
  }
  return (
    <Banda titulo="Corrigir com o Claude Code"
           texto="Leva o item escolhido acima ao Claude Code, que faz a triagem e abre o PR de correção. Nada é enviado sem o seu clique."
           selo="Abre em nova aba">
      {estado.tipo === "carregando" && <p className="text-sm" style={estiloSuave}>Montando o pedido…</p>}
      {estado.tipo === "erro" && (
        <p role="alert" className="text-sm" style={{ color: corDoTom("negativo") }}>
          Não deu para montar o pedido: {estado.mensagem}
        </p>
      )}
      {estado.tipo === "ok" && (
        <div className="space-y-3">
          <div className="flex flex-wrap gap-2">
            <a href={estado.dados.link_nova_sessao} target="_blank" rel="noopener noreferrer"
               className={classeBotao} style={estiloPrimario}>Nova sessão com este item</a>
            <a href={estado.dados.link_sessao_fixa} target="_blank" rel="noopener noreferrer"
               className={classeBotao} style={{ borderColor: "var(--borda)" }}>Abrir a sessão do Claude Code</a>
            <button type="button" className={classeBotao} style={{ borderColor: "var(--borda)" }}
                    onClick={() => void copiar(estado.dados.pedido)}>Copiar o pedido</button>
          </div>
          {copiado && (
            <p role="status" className="text-sm" style={{ color: corDoTom(copiado === "ok" ? "positivo" : "negativo") }}>
              {copiado === "ok" ? "Pedido copiado. Cole na sessão do Claude Code."
                : "O navegador não deixou copiar. Selecione o texto abaixo e copie à mão."}
            </p>
          )}
          <p className="text-sm" style={estiloSuave}>Pedido enviado ao Claude Code — copie para colar na sessão fixa.</p>
          <pre data-testid="restricoes-pedido-claude" className="max-h-72 overflow-auto whitespace-pre-wrap rounded-md border p-3 text-xs"
               style={cartao}>{estado.dados.pedido}</pre>
        </div>
      )}
    </Banda>
  )
}

function Seletor({ rotulo, valor, opcoes, mudar }: { rotulo: string; valor: string; opcoes: string[]; mudar: (v: string) => void }) {
  return (
    <label className="flex flex-col gap-1 text-sm">
      <span style={estiloSuave}>{rotulo}</span>
      <select value={valor} onChange={(e) => mudar(e.target.value)} className="rounded-md border px-2 py-1.5"
              style={{ ...cartao, color: "var(--texto)" }}>
        {opcoes.map((o) => <option key={o} value={o}>{o}</option>)}
      </select>
    </label>
  )
}

interface PropsPainel {
  dados: Restricoes
  versao: number
  filtro: FiltroRestricoes
  texto: string
  atualizando: boolean
  mudar: (campo: Exclude<keyof FiltroRestricoes, "busca">) => (v: string) => void
  digitar: (v: string) => void
  recarregar: () => void
}

/** Tudo o que o painel mostra (fontes, cards, opções, total e fila) vem da MESMA resposta. */
function Painel({ dados, versao, filtro, texto, atualizando, mudar, digitar, recarregar }: PropsPainel) {
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <dl className="flex flex-wrap gap-2" data-testid="restricoes-estado">
          {dados.fontes.map((f) => <Chip key={f.nome} rotulo={f.nome} valor={f.estado} tom={f.ok ? "positivo" : "negativo"} />)}
          <Chip rotulo="lido em" valor={dados.lido_em} tom="neutro" />
          <Chip rotulo="cache" valor={`${dados.cache_min} min`} tom="neutro" />
        </dl>
        <div className="flex items-center gap-3">
          {atualizando && <span role="status" className="text-sm" style={estiloSuave}>Atualizando…</span>}
          <button type="button" onClick={recarregar} title="Relê o log local e o do Supabase, ignorando o cache."
                  className="rounded-md border px-3 py-1.5 text-sm" style={{ ...cartao, color: "var(--texto)" }}>
            ↻ Recarregar
          </button>
        </div>
      </div>

      <section className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4" aria-label="Contagens">
        {dados.cards.map((c, n) => (
          <KpiCard key={c.rotulo} id={`restricoes-${n}`} titulo={c.rotulo} valor={String(c.valor)} detalhe={c.texto} tom={tomDe(c.tom)} />
        ))}
      </section>

      {dados.total === 0 ? (
        <p role="note" className="rounded-lg border p-4 text-sm" style={cartao}>✅ Nenhuma restrição registrada até agora.</p>
      ) : (
        <CardFila total={dados.total}>
          <p className="text-sm" style={estiloSuave}>
            Natureza, situação e tela filtram a lista. A busca percorre a mensagem e o código. Os itens de maior prioridade aparecem primeiro.
          </p>
          <div className="grid gap-3 rounded-lg border p-3 sm:grid-cols-2 lg:grid-cols-4" style={cartao}>
            <Seletor rotulo="Natureza" valor={filtro.natureza} opcoes={dados.filtros.naturezas.map((o) => o.rotulo)} mudar={mudar("natureza")} />
            <Seletor rotulo="Situação" valor={filtro.situacao} opcoes={dados.filtros.situacoes.map((o) => o.rotulo)} mudar={mudar("situacao")} />
            <Seletor rotulo="Tela" valor={filtro.tela} opcoes={dados.filtros.telas} mudar={mudar("tela")} />
            <label className="flex flex-col gap-1 text-sm">
              <span style={estiloSuave}>Buscar no texto ou no código</span>
              <input type="search" value={texto} maxLength={200} onChange={(e) => digitar(e.target.value)}
                     className="rounded-md border px-2 py-1.5" style={{ ...cartao, color: "var(--texto)" }} />
            </label>
          </div>
          <Fila dados={dados} versao={versao} recarregar={recarregar} />
        </CardFila>
      )}
    </div>
  )
}

function Carregando() {
  return <p role="status" style={estiloSuave}>Carregando…</p>
}

function Falha({ mensagem, tentar }: { mensagem: string; tentar: () => void }) {
  return (
    <div role="alert" style={{ color: "var(--cor-negativo)" }}>
      <p>Não foi possível carregar: {mensagem}</p>
      <button type="button" onClick={tentar} className="mt-2 rounded-md border px-3 py-1.5 text-sm"
              style={{ ...cartao, color: "var(--texto)" }}>
        Tentar de novo
      </button>
    </div>
  )
}

export function RestricoesApp() {
  // O filtro mora acima da busca: recarregar ou trocar o filtro nunca o perde.
  // null = ainda não escolhido; vale o padrão que a API devolve na 1ª leitura.
  const [escolha, setEscolha] = useState<FiltroRestricoes | null>(null)
  const [texto, setTexto] = useState("")
  const [recarga, setRecarga] = useState(0)
  const recargaFeita = useRef(0)
  // Última resposta boa: fica na tela enquanto a próxima chega (os filtros não somem).
  const [dados, setDados] = useState<Restricoes | null>(null)
  // Sobe a cada leitura nova da fila; o pedido ao Claude Code é remontado junto.
  const [versao, setVersao] = useState(0)

  const { estado, recarregar: tentarDeNovo } = useDados(() => {
    const reler = recarga > recargaFeita.current
    recargaFeita.current = recarga
    return buscarRestricoes(escolha ?? undefined, reler)
  }, `${recarga}|${JSON.stringify(escolha)}`)
  if (estado.tipo === "ok" && estado.dados !== dados) {
    setDados(estado.dados)
    setVersao((v) => v + 1)
  }

  const padrao = dados?.filtro ?? null
  const vigente = escolha ?? padrao
  useEffect(() => {
    const espera = setTimeout(() => setEscolha((f) => {
      const atual = f ?? padrao
      return !atual || atual.busca === texto ? f : { ...atual, busca: texto }
    }), ESPERA_BUSCA_MS)
    return () => clearTimeout(espera)
  }, [texto, padrao])
  const mudar = (campo: Exclude<keyof FiltroRestricoes, "busca">) => (v: string) => {
    if (vigente) setEscolha({ ...vigente, [campo]: v, busca: texto })
  }

  return (
    <div className="space-y-4">
      <header>
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h3 className="text-lg font-semibold">Restrições</h3>
          <span className="rounded-full border px-2 py-0.5 text-xs" style={{ borderColor: "var(--borda)", ...estiloSuave }}>Diagnóstico do app</span>
        </div>
        <p className="text-sm" style={estiloSuave}>
          Limitações de dado, erros e detalhes técnicos que as telas de uso não mostram mais ao usuário. Decida cada item:
          aceitar, corrigir ou acompanhar.
        </p>
      </header>
      {/* A falha não esconde o painel já lido: fontes e filtros seguem à mão para mudar o pedido. */}
      {estado.tipo === "erro" && <Falha mensagem={estado.mensagem} tentar={tentarDeNovo} />}
      {dados ? (
        <Painel dados={dados} versao={versao} filtro={vigente ?? dados.filtro} texto={texto} atualizando={estado.tipo === "carregando"}
                mudar={mudar} digitar={setTexto} recarregar={() => setRecarga((r) => r + 1)} />
      ) : (
        estado.tipo !== "erro" && <Carregando />
      )}
    </div>
  )
}
