import { useEffect, useState, type ReactNode } from "react"
import { CarregaDados } from "@/kit/CarregaDados"
import { KpiCard } from "@/kit/KpiCard"
import { corDoTom } from "@/lib/tons"
import type { Tom } from "@/types"
import { buscarRestricoes } from "./api"
import type { FiltroRestricoes, ItemRestricao, Restricoes } from "./tipos"

/**
 * 🧭 Restrições, só leitura: a fila de lacunas que `core.lacunas.painel`
 * funde (log local + nuvem), a mesma de `views/configuracoes_restricoes.py`.
 * Contagens, filtro, rótulos e datas vêm prontos da API; aqui só se desenha.
 * A "Decisão" (grava no log) e o atalho do Claude Code seguem no Streamlit.
 */

const estiloSuave = { color: "var(--texto-suave)" }
const cartao = { borderColor: "var(--borda)", background: "var(--cartao)" }
const TOM: Record<string, Tom> = { danger: "negativo", warning: "alerta", info: "info", ok: "positivo" }
const tomDe = (t: string): Tom => TOM[t] ?? "neutro"
const ESPERA_BUSCA_MS = 300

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

function Fila({ dados }: { dados: Restricoes }) {
  const { itens, total } = dados
  const [escolhido, setEscolhido] = useState<string | null>(null)
  if (!itens.length) {
    return (
      <div className="space-y-1">
        <p className="text-sm" style={estiloSuave}>0 de {total} registros.</p>
        <p role="note" className="text-sm">Nenhum registro atende a esses filtros — filtro estreito parece ausência de problema.</p>
      </div>
    )
  }
  const item = itens.find((i) => i.impressao === escolhido) ?? itens[0]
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
                <tr key={i.impressao} aria-selected={ativo} onClick={() => setEscolhido(i.impressao)}
                    className="cursor-pointer border-t align-top"
                    style={{ borderColor: "var(--borda)", background: ativo ? "var(--fundo)" : undefined }}>
                  <td className="px-3 py-2">{i.reincidente ? "⚠" : ""}</td>
                  <td className="px-3 py-2 whitespace-nowrap">{i.tela}</td>
                  <td className="px-3 py-2 whitespace-nowrap" style={{ color: corDoTom(tomDe(i.tom)) }}>{i.natureza}</td>
                  <td className="px-3 py-2 whitespace-nowrap">{i.situacao}</td>
                  <td className="px-3 py-2">
                    <button type="button" className="text-left hover:underline" onClick={() => setEscolhido(i.impressao)}>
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
      <Banda titulo="Detalhe" texto="Clique numa linha da fila para ver a ficha do item." selo="Só leitura">
        <Ficha item={item} />
        <p role="note" className="text-sm" style={estiloSuave}>
          A decisão sobre o item (aceitar, corrigir ou acompanhar) e o atalho para corrigir com o Claude Code
          continuam no app Streamlit: eles gravam no log.
        </p>
      </Banda>
    </div>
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

function Painel({ base, recarregar }: { base: Restricoes; recarregar: () => void }) {
  const [filtro, setFiltro] = useState<FiltroRestricoes>(base.filtro)
  const [texto, setTexto] = useState(base.filtro.busca)
  useEffect(() => {
    const espera = setTimeout(() => setFiltro((f) => (f.busca === texto ? f : { ...f, busca: texto })), ESPERA_BUSCA_MS)
    return () => clearTimeout(espera)
  }, [texto])
  const mudar = (campo: keyof FiltroRestricoes) => (v: string) => setFiltro((f) => ({ ...f, [campo]: v }))

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <dl className="flex flex-wrap gap-2" data-testid="restricoes-estado">
          {base.fontes.map((f) => <Chip key={f.nome} rotulo={f.nome} valor={f.estado} tom={f.ok ? "positivo" : "negativo"} />)}
          <Chip rotulo="lido em" valor={base.lido_em} tom="neutro" />
          <Chip rotulo="cache" valor={`${base.cache_min} min`} tom="neutro" />
        </dl>
        <button type="button" onClick={recarregar} title="Relê o log local e o do Supabase, ignorando o cache."
                className="rounded-md border px-3 py-1.5 text-sm" style={{ ...cartao, color: "var(--texto)" }}>
          ↻ Recarregar
        </button>
      </div>

      <section className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4" aria-label="Contagens">
        {base.cards.map((c, n) => (
          <KpiCard key={c.rotulo} id={`restricoes-${n}`} titulo={c.rotulo} valor={String(c.valor)} detalhe={c.texto} tom={tomDe(c.tom)} />
        ))}
      </section>

      {base.total === 0 ? (
        <p role="note" className="rounded-lg border p-4 text-sm" style={cartao}>✅ Nenhuma restrição registrada até agora.</p>
      ) : (
        <Banda titulo="Fila de itens"
               texto="Natureza, situação e tela filtram a lista; a busca varre a mensagem e o código. A ordem é a do corretor: maior prioridade primeiro."
               selo={`${base.total} no log`}>
          <div className="grid gap-3 rounded-lg border p-3 sm:grid-cols-2 lg:grid-cols-4" style={cartao}>
            <Seletor rotulo="Natureza" valor={filtro.natureza} opcoes={base.filtros.naturezas.map((o) => o.rotulo)} mudar={mudar("natureza")} />
            <Seletor rotulo="Situação" valor={filtro.situacao} opcoes={base.filtros.situacoes.map((o) => o.rotulo)} mudar={mudar("situacao")} />
            <Seletor rotulo="Tela" valor={filtro.tela} opcoes={base.filtros.telas} mudar={mudar("tela")} />
            <label className="flex flex-col gap-1 text-sm">
              <span style={estiloSuave}>Buscar no texto ou no código</span>
              <input type="search" value={texto} maxLength={200} onChange={(e) => setTexto(e.target.value)}
                     className="rounded-md border px-2 py-1.5" style={{ ...cartao, color: "var(--texto)" }} />
            </label>
          </div>
          <CarregaDados buscar={() => buscarRestricoes(filtro)} chave={`${base.lido_em}|${JSON.stringify(filtro)}`}>
            {(dados) => <Fila dados={dados} />}
          </CarregaDados>
        </Banda>
      )}
    </div>
  )
}

export function RestricoesApp() {
  const [recarga, setRecarga] = useState(0)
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
      <CarregaDados buscar={() => buscarRestricoes(undefined, recarga > 0)} chave={String(recarga)}>
        {(base) => <Painel base={base} recarregar={() => setRecarga((r) => r + 1)} />}
      </CarregaDados>
    </div>
  )
}
