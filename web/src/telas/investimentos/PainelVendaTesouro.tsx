import { useId, useState } from "react"
import { CartesianGrid, ComposedChart, Legend, Line, LineChart, ReferenceDot, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts"
import { useMenosMovimento } from "@/hooks/useMenosMovimento"
import { GraficoBarras } from "@/kit/GraficoBarras"
import { Secao } from "@/kit/Secao"
import { dataCompleta, mesAno, moeda, moedaCompacta, percentual } from "@/lib/format"
import { corDoTom } from "@/lib/tons"
import type { Tom } from "@/types"
import type { CardVenda, ChipEstado, GraficoTitulo, KpiVenda, PainelVenda, VereditoVenda } from "./tipos"

const suave = { color: "var(--texto-suave)" }
const caixa = { background: "var(--cartao)", borderColor: "var(--borda)" }
const rotuloPequeno = "text-[0.65rem] uppercase tracking-wide"

// Mesmas cores das figuras do Streamlit (design/tesouro_painel.py): servem aos dois temas.
const COR_INVESTIDO = "#8792A6"
const COR_VENDER = "#3B82F6"
const COR_VENCIMENTO = "#0D9488"
const COR_CURVA = "#8792A6"

// Tom de apresentação: levar é o desfecho calmo; vender pede ação.
const TOM_VEREDITO: Record<VereditoVenda, Tom> = { LEVAR: "positivo", VENDER: "alerta", SEM_RESPOSTA: "neutro" }
const TOM_CHIP: Record<ChipEstado["tom"], Tom> = { primario: "positivo", alerta: "alerta", sutil: "neutro", info: "info" }

const misturar = (cor: string, pct: number) => `color-mix(in srgb, ${cor} ${pct}%, transparent)`

function Chips({ chips }: { chips: ChipEstado[] }) {
  return (
    <div data-testid="chips-estado" className="mb-3 flex flex-wrap gap-2">
      {chips.map((c) => {
        const cor = corDoTom(TOM_CHIP[c.tom])
        return (
          <span key={`${c.antes}${c.negrito}`} data-tom={c.tom} className="rounded-full border px-3 py-1 text-xs"
                style={{ borderColor: misturar(cor, 30), background: misturar(cor, 10) }}>
            {c.antes}<b style={{ color: cor }}>{c.negrito}</b>{c.depois}
          </span>
        )
      })}
    </div>
  )
}

function Kpis({ kpis, testid }: { kpis: KpiVenda[]; testid: string }) {
  return (
    <div data-testid={testid} className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
      {kpis.map((k) => (
        <div key={k.rotulo}>
          <div className={rotuloPequeno} style={suave}>{k.rotulo}</div>
          <div className="text-lg font-extrabold" style={{ color: "var(--texto)" }}>{k.valor}</div>
          <div className="text-xs" style={suave}>{k.nota}</div>
        </div>
      ))}
    </div>
  )
}

function Hero({ h }: { h: PainelVenda["hero"] }) {
  const cor = corDoTom(TOM_VEREDITO[h.veredito])
  return (
    <div data-testid="hero-venda" data-veredito={h.veredito} className="rounded-lg border p-5"
         style={{ ...caixa, borderLeft: `4px solid ${cor}`, background: `linear-gradient(90deg, ${misturar(cor, 10)}, var(--cartao) 60%)` }}>
      <div className={`${rotuloPequeno} font-extrabold`} style={{ color: cor }}>{h.pergunta}</div>
      <div className="mt-1 text-2xl font-extrabold" style={{ color: "var(--texto)" }}>{h.manchete}</div>
      <p className="mt-2 max-w-4xl text-sm" style={suave}>{h.frase}</p>
      <div className="mt-4 border-t pt-4" style={{ borderColor: "var(--borda)" }}>
        <Kpis kpis={h.kpis} testid="kpis-venda" />
      </div>
    </div>
  )
}

function Card({ c }: { c: CardVenda }) {
  const cor = corDoTom(TOM_VEREDITO[c.veredito])
  return (
    <article data-testid={`card-venda-${c.titulo}`} data-veredito={c.veredito} className="flex flex-col gap-2 rounded-lg border p-4"
             style={{ ...caixa, borderTop: `2px solid ${cor}` }}>
      <div className="flex items-baseline justify-between gap-2">
        <span className="font-extrabold">{c.titulo}</span>
        <span className="shrink-0 text-xs" style={suave}>{c.vencimento}</span>
      </div>
      <span className="w-fit rounded-full border px-2.5 py-0.5 text-xs font-bold"
            style={{ borderColor: misturar(cor, 38), background: misturar(cor, 13), color: cor }}>
        {c.icone} {c.selo}
      </span>
      <p data-testid="motivo" className="rounded-r-md px-3 py-2 text-sm" style={{ borderLeft: `2px solid ${cor}`, background: misturar(cor, 8) }}>
        {c.motivo}
      </p>
      <div className="mt-auto grid grid-cols-2 gap-2">
        {c.celulas.map((cel) => (
          <div key={cel.rotulo}>
            <div className={rotuloPequeno} style={suave}>{cel.rotulo}</div>
            <div className="text-base font-bold">{cel.valor}</div>
            <div className="text-xs" style={suave}>{cel.nota}</div>
          </div>
        ))}
      </div>
    </article>
  )
}

const tempo = (iso: string) => Date.parse(iso)
const isoDeTempo = (t: number) => new Date(t).toISOString().slice(0, 10)

type Linha = { t: number; mercado?: number; curva?: number; trajetoria?: number }

/** Junta as três séries num eixo de tempo comum: cada ponto leva só as séries que existem naquele dia. */
function linhasDoGrafico(g: GraficoTitulo): Linha[] {
  const porDia = new Map<number, Linha>()
  const pegar = (iso: string) => {
    const t = tempo(iso)
    const atual = porDia.get(t) ?? { t }
    porDia.set(t, atual)
    return atual
  }
  g.mercado.forEach((p) => { pegar(p.data).mercado = p.valor })
  g.curva.forEach((p) => { pegar(p.data).curva = p.valor })
  g.trajetoria.forEach((p) => { pegar(p.data).trajetoria = p.valor })
  if (g.final) pegar(g.final.data)
  return [...porDia.values()].sort((a, b) => a.t - b.t)
}

interface PropsLosango { cx?: number; cy?: number }
function Losango({ cx = 0, cy = 0 }: PropsLosango) {
  return <path d={`M${cx},${cy - 6} L${cx + 6},${cy} L${cx},${cy + 6} L${cx - 6},${cy} Z`} fill={COR_VENCIMENTO} />
}

const nomeSerie: Record<string, string> = {
  mercado: "Valor de mercado", curva: "Pela taxa que você contratou", trajetoria: "Levando até o vencimento",
}

function GraficoDoTitulo({ g }: { g: GraficoTitulo }) {
  const menosMovimento = useMenosMovimento()
  const linhas = linhasDoGrafico(g)
  const animar = !menosMovimento
  const eixoX = (
    <XAxis dataKey="t" type="number" scale="time" domain={["dataMin", "dataMax"]} stroke="var(--texto-suave)"
           tickFormatter={(t: number) => mesAno(isoDeTempo(t))} />
  )
  const rotuloData = (t: unknown) => dataCompleta(isoDeTempo(Number(t)))
  const dica = { background: "var(--cartao)", borderColor: "var(--borda)", color: "var(--texto)" }
  return (
    <div data-testid="grafico-titulo" data-titulo={g.nome}>
      <div className="mb-1 text-sm font-bold">{g.nome}{g.prazo && <span className="font-normal" style={suave}> · {g.prazo}</span>}</div>
      <div className="text-xs" style={suave}>{g.titulo_reais}</div>
      <div role="img" aria-label={`${g.nome}: ${g.titulo_reais}`} style={{ height: 260 }}>
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={linhas} margin={{ top: 12, right: 24, left: 0, bottom: 0 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="var(--borda)" />
            {eixoX}
            <YAxis stroke="var(--texto-suave)" tickFormatter={(v: number) => moedaCompacta(v)} domain={["auto", "auto"]} />
            <Tooltip contentStyle={dica} labelFormatter={rotuloData}
                     formatter={(v, nome) => [moeda(Number(v)), nomeSerie[String(nome)] ?? String(nome)]} />
            <Legend formatter={(nome: string) => nomeSerie[nome] ?? nome} />
            {g.mercado.length > 0 && (
              <Line dataKey="mercado" stroke={COR_VENDER} strokeWidth={1.9} dot={false} connectNulls isAnimationActive={animar} />
            )}
            {g.mercado.length > 0 && g.curva.length > 0 && (
              <Line dataKey="curva" stroke={COR_CURVA} strokeWidth={1.4} strokeDasharray="2 3" dot={false} connectNulls isAnimationActive={animar} />
            )}
            {g.trajetoria.length > 0 && (
              <Line dataKey="trajetoria" stroke={COR_VENCIMENTO} strokeWidth={1.9} strokeDasharray="6 4" dot={false} connectNulls isAnimationActive={animar} />
            )}
            {g.final && (
              // O líquido no vencimento (já sem IR) pode ficar abaixo de todas as
              // linhas brutas: o eixo se estende até ele em vez de descartá-lo.
              <ReferenceDot x={tempo(g.final.data)} y={g.final.valor} shape={<Losango />} ifOverflow="extendDomain"
                            label={{ value: g.final.texto, position: "left", fill: "var(--texto-suave)", fontSize: 11 }} />
            )}
          </ComposedChart>
        </ResponsiveContainer>
      </div>
      {g.final && <p data-testid="final-vencimento" className="sr-only">Líquido no vencimento: {g.final.texto}</p>}
      {g.titulo_oscilacao && (
        <>
          <div className="mt-3 text-xs" style={suave}>{g.titulo_oscilacao}</div>
          <div role="img" aria-label={`${g.nome}: ${g.titulo_oscilacao}`} style={{ height: 150 }}>
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={g.oscilacao.map((p) => ({ t: tempo(p.data), pct: p.pct }))} margin={{ top: 8, right: 24, left: 0, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--borda)" />
                {eixoX}
                <YAxis stroke="var(--texto-suave)" tickFormatter={(v: number) => percentual(v, true)} />
                <ReferenceLine y={0} stroke="var(--texto-suave)" strokeDasharray="2 3" />
                <Tooltip contentStyle={dica} labelFormatter={rotuloData} formatter={(v) => [percentual(Number(v), true), "Marcação"]} />
                <Line dataKey="pct" stroke={COR_VENDER} strokeWidth={1.6} dot={false} isAnimationActive={animar} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </>
      )}
    </div>
  )
}

function Graficos({ g }: { g: NonNullable<PainelVenda["graficos"]> }) {
  const [escolha, setEscolha] = useState(g.destaque)
  const idSelect = useId()
  const item = g.itens[escolha] ?? g.itens[0]
  if (!item) return null
  return (
    <Secao titulo={g.titulo} subtitulo={g.nota}>
      <p data-testid="frase-destaque" className="mb-2 text-sm" style={suave}>{g.frase_destaque}</p>
      <label htmlFor={idSelect} className="mb-1 block text-xs" style={suave}>{g.pergunta}</label>
      <select id={idSelect} value={escolha} onChange={(e) => setEscolha(Number(e.target.value))}
              className="mb-3 w-full max-w-md rounded-md border px-2 py-1.5 text-sm"
              style={{ ...caixa, color: "var(--texto)" }}>
        {g.itens.map((it, i) => <option key={it.rotulo} value={i}>{it.rotulo}</option>)}
      </select>
      <GraficoDoTitulo key={item.rotulo} g={item} />
    </Secao>
  )
}

/** Painel "levar até o vencimento × vender antes" (`design/tesouro_painel.py`), desenhado a partir do payload pronto. */
export function PainelVendaTesouro({ p }: { p: PainelVenda }) {
  return (
    <div data-testid="painel-venda">
      <Secao titulo={`🏦 ${p.titulo}`} subtitulo={p.subtitulo}>
        <Chips chips={p.chips} />
        <Hero h={p.hero} />
      </Secao>
      <Secao titulo={p.titulo_cards}>
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3">
          {p.cards.map((c) => <Card key={`${c.titulo}-${c.vencimento}`} c={c} />)}
        </div>
        {p.barras.length > 0 && (
          <div className="mt-4">
            <GraficoBarras rotulo="Investido, líquido se vender hoje e líquido no vencimento, por título" horizontal
                           dados={p.barras.map((b) => ({ nome: b.nome, investido: b.investido, liquido_hoje: b.liquido_hoje, liquido_vencimento: b.liquido_vencimento }))}
                           categoria="nome" altura={Math.max(240, 62 * p.barras.length + 90)}
                           series={[{ chave: "investido", nome: "Investido", cor: COR_INVESTIDO },
                                    { chave: "liquido_hoje", nome: "Líquido se vender hoje", cor: COR_VENDER },
                                    { chave: "liquido_vencimento", nome: "Líquido no vencimento", cor: COR_VENCIMENTO }]} />
          </div>
        )}
      </Secao>
      {p.graficos && p.graficos.itens.length > 0 && <Graficos g={p.graficos} />}
    </div>
  )
}
