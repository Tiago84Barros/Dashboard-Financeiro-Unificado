import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts"
import { Avisos } from "@/kit/Avisos"
import { CarregaDados } from "@/kit/CarregaDados"
import { TextoSimples } from "@/kit/TextoSimples"
import { casasFixas, dataCompleta, mesAno } from "@/lib/format"
import { DetalhesTecnicos } from "@/kit/DetalhesTecnicos"
import { buscarRetrospectivaFii, buscarValidacaoFii } from "./api"
import { CardsFii } from "./CardsFii"
import type { MemoriaCarteiraFii } from "./memoriaCarteira"
import type { DetalheRetro, RetrospectivaFii, ValidacaoFii } from "./tipos"

// Aba 📈 Retrospectiva (etapa 7d). Só leitura: a validação point-in-time vem pronta do core
// (`core.fii_retrospectiva`), como na aba do Streamlit; a retrospectiva buy-and-hold usa a
// seleção da última montagem da aba 💼 Carteira-modelo (modo "Carteira-modelo"), que a
// web devolve à API em vez de guardá-la no servidor.

const suave = { color: "var(--texto-suave)" }
const QUATRO = "sm:grid-cols-2 lg:grid-cols-4"
const COR_CARTEIRA = "#00C896"
const COR_BENCH = "#5B8DEF"

const textos = (ds: (DetalheRetro | null | undefined)[]) => ds.flatMap((d) => (d ? [d.texto] : []))

function Caixa({ cor, papel, children }: { cor: string; papel?: "alert" | "status"; children: string }) {
  return (
    <div role={papel} className="rounded-md border px-3 py-2" style={{ borderColor: cor, color: cor }}>
      <TextoSimples texto={children} />
    </div>
  )
}

function Validacao({ v }: { v: ValidacaoFii }) {
  const l = v.liquido
  return (
    <div className="space-y-4">
      <h3 className="text-lg font-semibold">{v.titulo}</h3>
      <CardsFii id="validacao" cards={v.cards} colunas={QUATRO} />
      <DetalhesTecnicos detalhes={textos([v.saida_de_campo])} />

      {l && (l.pre_liquido ? <DetalhesTecnicos detalhes={textos([l.pre_liquido])} /> : (
        <section aria-label={l.titulo ?? undefined} className="space-y-2">
          <h4 className="font-semibold">{l.titulo}</h4>
          <CardsFii id="liquido" cards={l.cards} colunas={QUATRO} />
          {l.legenda && <p className="text-xs" style={suave}>{l.legenda}</p>}
          <DetalhesTecnicos detalhes={textos([l.premissas])} />
        </section>
      ))}

      {v.coortes.map((b) => (
        <section key={b.cabecalho} aria-label={b.cabecalho} className="space-y-2">
          <h4 className="font-semibold">{b.cabecalho}</h4>
          {b.coortes.map((c) => c.cards.length ? (
            <CardsFii key={c.titulo} id={`coorte-${c.titulo}`} cards={c.cards} colunas={QUATRO} />
          ) : (
            <p key={c.titulo} className="text-xs" style={suave}><strong>{c.titulo}</strong> — {c.vazio}</p>
          ))}
          <DetalhesTecnicos detalhes={textos([b.detalhe, b.sensibilidade])} />
        </section>
      ))}

      {v.bloqueada ? (
        <>
          {v.bloqueada_texto && <Caixa cor="var(--borda)" papel="status">{v.bloqueada_texto}</Caixa>}
          <DetalhesTecnicos detalhes={textos([v.bloqueios])} />
        </>
      ) : (
        <>
          {v.gates_atendidos && <Caixa cor="var(--cor-positivo)" papel="status">{v.gates_atendidos}</Caixa>}
          {v.alerta && (
            <Caixa cor={v.alerta.tipo === "error" ? "var(--cor-negativo)" : "var(--cor-alerta)"} papel="alert">
              {v.alerta.texto}
            </Caixa>
          )}
        </>
      )}
    </div>
  )
}

/** Índice base 100 da carteira e do IFIX; os valores chegam prontos, aqui só o desenho. */
function Grafico({ r }: { r: RetrospectivaFii }) {
  const temBench = r.serie.some((p) => p.bench != null)
  const dados = r.serie.map((p) => ({ data: p.data, Carteira: p.carteira, [r.bench_nome]: p.bench }))
  return (
    <div role="img" aria-label={`${r.titulo}: carteira e ${r.bench_nome}, base 100`} style={{ height: 320 }}>
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={dados} margin={{ top: 8, right: 16, left: 0, bottom: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="var(--borda)" />
          <XAxis dataKey="data" stroke="var(--texto-suave)" tickFormatter={(d: string) => mesAno(d)} minTickGap={24} />
          <YAxis stroke="var(--texto-suave)" domain={["auto", "auto"]} tickFormatter={(v: number) => casasFixas(v, 0)} />
          <Tooltip labelFormatter={(d) => dataCompleta(String(d))}
                   formatter={(v) => casasFixas(typeof v === "number" ? v : null, 1)}
                   contentStyle={{ background: "var(--cartao)", borderColor: "var(--borda)", color: "var(--texto)" }} />
          <Legend />
          <Line type="monotone" dataKey="Carteira" stroke={COR_CARTEIRA} strokeWidth={2} dot={false} isAnimationActive={false} />
          {temBench && (
            <Line type="monotone" dataKey={r.bench_nome} stroke={COR_BENCH} strokeWidth={2} dot={false}
                  connectNulls isAnimationActive={false} />
          )}
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}

function Retro({ r }: { r: RetrospectivaFii }) {
  return (
    <div className="space-y-3">
      <p className="text-xs" style={suave}>{r.legenda}</p>
      {r.sem_serie ? (
        <>
          <Caixa cor="var(--cor-info)" papel="status">{r.sem_serie}</Caixa>
          <Avisos avisos={r.avisos} />
        </>
      ) : (
        <>
          <CardsFii id="retrospectiva" cards={r.kpis} colunas={QUATRO} />
          <Grafico r={r} />
          {r.legenda_grafico && <p className="text-xs" style={suave}>{r.legenda_grafico}</p>}
        </>
      )}
      <DetalhesTecnicos detalhes={textos(r.detalhes)} />
    </div>
  )
}

/** Aba 📈 Retrospectiva: validação PIT da metodologia e retrospectiva da seleção montada. */
export function AbaRetrospectivaFii({ mem }: { mem: MemoriaCarteiraFii }) {
  const exec = mem.estudo.execucao
  const pesos = exec.tipo === "pronto" ? exec.m.resultado?.pesos : null
  const selecao = pesos ? Object.entries(pesos).map(([ticker, peso]) => ({ ticker, peso })) : null
  const chave = selecao ? JSON.stringify(selecao) : ""
  return (
    <CarregaDados buscar={buscarValidacaoFii}>
      {(v) => (
        <div className="space-y-6">
          <Validacao v={v} />
          <section aria-label={v.retrospectiva.titulo} className="space-y-3">
            <h4 className="font-semibold">{v.retrospectiva.titulo}</h4>
            {selecao && selecao.length ? (
              <CarregaDados buscar={() => buscarRetrospectivaFii(selecao)} chave={chave}>
                {(r) => <Retro r={r} />}
              </CarregaDados>
            ) : (
              <Caixa cor="var(--cor-info)" papel="status">{v.retrospectiva.sem_carteira}</Caixa>
            )}
          </section>
        </div>
      )}
    </CarregaDados>
  )
}
