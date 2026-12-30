import { useState } from "react"
import type { FormEvent } from "react"
import { Avisos } from "@/kit/Avisos"
import { CarregaDados } from "@/kit/CarregaDados"
import { Chat } from "@/kit/Chat"
import { GraficoBarras } from "@/kit/GraficoBarras"
import { GraficoLinha } from "@/kit/GraficoLinha"
import { KpiCard } from "@/kit/KpiCard"
import { Secao } from "@/kit/Secao"
import { useRota } from "@/lib/rota"
import { DetalhesTecnicos } from "@/kit/DetalhesTecnicos"
import { SecaoRelatorioAnalista } from "@/kit/RelatorioAnalista"
import {
  buscarCandidatosB3, buscarChatAtivoB3, buscarEmpresaB3, buscarRelatorioB3, enviarChatAtivoB3, limparChatAtivoB3,
} from "./api"
import type { AnaliseEmpresaB3, BuscaEmpresaB3, CardB3, SerieB3 } from "./tipos"
import { ScoreEmpresaB3 } from "./Score"

const suave = { color: "var(--texto-suave)" }
const borda = { borderColor: "var(--borda)" }
const caixa = { ...borda, background: "var(--cartao)" }
const ativo = { ...borda, background: "color-mix(in srgb, var(--cor-info) 22%, var(--cartao))" }

/** Mesmo texto do core (`MSG_SEM_BUSCA`): a tela sem ticker escolhido. */
export const MSG_SEM_BUSCA = "Digite um ticker ou o nome da empresa e clique em **Analisar**."

// Formatação só de exibição: os números chegam prontos da API; aqui só o eixo e a dica dos gráficos.
const nf = (casas: number) => new Intl.NumberFormat("pt-BR", { minimumFractionDigits: casas, maximumFractionDigits: casas })
const compacto = new Intl.NumberFormat("pt-BR", { notation: "compact", maximumFractionDigits: 1 })
const brl = (v: number | null) => (v === null || !Number.isFinite(v) ? "—" : `R$ ${nf(2).format(v)}`)
const brlCompacto = (v: number | null) => (v === null || !Number.isFinite(v) ? "—" : `R$ ${compacto.format(v)}`)
const pct = (v: number | null) => (v === null || !Number.isFinite(v) ? "—" : `${nf(2).format(v)}%`)
const pctEixo = (v: number) => `${nf(0).format(v)}%`

// Mesmas cores do Streamlit, nessa ordem: positivo, info, alerta, negativo e as duas extras do DRE.
const CORES = ["var(--cor-positivo)", "var(--cor-info)", "var(--cor-alerta)", "var(--cor-negativo)", "#9B59B6", "#E67E22"]
const CORES_FLUXO = ["var(--cor-positivo)", "var(--cor-negativo)", "var(--cor-info)"]
const CORES_CAPITAL = ["var(--cor-positivo)", "var(--cor-alerta)", "var(--cor-negativo)"]

/** Texto com `**negrito**` (markdown do Streamlit), sem HTML cru. */
function Negrito({ texto }: { texto: string }) {
  return <>{texto.split("**").map((parte, i) => (i % 2 === 1 ? <strong key={i}>{parte}</strong> : parte))}</>
}

const GRADES: Record<number, string> = {
  1: "", 2: "sm:grid-cols-2", 3: "sm:grid-cols-2 lg:grid-cols-3", 4: "sm:grid-cols-2 lg:grid-cols-4",
}

function Cards({ id, cards, colunas = 4 }: { id: string; cards: CardB3[]; colunas?: number }) {
  if (cards.length === 0) return null
  return (
    <div className={`grid gap-3 ${GRADES[Math.min(Math.max(colunas, 1), 4)]}`}>
      {cards.map((c, i) => (
        <KpiCard key={`${c.rotulo}-${i}`} id={`${id}-${i}`} titulo={c.rotulo} valor={c.valor} detalhe={c.legenda} tom={c.tom} />
      ))}
    </div>
  )
}

/** Seletor de indicadores (o multiselect do Streamlit) em botões liga/desliga. */
function SerieComSeletor({ rotulo, serie, tipo, formatar, formatarEixo }: {
  rotulo: string; serie: SerieB3; tipo: "linha" | "barras"
  formatar: (v: number | null) => string; formatarEixo: (v: number) => string
}) {
  const [ligadas, setLigadas] = useState<string[]>(serie.padrao)
  const alternar = (chave: string) =>
    setLigadas((atual) => (atual.includes(chave) ? atual.filter((c) => c !== chave) : [...atual, chave]))
  const series = serie.opcoes
    .filter((o) => ligadas.includes(o.chave))
    .map((o) => ({ chave: o.chave, nome: o.rotulo, cor: CORES[serie.opcoes.indexOf(o) % CORES.length], pontos: true }))
  return (
    <div className="space-y-3">
      <div role="group" aria-label={`Indicadores — ${rotulo}`} className="flex flex-wrap gap-2">
        {serie.opcoes.map((o) => {
          const ligada = ligadas.includes(o.chave)
          return (
            <button key={o.chave} type="button" aria-pressed={ligada} onClick={() => alternar(o.chave)}
                    className="rounded-full border px-3 py-1 text-xs" style={ligada ? ativo : caixa}>
              {o.rotulo}
            </button>
          )
        })}
      </div>
      {series.length > 0 && (tipo === "linha"
        ? <GraficoLinha rotulo={rotulo} dados={serie.linhas} categoria="data" series={series}
                        formatar={formatar} formatarEixo={formatarEixo} altura={340} />
        : <GraficoBarras rotulo={rotulo} dados={serie.linhas} categoria="data" series={series}
                         formatar={formatar} formatarEixo={formatarEixo} />)}
    </div>
  )
}

/** Série sem seletor no Streamlit (fluxo de caixa, capital): todas as colunas, barras agrupadas. */
function SerieFixa({ rotulo, serie, cores }: { rotulo: string; serie: SerieB3; cores: string[] }) {
  const series = serie.opcoes.map((o, i) => ({ chave: o.chave, nome: o.rotulo, cor: cores[i % cores.length] }))
  return <GraficoBarras rotulo={rotulo} dados={serie.linhas} categoria="data" series={series}
                        formatar={brlCompacto} formatarEixo={brlCompacto} />
}

function Logo({ ticker, logo }: { ticker: string; logo?: string }) {
  return (
    <span className="relative inline-flex h-16 w-16 shrink-0 items-center justify-center overflow-hidden rounded-xl text-2xl font-bold"
          style={{ background: "color-mix(in srgb, #5B8DEF 25%, var(--cartao))" }}>
      {ticker.slice(0, 1)}
      {logo && (
        <img src={logo} alt="" loading="lazy" className="absolute inset-0 h-full w-full bg-white object-contain"
             onError={(e) => { e.currentTarget.style.display = "none" }} />
      )}
    </span>
  )
}

function Preco({ d }: { d: AnaliseEmpresaB3 }) {
  const periodos = d.periodos ?? []
  const [periodo, setPeriodo] = useState(d.periodo_padrao ?? "Máx")
  const precos = d.precos ?? []
  const inicio = periodos.find((p) => p.rotulo === periodo)?.inicio ?? null
  const dados = inicio ? precos.filter((p) => p.data >= inicio) : precos
  return (
    <div className="space-y-3">
      <div role="radiogroup" aria-label="Período" className="flex flex-wrap gap-2">
        {periodos.map((p) => (
          <button key={p.rotulo} type="button" role="radio" aria-checked={p.rotulo === periodo}
                  onClick={() => setPeriodo(p.rotulo)} className="rounded-full border px-3 py-1 text-xs"
                  style={p.rotulo === periodo ? ativo : caixa}>
            {p.rotulo}
          </button>
        ))}
      </div>
      <GraficoLinha rotulo={`Preço da ação ${d.ticker} (R$)`} dados={dados} categoria="data"
                    series={[{ chave: "preco", nome: "Preço (R$)", cor: "var(--cor-info)" }]}
                    formatar={brl} formatarEixo={brlCompacto} altura={280} />
    </div>
  )
}

/** Ticker fora do universo B3: o erro, as sugestões (que abrem a análise) e a varredura do armazém. */
function Fora({ f, aoAbrir }: { f: NonNullable<AnaliseEmpresaB3["fora"]>; aoAbrir: (ticker: string) => void }) {
  return (
    <div className="space-y-2">
      <p role="status" className="rounded-lg border px-3 py-2 text-sm" style={{ ...borda, color: "var(--cor-negativo)" }}>
        🚫 {f.erro}
      </p>
      {f.sugestoes.length > 0 && (
        <div className="flex flex-wrap items-center gap-2 text-xs" style={suave}>
          <span>Talvez você queira:</span>
          {f.sugestoes.map((s) => (
            <button key={s} type="button" onClick={() => aoAbrir(s)}
                    className="rounded-full border px-3 py-1 font-mono" style={caixa}>{s}</button>
          ))}
        </div>
      )}
      {f.varredura && <p className="text-xs" style={suave}>{f.varredura}</p>}
    </div>
  )
}

function Fundamentos({ d }: { d: AnaliseEmpresaB3 }) {
  const dividendos = d.dividendos ?? []
  return (
    <>
      <Secao titulo="📈 Crescimento Médio Anual (CAGR)"><Cards id="cagr" cards={d.cagr ?? []} /></Secao>
      {(d.ultimo ?? []).length > 0 && (
        <Secao titulo="📋 Último Exercício Disponível"><Cards id="ultimo" cards={d.ultimo ?? []} /></Secao>
      )}
      {d.titulo_dre && (
        <Secao titulo="📊 Demonstrações Financeiras — Histórico">
          {d.dre && <SerieComSeletor rotulo="Demonstrações financeiras (R$, valores absolutos)" serie={d.dre}
                                     tipo="linha" formatar={brlCompacto} formatarEixo={brlCompacto} />}
        </Secao>
      )}
      {dividendos.length > 0 && (
        <Secao titulo="💰 Dividendos por ação">
          <GraficoBarras rotulo="Dividendos por ação (R$/ação, soma anual)" dados={dividendos} categoria="data"
                         series={[{ chave: "valor", nome: "R$/ação", cor: "var(--cor-alerta)" }]}
                         formatar={brl} formatarEixo={brl} altura={240} />
        </Secao>
      )}
      {d.titulo_multiplos && (
        <Secao titulo="📊 Gráfico de Múltiplos — Histórico">
          {d.multiplos && <SerieComSeletor rotulo="Múltiplos históricos (%)" serie={d.multiplos} tipo="barras"
                                           formatar={pct} formatarEixo={pctEixo} />}
        </Secao>
      )}
      {d.fluxo && (
        <Secao titulo="💰 Fluxo de Caixa">
          <div className="space-y-3">
            <Cards id="fluxo" cards={d.fluxo.cards} colunas={d.fluxo.cards.length} />
            {d.fluxo.serie && <SerieFixa rotulo="Fluxo de caixa (R$)" serie={d.fluxo.serie} cores={CORES_FLUXO} />}
          </div>
        </Secao>
      )}
      {d.capital && (
        <Secao titulo="🏛️ Estrutura de Capital e Dívida">
          <div className="space-y-3">
            <Cards id="capital" cards={d.capital.cards} colunas={d.capital.cards.length} />
            {d.capital.serie && <SerieFixa rotulo="Caixa e dívida (R$)" serie={d.capital.serie} cores={CORES_CAPITAL} />}
          </div>
        </Secao>
      )}
    </>
  )
}

function Analise({ d, aoAbrir }: { d: AnaliseEmpresaB3; aoAbrir: (ticker: string) => void }) {
  if (d.vazio || d.fora) {
    return (
      <div className="space-y-3">
        {d.vazio && <p role="status" className="rounded-lg border px-3 py-2 text-sm" style={borda}>{d.vazio}</p>}
        {d.fora && <Fora f={d.fora} aoAbrir={aoAbrir} />}
        <Avisos avisos={d.avisos} />
        <DetalhesTecnicos detalhes={d.detalhes} />
      </div>
    )
  }
  const retornos = [...(d.retornos ?? [])].reverse()
  const temPrecos = (d.precos ?? []).length > 0
  return (
    <div className="space-y-2">
      <header className="flex flex-wrap items-center gap-4">
        <Logo ticker={d.ticker} logo={d.logo} />
        <div className="min-w-0 flex-1">
          <h3 className="text-2xl font-extrabold">{d.ticker} — {d.nome}</h3>
          <p className="text-xs" style={suave}>{d.setor || "—"} · {d.subsetor || "—"}</p>
        </div>
        <div className="text-right">
          <div data-testid="preco-atual" className="text-2xl font-extrabold" style={{ color: "var(--cor-positivo)" }}>
            {d.cotacao?.texto ?? "—"}
          </div>
          <div className="text-xs" style={suave}>{d.cotacao?.legenda}</div>
        </div>
      </header>
      {d.legenda_indicadores && <p className="text-xs" style={suave}>{d.legenda_indicadores}</p>}
      <Avisos avisos={d.avisos} />

      {temPrecos && <Secao titulo="📉 Preço da Ação"><Preco d={d} /></Secao>}
      {temPrecos && retornos.length > 0 && (
        <Secao titulo="📊 Retorno Anual do Preço">
          <GraficoBarras rotulo="Retorno anual do preço (%)" dados={retornos} categoria="ano" horizontal empilhado sinal
                         series={[{ chave: "alta", nome: "Alta", cor: "var(--cor-positivo)" },
                                  { chave: "queda", nome: "Queda", cor: "var(--cor-negativo)" }]}
                         formatar={pct} formatarEixo={pctEixo} altura={Math.max(250, retornos.length * 28)} />
        </Secao>
      )}

      {d.fundamentos && <Fundamentos d={d} />}

      {d.sem_precos && (
        <div className="space-y-1 pt-2">
          <p role="status" className="rounded-lg border px-3 py-2 text-sm" style={{ ...borda, color: "var(--cor-info)" }}>
            {d.sem_precos.info}
          </p>
          {d.sem_precos.varredura && <p className="text-xs" style={suave}>{d.sem_precos.varredura}</p>}
        </div>
      )}

      {(d.indicadores ?? []).map((g) => (
        <Secao key={g.grupo} titulo={g.titulo}>
          {g.legenda
            ? <p className="text-xs" style={suave}>{g.legenda}</p>
            : <Cards id={g.grupo} cards={g.cards} colunas={g.colunas} />}
        </Secao>
      ))}

      <ScoreEmpresaB3 ticker={d.ticker} />

      <SecaoRelatorioAnalista buscar={() => buscarRelatorioB3(d.ticker)} chave={`relatorio-b3-${d.ticker}`} />

      <ChatAtivo ticker={d.ticker} />

      <DetalhesTecnicos detalhes={d.detalhes} />
    </div>
  )
}

/** O chat do ativo fecha a análise, como no Streamlit; uma conversa por empresa. */
function ChatAtivo({ ticker }: { ticker: string }) {
  return (
    <CarregaDados discreto buscar={() => buscarChatAtivoB3(ticker)} chave={`chat-ativo-b3-${ticker}`}>
      {(info) => (
        <Chat
          info={info}
          rotulo={`Chat sobre ${ticker}`}
          enviar={(pergunta) => enviarChatAtivoB3(ticker, pergunta)}
          limpar={() => limparChatAtivoB3(ticker)}
        />
      )}
    </CarregaDados>
  )
}

/** Busca do botão Analisar: um candidato abre direto, vários viram escolha, nenhum segue como ticker. */
function Busca({ inicial, aoAbrir, aoEscolher }: {
  inicial: string; aoAbrir: (ticker: string) => void; aoEscolher: (r: BuscaEmpresaB3 | null) => void
}) {
  const [texto, setTexto] = useState(inicial)
  const [carregando, setCarregando] = useState(false)
  const [erro, setErro] = useState<string | null>(null)
  const enviar = (e: FormEvent) => {
    e.preventDefault()
    if (!texto.trim()) return
    setCarregando(true)
    setErro(null)
    buscarCandidatosB3(texto.trim())
      .then((r) => {
        if (r.abrir) {
          aoEscolher(null)
          aoAbrir(r.abrir)
        } else aoEscolher(r)
      })
      .catch((err: unknown) => setErro(err instanceof Error ? err.message : String(err)))
      .finally(() => setCarregando(false))
  }
  return (
    <div className="space-y-2">
      <form role="search" aria-label="Analisar empresa" onSubmit={enviar} className="flex gap-2">
        <input type="search" value={texto} onChange={(e) => setTexto(e.target.value)} maxLength={120}
               aria-label="Ticker ou nome da empresa" placeholder="Ex.: ticker ou nome da empresa"
               className="min-w-0 flex-1 rounded-md border px-3 py-2 text-sm" style={caixa} />
        <button type="submit" disabled={carregando} className="rounded-md px-4 py-2 text-sm font-semibold"
                style={{ background: "var(--cor-info)", color: "var(--cartao)" }}>
          {carregando ? "Buscando…" : "Analisar"}
        </button>
      </form>
      {erro && <p role="alert" style={{ color: "var(--cor-negativo)" }}>Não foi possível buscar: {erro}</p>}
    </div>
  )
}

function Escolha({ r, aoAbrir }: { r: BuscaEmpresaB3; aoAbrir: (ticker: string) => void }) {
  return (
    <div className="space-y-2">
      {r.aviso && <p role="status" className="rounded-lg border px-3 py-2 text-sm" style={{ ...borda, color: "var(--cor-alerta)" }}>{r.aviso}</p>}
      {r.candidatos.length > 1 && (
        <>
          {r.legenda && <p className="text-xs" style={suave}>{r.legenda}</p>}
          <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
            {r.candidatos.map((c) => (
              <button key={c.ticker} type="button" onClick={() => aoAbrir(c.ticker)}
                      className="truncate rounded-md border px-3 py-2 text-left text-sm" style={caixa} title={c.rotulo}>
                {c.rotulo}
              </button>
            ))}
          </div>
        </>
      )}
      <DetalhesTecnicos detalhes={r.detalhes} />
    </div>
  )
}

/**
 * Aba 🔍 Análise de Empresa da B3 (etapa 6b): só leitura. O ticker escolhido fica no endereço (`ticker=`), então
 * o card de um setor abre a análise direto. A seção do score e a do relatório do analista carregam à parte; o chat
 * do ativo fecha a análise.
 */
export function AbaEmpresaB3() {
  const { params, mudarParams } = useRota()
  const ticker = (params.get("ticker") ?? "").toUpperCase()
  const [escolha, setEscolha] = useState<BuscaEmpresaB3 | null>(null)
  const abrir = (t: string) => {
    setEscolha(null)
    mudarParams({ ticker: t })
  }
  const aoEscolher = (r: BuscaEmpresaB3 | null) => {
    setEscolha(r)
    // Como no Streamlit: uma busca que pede escolha tira a empresa aberta da tela.
    if (r && r.candidatos.length > 1) mudarParams({ ticker: null })
  }
  const aguardaEscolha = escolha !== null && escolha.candidatos.length > 1
  return (
    <div className="space-y-4 pt-4">
      <Busca inicial={ticker} aoAbrir={abrir} aoEscolher={aoEscolher} />
      {escolha && <Escolha r={escolha} aoAbrir={abrir} />}
      {!ticker && !aguardaEscolha && (
        <p role="note" className="rounded-lg border px-3 py-2 text-sm" style={borda}>🔍 <Negrito texto={MSG_SEM_BUSCA} /></p>
      )}
      {ticker && (
        <CarregaDados buscar={() => buscarEmpresaB3(ticker)} chave={ticker}>
          {(d) => <Analise key={d.ticker} d={d} aoAbrir={abrir} />}
        </CarregaDados>
      )}
    </div>
  )
}
