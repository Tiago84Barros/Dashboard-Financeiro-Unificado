import {
  Area, Bar, BarChart, CartesianGrid, Cell, ComposedChart, Line, Pie, PieChart,
  ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts"
import { useMenosMovimento } from "@/hooks/useMenosMovimento"
import { decimal, moeda, moedaCompacta, percentual, valido } from "@/lib/format"
import { corCategoria, corDoTom } from "@/lib/tons"
import type { RaioX as RaioXDados, Tom } from "@/types"
import { Cartao } from "@/kit/Cartao"
import { Secao } from "@/kit/Secao"
import { TooltipMoeda } from "@/kit/TooltipMoeda"
import { rotuloPercentual } from "@/kit/rotuloPizza"

const CURSOR = { fill: "var(--borda)", fillOpacity: 0.4 }
const MAX_ROTULO = 14

// Rótulo longo não pode empurrar o gráfico: o eixo mostra o começo, a tabela de apoio traz o nome inteiro.
const abreviar = (t: string) => (t.length > MAX_ROTULO ? `${t.slice(0, MAX_ROTULO - 1)}…` : t)

function Metrica({ id, titulo, valor, detalhe, tom }: { id: string; titulo: string; valor: string; detalhe: string; tom: Tom | null }) {
  return (
    <Cartao>
      <div data-testid={`metrica-${id}`} className="min-w-0">
        <div className="text-xs uppercase tracking-wide" style={{ color: "var(--texto-suave)" }}>{titulo}</div>
        <div className="mt-1 truncate text-xl font-bold" style={{ color: tom ? corDoTom(tom) : "var(--texto-suave)" }}>{valor}</div>
        <div className="mt-1 break-words text-xs" style={{ color: "var(--texto-suave)" }}>{detalhe}</div>
      </div>
    </Cartao>
  )
}

function Bolinha({ cor }: { cor: string }) {
  return <span aria-hidden className="inline-block size-2.5 shrink-0 rounded-full" style={{ background: cor }} />
}

export function RaioX({ dados }: { dados: RaioXDados }) {
  const semAnimacao = useMenosMovimento()
  if (dados.top_posicoes.length === 0) return null
  const m = dados.metricas
  const brExt = [
    { nome: "Brasil", valor: dados.br_ext.brasil, cor: "var(--cor-positivo)" },
    { nome: "Exterior", valor: dados.br_ext.exterior, cor: "var(--cor-info)" },
  ]
  // A cor vem do tema (--cat-N), não do hexadecimal da API: assim o gráfico acompanha claro e escuro.
  const corDaClasse = (nome: string, i: number) => {
    const idx = dados.classes.findIndex((c) => c.nome === nome)
    return corCategoria(idx >= 0 ? idx : i)
  }
  const classes = dados.classes.map((c, i) => ({ ...c, cor: corCategoria(i) }))   // a lista mostra todas
  const fatias = classes.filter((c) => valido(c.valor) && c.valor > 0)             // fatia negativa ou zerada não cabe numa rosca
  const foraDaRosca = classes.length - fatias.length
  const topo = dados.top_posicoes.map((p, i) => ({ ...p, cor: corDaClasse(p.classe, i) })).reverse()   // maior no alto
  const mostraCusto = dados.evolucao.some((p) => valido(p.investido) && p.investido > 0)
  const evolucao = dados.evolucao.map((p) => ({ ...p, rotulo: p.rotulo ?? "N/D" }))
  const umPonto = evolucao.length === 1
  return (
    <Secao titulo="Raio X do portfólio investido"
           subtitulo="Alocação, diversificação, concentração e evolução do patrimônio — apurados sobre o que você tem de fato em carteira.">
      <div className="grid gap-4" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))" }}>
        <Metrica id="rentabilidade" titulo="Rentabilidade" valor={percentual(m.rentabilidade, true)}
                 detalhe="Sobre o custo consolidado" tom={!valido(m.rentabilidade) ? null : m.rentabilidade >= 0 ? "positivo" : "negativo"} />
        <Metrica id="exterior" titulo="Exterior" valor={percentual(m.pct_exterior)}
                 detalhe={`${moeda(m.valor_exterior)} em ativos globais`} tom="info" />
        <Metrica id="n-efetivo" titulo="N efetivo" valor={decimal(m.n_efetivo)}
                 detalhe="Ativos equivalentes por diversificação" tom={!valido(m.n_efetivo) ? null : m.n_efetivo < 10 ? "alerta" : "positivo"} />
        <Metrica id="top5" titulo="Top 5" valor={percentual(m.top5_pct)}
                 detalhe={m.maior_posicao ? `Maior posição: ${m.maior_posicao.rotulo} (${percentual(m.maior_posicao.pct)})` : "Maior posição indisponível"}
                 tom={!valido(m.top5_pct) ? null : m.top5_pct > 50 ? "negativo" : "positivo"} />
      </div>

      <div className="mt-4 grid gap-4 md:grid-cols-2">
        <Cartao titulo="Alocação por classe">
          {classes.length === 0 ? (
            <p className="text-sm">Sem classes de ativos para mostrar.</p>
          ) : (
            <>
              <div className="flex flex-wrap items-center gap-4">
              {fatias.length > 0 && (
              <div style={{ height: 240, flex: "1 1 200px", minWidth: 180 }} role="img" aria-label="Rosca da alocação da carteira por classe de ativo">
                <ResponsiveContainer>
                  <PieChart>
                    <Pie data={fatias} dataKey="valor" nameKey="nome" innerRadius="58%" outerRadius="90%"
                         paddingAngle={fatias.length > 1 ? 2 : 0} stroke="var(--cartao)"
                         isAnimationActive={!semAnimacao} animationDuration={800}
                         label={rotuloPercentual("pct")} labelLine={false}>
                      {fatias.map((c) => <Cell key={c.nome} fill={c.cor} />)}
                    </Pie>
                    <Tooltip content={<TooltipMoeda />} />
                  </PieChart>
                </ResponsiveContainer>
              </div>
              )}
              <div style={{ flex: "1 1 200px", minWidth: 180 }}>
              <ul>
                {classes.map((c) => (
                  <li key={c.nome} data-testid={`classe-${c.nome}`}
                      className="flex justify-between gap-2 border-b py-1 text-sm" style={{ borderColor: "var(--borda)" }}>
                    <span className="flex min-w-0 items-center gap-2" style={{ color: "var(--texto-suave)" }}>
                      <Bolinha cor={c.cor} />
                      <span className="truncate" title={c.nome}>{c.nome}</span>
                    </span>
                    <span className="shrink-0 font-semibold">{moeda(c.valor)} <span className="text-xs" style={{ color: "var(--texto-suave)" }}>{percentual(c.pct)}</span></span>
                  </li>
                ))}
              </ul>
              {foraDaRosca > 0 && (
                <p className="mt-1 text-xs" data-testid="nota-rosca" style={{ color: "var(--texto-suave)" }}>
                  {foraDaRosca === 1
                    ? "1 classe com saldo negativo ou zero não aparece na rosca."
                    : `${foraDaRosca} classes com saldo negativo ou zero não aparecem na rosca.`}
                </p>
              )}
              </div>
              </div>
            </>
          )}
        </Cartao>
        <Cartao titulo="Brasil vs Exterior">
          <div style={{ width: "100%", height: 240 }} role="img" aria-label="Barras do valor investido no Brasil e no exterior">
            <ResponsiveContainer>
              <BarChart data={brExt} margin={{ top: 20, right: 8, bottom: 0, left: 0 }}>
                <CartesianGrid stroke="var(--borda)" vertical={false} />
                <XAxis dataKey="nome" stroke="var(--texto-suave)" fontSize={12} />
                <YAxis stroke="var(--texto-suave)" fontSize={12} tickFormatter={moedaCompacta} width={70} />
                <Tooltip content={<TooltipMoeda />} cursor={CURSOR} />
                <Bar dataKey="valor" name="Valor" radius={[6, 6, 0, 0]} isAnimationActive={!semAnimacao} animationDuration={700}>
                  {brExt.map((b) => <Cell key={b.nome} fill={b.cor} />)}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
          <ul className="mt-2">
            {brExt.map((b) => (
              <li key={b.nome} data-testid={`brext-${b.nome}`}
                  className="flex justify-between gap-2 border-b py-1 text-sm" style={{ borderColor: "var(--borda)" }}>
                <span className="flex items-center gap-2" style={{ color: "var(--texto-suave)" }}><Bolinha cor={b.cor} />{b.nome}</span>
                <span className="font-semibold">{moeda(b.valor)}</span>
              </li>
            ))}
          </ul>
        </Cartao>
      </div>

      <div className="mt-4 grid gap-4 md:grid-cols-2">
        <Cartao titulo="Maiores posições">
          <div style={{ width: "100%", height: Math.max(160, 44 * topo.length + 40) }} role="img"
               aria-label="Barras horizontais das maiores posições da carteira">
            <ResponsiveContainer>
              <BarChart data={topo} layout="vertical" margin={{ top: 0, right: 24, bottom: 0, left: 0 }}>
                <CartesianGrid stroke="var(--borda)" horizontal={false} />
                <XAxis type="number" stroke="var(--texto-suave)" fontSize={12} tickFormatter={moedaCompacta} />
                <YAxis type="category" dataKey="rotulo" stroke="var(--texto-suave)" fontSize={12} width={110}
                       tickFormatter={abreviar} />
                <Tooltip content={<TooltipMoeda />} cursor={CURSOR} />
                <Bar dataKey="valor" name="Valor de mercado" radius={[0, 6, 6, 0]} isAnimationActive={!semAnimacao} animationDuration={700}>
                  {topo.map((p) => <Cell key={p.ticker} fill={p.cor} />)}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
          <table className="sr-only" data-testid="tabela-posicoes">
            <caption>Maiores posições da carteira</caption>
            <thead><tr><th>Posição</th><th>Classe</th><th>Valor de mercado</th><th>Peso</th></tr></thead>
            <tbody>
              {dados.top_posicoes.map((p) => (
                <tr key={p.ticker}><td>{p.rotulo}</td><td>{p.classe}</td><td>{moeda(p.valor)}</td><td>{percentual(p.pct)}</td></tr>
              ))}
            </tbody>
          </table>
        </Cartao>
        <Cartao titulo="Evolução dos investimentos">
          {evolucao.length === 0 ? (
            <p className="text-sm">A evolução dos investimentos ainda não está disponível.</p>
          ) : (
            <>
              <div style={{ width: "100%", height: 320 }} role="img"
                   aria-label={`Evolução do valor de mercado da carteira${mostraCusto ? " e do custo histórico" : ""}`}>
                <ResponsiveContainer>
                  <ComposedChart data={evolucao} margin={{ top: 10, right: 8, bottom: 0, left: 0 }}>
                    <CartesianGrid stroke="var(--borda)" vertical={false} />
                    <XAxis dataKey="rotulo" stroke="var(--texto-suave)" fontSize={12} />
                    <YAxis stroke="var(--texto-suave)" fontSize={12} tickFormatter={moedaCompacta} width={70} />
                    <Tooltip content={<TooltipMoeda />} />
                    <Area dataKey="mercado" name="Valor de mercado" type="monotone" stroke="var(--cor-positivo)"
                          fill="var(--cor-positivo)" fillOpacity={0.12} strokeWidth={3}
                          dot={umPonto ? { r: 4, fill: "var(--cor-positivo)" } : false}
                          isAnimationActive={!semAnimacao} animationDuration={900} />
                    {mostraCusto && (
                      <Line dataKey="investido" name="Custo histórico" type="monotone" stroke="var(--cor-invest)"
                            strokeWidth={2} strokeDasharray="4 4" dot={{ r: 3 }}
                            isAnimationActive={!semAnimacao} animationDuration={900} />
                    )}
                  </ComposedChart>
                </ResponsiveContainer>
              </div>
              <table className="sr-only" data-testid="tabela-evolucao">
                <caption>Evolução dos investimentos</caption>
                <thead><tr><th>Período</th><th>Valor de mercado</th>{mostraCusto && <th>Custo histórico</th>}</tr></thead>
                <tbody>
                  {evolucao.map((p, i) => (
                    <tr key={`${p.rotulo}-${i}`}><td>{p.rotulo}</td><td>{moeda(p.mercado)}</td>{mostraCusto && <td>{moeda(p.investido)}</td>}</tr>
                  ))}
                </tbody>
              </table>
            </>
          )}
        </Cartao>
      </div>
    </Secao>
  )
}
