import type { ReactNode } from "react"
import { Avisos } from "@/kit/Avisos"
import { CarregaDados } from "@/kit/CarregaDados"
import { Chat } from "@/kit/Chat"
import { KpiCard } from "@/kit/KpiCard"
import { TextoSimples } from "@/kit/TextoSimples"
import { corDoTom } from "@/lib/tons"
import { DetalhesTecnicos } from "@/kit/DetalhesTecnicos"
import type { Tom } from "@/types"
import { PainelAnaliseLlm } from "./AnaliseLlm"
import { buscarAvaliacaoB3, buscarChatPortfolioB3, enviarChatPortfolioB3, limparChatPortfolioB3 } from "./api"
import type { AvaliacaoB3, CardCarteiraB3, CardMacroB3, ItemAvaliacaoB3 } from "./tipos"

// Aba 🧠 Avaliação de Portfólio da B3 (etapa 6d1). Só leitura: a carteira salva, o portão
// gravado nela e o cenário macro saem prontos da API. A 🤖 Análise Qualitativa via LLM
// (relatórios por empresa, alocação e conclusão) roda num botão (AnaliseLlm.tsx); o chat
// da carteira salva vem por último.

const suave = { color: "var(--texto-suave)" }
const caixa = { borderColor: "var(--borda)", background: "var(--cartao)" }

const TOM_DA_FAIXA: Record<CardCarteiraB3["mod"], Tom> = { pos: "positivo", neg: "negativo", neu: "texto" }
const tomDoDelta = (cor: boolean | null): Tom => (cor === true ? "positivo" : cor === false ? "negativo" : "neutro")

export function AbaAvaliacaoB3() {
  return (
    <CarregaDados buscar={buscarAvaliacaoB3} chave="avaliacao-b3">
      {(d) => (
        <CorpoAvaliacao d={d}>
          <PainelAnaliseLlm />
          <ChatPortfolioB3 />
        </CorpoAvaliacao>
      )}
    </CarregaDados>
  )
}

/** O corpo da aba, também usado na Seleção de FIIs. `children` (a análise por LLM e o
 * chat) só aparece com uma carteira salva válida. */
export function CorpoAvaliacao({ d, rotuloItens = "Empresas da carteira", children }: {
  d: AvaliacaoB3; rotuloItens?: string; children?: ReactNode
}) {
  return (
    <div className="space-y-6 pt-4">
      <header>
        <h2 className="text-xl font-semibold">{d.titulo}</h2>
        <div className="mt-1 text-sm" style={suave}><TextoSimples texto={d.intro} /></div>
        <p className="mt-1 text-xs" style={suave}>{d.nota}</p>
      </header>
      {d.mensagem && (
        <div role="status" className="rounded-lg border p-3 text-sm" style={caixa}>
          <TextoSimples texto={d.mensagem} />
        </div>
      )}
      <Avisos avisos={d.avisos} />
      {d.carteira && <Carteira c={d.carteira} rotuloItens={rotuloItens} />}
      {d.portao && (
        <details open={d.portao.aberto} className="rounded-lg border p-3" style={caixa}>
          <summary className="cursor-pointer font-semibold">{d.portao.titulo}</summary>
          {d.portao.nota && <p className="mt-2 text-xs" style={suave}>{d.portao.nota}</p>}
          {d.portao.legenda && <p className="mt-2 text-xs" style={suave}>{d.portao.legenda}</p>}
          {d.portao.linhas.length > 0 && (
            <ul className="mt-2 list-disc space-y-1 pl-5 text-sm">
              {d.portao.linhas.map((l, i) => <li key={i}><TextoSimples texto={l.texto} /></li>)}
            </ul>
          )}
        </details>
      )}
      {d.macro && <Macro m={d.macro} />}
      <DetalhesTecnicos detalhes={d.detalhes} />
      {d.estado === "ok" && children}
    </div>
  )
}

/** Chat da carteira salva, por último na aba (como no Streamlit). Os gráficos
 * que a IA pede ficam no Streamlit; aqui vai só o texto. */
function ChatPortfolioB3() {
  return (
    <CarregaDados discreto buscar={buscarChatPortfolioB3} chave="chat-portfolio-b3">
      {(info) => (
        <Chat info={info}
          enviar={(pergunta) => enviarChatPortfolioB3(pergunta)}
          limpar={limparChatPortfolioB3} />
      )}
    </CarregaDados>
  )
}

function Carteira({ c, rotuloItens }: { c: NonNullable<AvaliacaoB3["carteira"]>; rotuloItens: string }) {
  return (
    <section aria-label={c.nome} className="space-y-3">
      <h3 className="text-lg font-semibold">📂 {c.nome}</h3>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {c.cards.map((k, i) => (
          <KpiCard key={k.rotulo} id={`carteira-${i}`} titulo={k.rotulo} valor={k.valor} detalhe={k.sub}
                   tom={TOM_DA_FAIXA[k.mod] ?? "texto"} />
        ))}
      </div>
      <ul aria-label={rotuloItens} className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-6">
        {c.itens.map((it) => <Item key={it.ticker} it={it} />)}
      </ul>
    </section>
  )
}

function Item({ it }: { it: ItemAvaliacaoB3 }) {
  const legenda = [it.nome, it.setor, it.segmento].filter(Boolean).join(" · ")
  return (
    <li data-testid={`item-${it.ticker}`} title={legenda}
        className="flex flex-col items-center gap-1 rounded-lg border p-2 text-center" style={caixa}>
      <span className="relative inline-flex h-10 w-10 items-center justify-center overflow-hidden rounded-lg text-sm font-bold"
            style={{ background: "color-mix(in srgb, #5B8DEF 25%, var(--cartao))" }}>
        {it.ticker.slice(0, 1)}
        {it.logo && (
          <img src={it.logo} alt="" loading="lazy" className="absolute inset-0 h-full w-full bg-white object-contain"
               onError={(e) => { e.currentTarget.style.display = "none" }} />
        )}
      </span>
      <span className="text-sm font-extrabold">{it.ticker}</span>
      <span className="text-xs" style={suave}>{it.peso}</span>
    </li>
  )
}

function Macro({ m }: { m: NonNullable<AvaliacaoB3["macro"]> }) {
  return (
    <section aria-label={m.titulo} className="space-y-3">
      <h3 className="text-lg font-semibold">{m.titulo}</h3>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {m.cards.map((c, i) => <CardMacro key={c.rotulo} id={`macro-${i}`} c={c} />)}
      </div>
    </section>
  )
}

/** Como no Streamlit, a cor vai no delta contra o ano anterior, não no valor. */
function CardMacro({ id, c }: { id: string; c: CardMacroB3 }) {
  return (
    <div data-testid={id} className="rounded-lg border p-4" style={caixa}>
      <div className="text-xs uppercase tracking-wide" style={suave}>{c.rotulo}</div>
      <div className="mt-1 whitespace-nowrap text-2xl font-bold">{c.valor}</div>
      <div data-testid={`delta-${id}`} data-tom={tomDoDelta(c.cor)} className="mt-1 text-xs"
           style={{ color: corDoTom(tomDoDelta(c.cor)) }}>
        {c.delta}
      </div>
    </div>
  )
}
