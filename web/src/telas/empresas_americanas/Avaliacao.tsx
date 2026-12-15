import { useState } from "react"
import type { FormEvent } from "react"
import { Avisos } from "@/kit/Avisos"
import { CarregaDados } from "@/kit/CarregaDados"
import { Chat } from "@/kit/Chat"
import { KpiCard } from "@/kit/KpiCard"
import { TextoSimples } from "@/kit/TextoSimples"
import { useRota } from "@/lib/rota"
import { DetalhesTecnicos } from "@/kit/DetalhesTecnicos"
import type { Tom } from "@/types"
import { PainelAnaliseLlm } from "@/telas/empresas_b3/AnaliseLlm"
import {
  buscarAvaliacao, buscarChatPortfolioEua, enviarChatPortfolioEua, executarAnaliseLlmEua, limparChatPortfolioEua,
} from "./api"
import type { AvaliacaoEua, CampoMacro, CardFaixa, CardMacro, ItemAvaliacao } from "./tipos"

// Aba 🧠 Avaliação de Portfólio (etapa 5d). Só leitura: a carteira salva, o portão
// gravado nela, o câmbio, o cenário macro e a avaliação quantitativa saem prontos da
// API. Os controles macro vão no endereço, como os widgets do Streamlit no rerun;
// o 🚀 Executar Análise LLM e o chat usam o mesmo cenário macro da aba.

/** As seis chaves do cenário macro que a API aceita na query. */
const CHAVES_MACRO = [
  "fed_funds", "cpi_yoy", "real_gdp_yoy", "unemployment", "yield_curve_10y_2y", "high_yield_spread",
] as const

const suave = { color: "var(--texto-suave)" }
const TEXTO_CONVITE = "Clique **🚀 Executar Análise LLM** para o relatório qualitativo completo. O chat abaixo já " +
  "responde com os dados quantitativos reais da carteira e do universo americano."
const borda = { borderColor: "var(--borda)" }
const caixa = { ...borda, background: "var(--cartao)" }
const campo = { ...borda, background: "var(--cartao)", color: "var(--texto)" } as const

const TOM_DA_FAIXA: Record<CardFaixa["mod"], Tom> = { pos: "positivo", neg: "negativo", neu: "texto" }
const tomDoMacro = (cor: boolean | null): Tom => (cor === true ? "positivo" : cor === false ? "negativo" : "texto")

/** Só os controles macro que estão no endereço, na ordem da API. */
function consultaMacro(params: URLSearchParams): string {
  const p = new URLSearchParams()
  for (const chave of CHAVES_MACRO) {
    const v = params.get(chave)
    if (v !== null && v !== "") p.set(chave, v)
  }
  return p.toString()
}

export function AbaAvaliacao() {
  const { params } = useRota()
  const consulta = consultaMacro(params)
  return (
    <CarregaDados buscar={() => buscarAvaliacao(consulta)} chave={consulta}>
      {(d) => <Avaliacao d={d} consulta={consulta} />}
    </CarregaDados>
  )
}

function Avaliacao({ d, consulta }: { d: AvaliacaoEua; consulta: string }) {
  return (
    <div className="space-y-6 pt-4">
      <header>
        <h2 className="text-xl font-semibold">{d.titulo}</h2>
        <p className="mt-1 text-sm" style={suave}>{d.intro}</p>
        <p className="mt-1 text-xs" style={suave}>{d.nota}</p>
      </header>
      {d.mensagem && (
        <div role="status" className="rounded-lg border p-3 text-sm" style={caixa}>
          <TextoSimples texto={d.mensagem} />
        </div>
      )}
      <Avisos avisos={d.avisos} />
      {d.carteira && <Carteira c={d.carteira} />}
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
      {d.cambio && (
        <p data-testid="cambio" className="text-xs leading-relaxed" style={suave}>
          💱 <strong>{d.cambio.titulo}</strong> {d.cambio.texto}{d.cambio.referencia}
        </p>
      )}
      {d.macro && <Macro m={d.macro} />}
      {d.quantitativa && d.quantitativa.cards.length > 0 && (
        <section aria-label={d.quantitativa.titulo} className="space-y-3">
          <h3 className="text-lg font-semibold">{d.quantitativa.titulo}</h3>
          <Cards id="quant" cards={d.quantitativa.cards} />
        </section>
      )}
      <DetalhesTecnicos detalhes={d.detalhes} />
      {d.estado === "ok" && (
        <PainelAnaliseLlm executar={() => executarAnaliseLlmEua(cenarioDaConsulta(consulta))}
                          textoFontes={null} textoConvite={TEXTO_CONVITE}
                          tituloAlocacao="🎯 Alocação do Modelo (Quanti + Quali)" />
      )}
      {d.estado === "ok" && <ChatPortfolioEua consulta={consulta} />}
    </div>
  )
}

/** Os controles macro do endereço viram o cenário que o chat manda à API. */
function cenarioDaConsulta(consulta: string): Record<string, number> {
  const cenario: Record<string, number> = {}
  for (const [chave, v] of new URLSearchParams(consulta)) cenario[chave] = Number(v)
  return cenario
}

function ChatPortfolioEua({ consulta }: { consulta: string }) {
  return (
    <CarregaDados buscar={buscarChatPortfolioEua} chave="chat-portfolio-eua">
      {(info) => (
        <Chat
          info={info}
          enviar={(pergunta) => enviarChatPortfolioEua(pergunta, cenarioDaConsulta(consulta))}
          limpar={limparChatPortfolioEua}
        />
      )}
    </CarregaDados>
  )
}

function Cards({ id, cards }: { id: string; cards: CardFaixa[] }) {
  return (
    <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
      {cards.map((c, i) => (
        <KpiCard key={c.rotulo} id={`${id}-${i}`} titulo={c.rotulo} valor={c.valor} detalhe={c.sub}
                 tom={TOM_DA_FAIXA[c.mod] ?? "texto"} />
      ))}
    </div>
  )
}

function Carteira({ c }: { c: NonNullable<AvaliacaoEua["carteira"]> }) {
  return (
    <section aria-label={c.nome} className="space-y-3">
      <h3 className="text-lg font-semibold">📂 {c.nome}</h3>
      <Cards id="carteira" cards={c.cards} />
      <ul aria-label="Empresas da carteira" className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-6">
        {c.itens.map((it) => <Item key={it.ticker} it={it} />)}
      </ul>
    </section>
  )
}

function Item({ it }: { it: ItemAvaliacao }) {
  const legenda = [it.nome, it.setor, it.industria].filter(Boolean).join(" · ")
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

function Macro({ m }: { m: NonNullable<AvaliacaoEua["macro"]> }) {
  return (
    <section aria-label={m.titulo} className="space-y-3">
      <h3 className="flex flex-wrap items-center gap-2 text-lg font-semibold">
        {m.titulo}
        <span data-testid="selo-macro" className="rounded-full border px-3 py-0.5 text-xs font-normal"
              style={{ ...borda, color: m.selo.observado ? "var(--cor-info)" : "var(--cor-alerta)" }}>
          {m.selo.texto}
        </span>
      </h3>
      <div className="grid gap-3 sm:grid-cols-3 lg:grid-cols-6">
        {m.cards.map((c: CardMacro, i) => (
          <KpiCard key={c.rotulo} id={`macro-${i}`} titulo={c.rotulo} valor={c.valor} detalhe={c.sub}
                   tom={tomDoMacro(c.cor)} />
        ))}
      </div>
      {m.impulsos.length > 0 && (
        <div>
          <p className="text-xs" style={suave}>{m.legenda_setores}</p>
          <ul aria-label={m.legenda_setores} className="mt-1 flex flex-wrap gap-2">
            {m.impulsos.map((i) => (
              <li key={i.setor} className="rounded-full border px-3 py-0.5 text-xs" style={borda}>{i.texto}</li>
            ))}
          </ul>
        </div>
      )}
      <Controles c={m.controles} ajustado={m.ajustado} />
    </section>
  )
}

function Controles({ c, ajustado }: { c: NonNullable<AvaliacaoEua["macro"]>["controles"]; ajustado: boolean }) {
  const { mudarParams } = useRota()
  const [valores, setValores] = useState<Record<string, string>>(
    () => Object.fromEntries(c.campos.map((f) => [f.chave, String(f.atual)])))

  // Só o que difere do ponto de partida vai para o endereço; igual ao observado não vira premissa.
  const aplicar = (e: FormEvent) => {
    e.preventDefault()
    const mudancas: Record<string, string | null> = {}
    for (const f of c.campos) {
      const v = (valores[f.chave] ?? "").trim()
      mudancas[f.chave] = v === "" || Number(v) === f.valor ? null : v
    }
    mudarParams(mudancas)
  }
  const voltar = () => mudarParams(Object.fromEntries(CHAVES_MACRO.map((k) => [k, null])))

  return (
    <details open={ajustado} className="rounded-lg border p-3" style={caixa}>
      <summary className="cursor-pointer font-semibold">{c.titulo}</summary>
      <p className="mt-2 text-xs" style={suave}>{c.texto}</p>
      <form onSubmit={aplicar} noValidate className="mt-3 space-y-3">
        <div className="grid gap-3 sm:grid-cols-3">
          {c.campos.map((f: CampoMacro) => (
            <label key={f.chave} className="flex flex-col gap-1 text-sm">
              <span>{f.rotulo}</span>
              <input type="number" inputMode="decimal" name={f.chave} min={f.minimo} max={f.maximo} step={f.passo}
                     value={valores[f.chave] ?? ""} onChange={(e) => setValores((v) => ({ ...v, [f.chave]: e.target.value }))}
                     className="rounded-md border px-2 py-1.5" style={campo} />
              <span className="text-xs" style={suave}>{f.minimo} a {f.maximo}</span>
            </label>
          ))}
        </div>
        <div className="flex flex-wrap gap-2">
          <button type="submit" className="rounded-md border px-3 py-1.5 text-sm font-semibold" style={campo}>
            Aplicar cenário
          </button>
          {ajustado && (
            <button type="button" onClick={voltar} className="rounded-md border px-3 py-1.5 text-sm" style={campo}>
              Voltar ao cenário observado
            </button>
          )}
        </div>
      </form>
    </details>
  )
}
