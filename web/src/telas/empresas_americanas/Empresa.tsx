import { useState } from "react"
import type { FormEvent } from "react"
import { Avisos } from "@/kit/Avisos"
import { CarregaDados } from "@/kit/CarregaDados"
import { Chat } from "@/kit/Chat"
import { GraficoBarras } from "@/kit/GraficoBarras"
import { GraficoLinha } from "@/kit/GraficoLinha"
import { GraficoRadar } from "@/kit/GraficoRadar"
import { KpiCard } from "@/kit/KpiCard"
import { Secao } from "@/kit/Secao"
import { useRota } from "@/lib/rota"
import { corDoTom } from "@/lib/tons"
import { DetalhesTecnicos } from "@/kit/DetalhesTecnicos"
import { DossieEmpresaEua } from "./Dossie"
import { SecaoRelatorioAnalista } from "@/kit/RelatorioAnalista"
import {
  buscarCandidatos, buscarChatAtivoEua, buscarEmpresa, buscarRelatorioEua, enviarChatAtivoEua, limparChatAtivoEua,
} from "./api"
import type { AnaliseEmpresa, BuscaEmpresa, CardAnalise, SerieAnual } from "./tipos"

const suave = { color: "var(--texto-suave)" }
const borda = { borderColor: "var(--borda)" }
const caixa = { ...borda, background: "var(--cartao)" }

/** Mesmo texto do core (`MSG_SEM_BUSCA`): a tela sem ticker escolhido. */
export const MSG_SEM_BUSCA = "Digite um ticker ou o nome da empresa e clique em **Analisar**."

// Formatação só de exibição: os números chegam prontos da API; aqui só o eixo e a dica dos gráficos.
const nf = (casas: number) => new Intl.NumberFormat("pt-BR", { minimumFractionDigits: casas, maximumFractionDigits: casas })
const compacto = new Intl.NumberFormat("pt-BR", { notation: "compact", maximumFractionDigits: 1 })
const usd = (v: number | null) => (v === null || !Number.isFinite(v) ? "—" : `US$ ${nf(2).format(v)}`)
const usdCompacto = (v: number | null) => (v === null || !Number.isFinite(v) ? "—" : `US$ ${compacto.format(v)}`)
const pct = (v: number | null) => (v === null || !Number.isFinite(v) ? "—" : `${nf(2).format(v)}%`)
const pctEixo = (v: number) => `${nf(0).format(v)}%`

// Mesmas cores do Streamlit: positivo, info, alerta, negativo, nessa ordem.
const CORES = ["var(--cor-positivo)", "var(--cor-info)", "var(--cor-alerta)", "var(--cor-negativo)"]
const CORES_FLUXO = ["var(--cor-positivo)", "var(--cor-negativo)", "var(--cor-info)"]
const CORES_CAPITAL = ["var(--cor-positivo)", "var(--cor-alerta)", "var(--cor-negativo)"]

/** Texto com `**negrito**` (markdown do Streamlit), sem HTML cru. */
function Negrito({ texto }: { texto: string }) {
  return <>{texto.split("**").map((parte, i) => (i % 2 === 1 ? <strong key={i}>{parte}</strong> : parte))}</>
}

function Cards({ id, cards, colunas = 4 }: { id: string; cards: CardAnalise[]; colunas?: 3 | 4 }) {
  const grade = colunas === 3 ? "sm:grid-cols-2 lg:grid-cols-3" : "sm:grid-cols-2 lg:grid-cols-4"
  return (
    <div className={`grid gap-3 ${grade}`}>
      {cards.map((c, i) => (
        <KpiCard key={c.rotulo} id={`${id}-${i}`} titulo={c.rotulo} valor={c.valor} detalhe={c.legenda} tom={c.tom} />
      ))}
    </div>
  )
}

/** Seletor de indicadores (o multiselect do Streamlit) em botões liga/desliga. */
function SerieComSeletor({ rotulo, serie, tipo, formatar, formatarEixo }: {
  rotulo: string; serie: SerieAnual; tipo: "linha" | "barras"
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
          const ativo = ligadas.includes(o.chave)
          return (
            <button key={o.chave} type="button" aria-pressed={ativo} onClick={() => alternar(o.chave)}
                    className="rounded-full border px-3 py-1 text-xs"
                    style={ativo ? { ...borda, background: "color-mix(in srgb, var(--cor-info) 22%, var(--cartao))" } : caixa}>
              {o.rotulo}
            </button>
          )
        })}
      </div>
      {series.length > 0 && (tipo === "linha"
        ? <GraficoLinha rotulo={rotulo} dados={serie.linhas} categoria="ano" series={series}
                        formatar={formatar} formatarEixo={formatarEixo} altura={340} />
        : <GraficoBarras rotulo={rotulo} dados={serie.linhas} categoria="ano" series={series}
                         formatar={formatar} formatarEixo={formatarEixo} />)}
    </div>
  )
}

/** Série sem seletor no Streamlit (fluxo de caixa, capital): todas as colunas, barras agrupadas. */
function SerieFixa({ rotulo, serie, cores }: { rotulo: string; serie: SerieAnual; cores: string[] }) {
  const series = serie.opcoes.map((o, i) => ({ chave: o.chave, nome: o.rotulo, cor: cores[i % cores.length] }))
  return <GraficoBarras rotulo={rotulo} dados={serie.linhas} categoria="ano" series={series}
                        formatar={usdCompacto} formatarEixo={usdCompacto} />
}

function Logo({ symbol, logo }: { symbol: string; logo?: string }) {
  return (
    <span className="relative inline-flex h-16 w-16 shrink-0 items-center justify-center overflow-hidden rounded-xl text-2xl font-bold"
          style={{ background: "color-mix(in srgb, #5B8DEF 25%, var(--cartao))" }}>
      {symbol.slice(0, 1)}
      {logo && (
        <img src={logo} alt="" loading="lazy" className="absolute inset-0 h-full w-full bg-white object-contain"
             onError={(e) => { e.currentTarget.style.display = "none" }} />
      )}
    </span>
  )
}

function Preco({ d }: { d: AnaliseEmpresa }) {
  const periodos = d.periodos ?? []
  const [periodo, setPeriodo] = useState(d.periodo_padrao ?? "Máx")
  const precos = d.precos ?? []
  if (precos.length === 0) return null
  const inicio = periodos.find((p) => p.rotulo === periodo)?.inicio ?? null
  const dados = inicio ? precos.filter((p) => p.data >= inicio) : precos
  return (
    <div className="space-y-3">
      <div role="radiogroup" aria-label="Período" className="flex flex-wrap gap-2">
        {periodos.map((p) => (
          <button key={p.rotulo} type="button" role="radio" aria-checked={p.rotulo === periodo}
                  onClick={() => setPeriodo(p.rotulo)} className="rounded-full border px-3 py-1 text-xs"
                  style={p.rotulo === periodo ? { ...borda, background: "color-mix(in srgb, var(--cor-info) 22%, var(--cartao))" } : caixa}>
            {p.rotulo}
          </button>
        ))}
      </div>
      <GraficoLinha rotulo={`Preço da ação ${d.symbol} (US$)`} dados={dados} categoria="data"
                    series={[{ chave: "preco", nome: "Preço (US$)", cor: "var(--cor-info)" }]}
                    formatar={usd} formatarEixo={usdCompacto} altura={280} />
    </div>
  )
}

function Score({ d }: { d: AnaliseEmpresa }) {
  const s = d.score
  if (!s) return null
  return (
    <div className="space-y-3">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {s.principais.map((c, i) => (
          <div key={c.rotulo} className="space-y-2">
            <KpiCard id={`score-${i}`} titulo={c.rotulo} valor={c.valor} detalhe="" tom="texto" />
            {i === 0 && (
              <span data-testid="selo-score" className="inline-block rounded-full border px-3 py-1 text-xs font-semibold"
                    style={{ borderColor: corDoTom(s.selo.tom), color: corDoTom(s.selo.tom) }}>
                {s.selo.rotulo}
              </span>
            )}
          </div>
        ))}
      </div>
      <p className="text-xs" style={suave}>{d.aviso_escala}</p>
      <div className="grid gap-3 sm:grid-cols-3">
        {s.acionista.map((c, i) => (
          <KpiCard key={c.rotulo} id={`acionista-${i}`} titulo={c.rotulo} valor={c.valor} detalhe="" tom="texto" />
        ))}
      </div>
      {s.diluicao && <p className="text-sm" style={{ color: "var(--cor-alerta)" }}>{s.diluicao}</p>}
      <GraficoRadar rotulo={`Notas por critério de ${d.symbol}`} eixos={s.radar} maximo={100} altura={360} />
    </div>
  )
}

function Analise({ d }: { d: AnaliseEmpresa }) {
  if (d.vazio) {
    return (
      <div className="space-y-3">
        <p role="status" className="rounded-lg border px-3 py-2 text-sm" style={borda}>{d.vazio}</p>
        {d.avisos.map((a) => <p key={a} className="text-xs" style={suave}>{a}</p>)}
        <DetalhesTecnicos detalhes={d.detalhes} />
      </div>
    )
  }
  const retornos = [...(d.retornos ?? [])].reverse()
  return (
    <div className="space-y-2">
      <header className="flex flex-wrap items-center gap-4">
        <Logo symbol={d.symbol} logo={d.logo} />
        <div className="min-w-0 flex-1">
          <h3 className="text-2xl font-extrabold">{d.symbol} — {d.nome}</h3>
          <p className="text-xs" style={suave}>{d.setor || "—"} · {d.industria || "—"}</p>
        </div>
        <div className="text-right">
          <div data-testid="preco-atual" className="text-2xl font-extrabold" style={{ color: "var(--cor-positivo)" }}>{d.preco_texto}</div>
          <div className="text-xs" style={suave}>Última cotação disponível</div>
        </div>
      </header>
      <Avisos avisos={d.avisos} />

      <Secao titulo="📉 Preço da Ação"><Preco d={d} /></Secao>

      {retornos.length > 0 && (
        <Secao titulo="📊 Retorno Anual do Preço">
          <GraficoBarras rotulo="Retorno anual do preço (%)" dados={retornos} categoria="ano" horizontal empilhado sinal
                         series={[{ chave: "alta", nome: "Alta", cor: "var(--cor-positivo)" },
                                  { chave: "queda", nome: "Queda", cor: "var(--cor-negativo)" }]}
                         formatar={pct} formatarEixo={pctEixo} altura={Math.max(250, retornos.length * 28)} />
        </Secao>
      )}

      <Secao titulo="📈 Crescimento Médio Anual (CAGR)"><Cards id="cagr" cards={d.cagr ?? []} /></Secao>
      <Secao titulo="📋 Último Exercício Disponível"><Cards id="ultimo" cards={d.ultimo ?? []} /></Secao>

      {d.demonstracoes && (
        <Secao titulo="📊 Demonstrações Financeiras — Histórico">
          <SerieComSeletor rotulo="Demonstrações financeiras (US$)" serie={d.demonstracoes} tipo="linha"
                           formatar={usdCompacto} formatarEixo={usdCompacto} />
        </Secao>
      )}

      {(d.dividendos ?? []).length > 0 && (
        <Secao titulo="💰 Dividendos por ação">
          <GraficoBarras rotulo="Dividendos por ação (US$/ação, soma anual)" dados={d.dividendos ?? []} categoria="ano"
                         series={[{ chave: "valor", nome: "US$/ação", cor: "var(--cor-alerta)" }]}
                         formatar={usd} formatarEixo={usd} altura={240} />
        </Secao>
      )}

      {d.multiplos && (
        <Secao titulo="📊 Gráfico de Múltiplos — Histórico">
          <SerieComSeletor rotulo="Múltiplos históricos (%)" serie={d.multiplos} tipo="barras"
                           formatar={pct} formatarEixo={pctEixo} />
        </Secao>
      )}

      <Secao titulo="💰 Fluxo de Caixa">
        <div className="space-y-3">
          <Cards id="caixa" cards={d.caixa ?? []} colunas={3} />
          {d.fluxo && <SerieFixa rotulo="Fluxo de caixa (US$)" serie={d.fluxo} cores={CORES_FLUXO} />}
        </div>
      </Secao>

      <Secao titulo="🏛️ Estrutura de Capital e Dívida">
        <div className="space-y-3">
          <Cards id="capital" cards={d.capital ?? []} colunas={3} />
          {d.capital_grafico && <SerieFixa rotulo="Caixa e dívida (US$)" serie={d.capital_grafico} cores={CORES_CAPITAL} />}
        </div>
      </Secao>

      <Secao titulo="📐 Rentabilidade"><Cards id="rentabilidade" cards={d.rentabilidade ?? []} colunas={3} /></Secao>
      <Secao titulo="💹 Valuation"><Cards id="valuation" cards={d.valuation ?? []} /></Secao>
      <Secao titulo="🏗️ Estrutura de Capital"><Cards id="estrutura" cards={d.estrutura ?? []} colunas={3} /></Secao>
      <Secao titulo="🏆 Score e critérios de avaliação">
        <Score d={d} />
        <div className="mt-4"><DossieEmpresaEua symbol={d.symbol} /></div>
      </Secao>

      <SecaoRelatorioAnalista buscar={() => buscarRelatorioEua(d.symbol)} chave={`relatorio-us-${d.symbol}`} />

      <ChatAtivo symbol={d.symbol} />

      <DetalhesTecnicos detalhes={d.detalhes} />
    </div>
  )
}

/** O chat do ativo fecha a análise, como no Streamlit; uma conversa por empresa. */
function ChatAtivo({ symbol }: { symbol: string }) {
  return (
    <CarregaDados discreto buscar={() => buscarChatAtivoEua(symbol)} chave={`chat-ativo-us-${symbol}`}>
      {(info) => (
        <Chat
          info={info}
          rotulo={`Chat sobre ${symbol}`}
          enviar={(pergunta) => enviarChatAtivoEua(symbol, pergunta)}
          limpar={() => limparChatAtivoEua(symbol)}
        />
      )}
    </CarregaDados>
  )
}

/** Busca do botão Analisar: um candidato abre direto, vários viram escolha, nenhum vira aviso. */
function Busca({ inicial, aoAbrir, aoEscolher }: {
  inicial: string; aoAbrir: (ticker: string) => void; aoEscolher: (r: BuscaEmpresa | null) => void
}) {
  const [texto, setTexto] = useState(inicial)
  const [carregando, setCarregando] = useState(false)
  const [erro, setErro] = useState<string | null>(null)
  const enviar = (e: FormEvent) => {
    e.preventDefault()
    if (!texto.trim()) return
    setCarregando(true)
    setErro(null)
    buscarCandidatos(texto.trim())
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

function Escolha({ r, aoAbrir }: { r: BuscaEmpresa; aoAbrir: (ticker: string) => void }) {
  const texto = r.vazio ?? r.aviso
  return (
    <div className="space-y-2">
      {texto && <p role="status" className="rounded-lg border px-3 py-2 text-sm" style={{ ...borda, color: "var(--cor-alerta)" }}>{texto}</p>}
      {r.candidatos.length > 1 && (
        <>
          <p className="text-xs" style={suave}>{r.candidatos.length} empresas encontradas — escolha uma:</p>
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
 * Aba 🔍 Análise de Empresa (etapa 5b): só leitura. O ticker escolhido fica no endereço (`ticker=`), então o
 * card de um setor e a busca exata da outra aba abrem a análise direto. O dossiê abre sob o score, por rota
 * própria; o relatório do analista também carrega à parte.
 */
export function AbaEmpresa() {
  const { params, mudarParams } = useRota()
  const ticker = (params.get("ticker") ?? "").toUpperCase()
  const [escolha, setEscolha] = useState<BuscaEmpresa | null>(null)
  const abrir = (t: string) => {
    setEscolha(null)
    mudarParams({ ticker: t })
  }
  const aoEscolher = (r: BuscaEmpresa | null) => {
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
        <CarregaDados buscar={() => buscarEmpresa(ticker)} chave={ticker}>
          {(d) => <Analise key={d.symbol} d={d} />}
        </CarregaDados>
      )}
    </div>
  )
}
