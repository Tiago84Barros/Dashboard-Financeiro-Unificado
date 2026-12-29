import { GraficoPizza } from "@/kit/GraficoPizza"
import { casasFixas, moedaInteira, percentualFixo as pct } from "@/lib/format"
import type { LinhaDivisao, ReferenciaDivisao } from "./estrategiaApi"

// Os desenhos de "Sua carteira e a divisão alvo". Cada classe tem a mesma cor em todos eles.
// Só desenha o que a API manda: nenhuma conta de falta, prazo ou destino do aporte mora aqui.

const suave = { color: "var(--texto-suave)" } as const
const caixa = { borderColor: "var(--borda)", background: "var(--cartao)" } as const
const COR_DA_CLASSE: Record<string, string> = {
  renda_fixa: "var(--cat-1)", acoes_br: "var(--cat-3)", fiis: "var(--cat-2)", exterior: "var(--cat-4)",
}
/** Dinheiro fora das quatro classes não tem cor própria: fica em cinza. */
const corDaClasse = (classe: string) => COR_DA_CLASSE[classe] ?? "var(--texto-suave)"
const limite = (v: number) => Math.min(100, Math.max(0, v))

function Marca({ classe }: { classe: string }) {
  return <span aria-hidden="true" className="size-3 shrink-0 rounded-sm" style={{ background: corDaClasse(classe) }} />
}

function Destaque({ titulo, valor, nota, cor, parte }: {
  titulo: string; valor: string; nota: string; cor: string; parte?: number
}) {
  return (
    <div className="rounded-lg border p-3" style={{ ...caixa, borderTop: `3px solid ${cor}` }}>
      <div className="text-xs" style={suave}>{titulo}</div>
      <div className="text-xl font-semibold tabular-nums">{valor}</div>
      {parte !== undefined && (
        <div aria-hidden="true" className="my-1.5 h-2 overflow-hidden rounded-full" style={{ background: "var(--borda)" }}>
          <div className="h-full rounded-full" style={{ width: `${limite(parte)}%`, background: cor }} />
        </div>
      )}
      <div className="text-xs" style={suave}>{nota}</div>
    </div>
  )
}

function notaDoPrazo(r: ReferenciaDivisao, aporte: number | null): string {
  if (aporte === null) return "informe na sua estratégia para ver o prazo"
  if (r.meses) return `chega no alvo em cerca de ${r.meses === 1 ? "1 mês" : `${r.meses} meses`}`
  if (r.falta_aportar === 0) return "a carteira já está no alvo"
  if (r.falta_aportar === null) return "ajuda a diminuir a diferença"
  return "sem aporte, não há prazo"
}

/** Os três números que resumem a comparação. */
export function Destaques({ r, aporte }: { r: ReferenciaDivisao; aporte: number | null }) {
  const falta = r.falta_aportar
  return (
    <div className="grid gap-2 sm:grid-cols-3">
      <Destaque titulo="Já está no lugar certo" valor={`${casasFixas(r.no_lugar_pct, 0)}%`} nota="do patrimônio"
                cor="var(--cor-positivo)" parte={r.no_lugar_pct} />
      <Destaque titulo="Falta aportar" cor="var(--cor-alerta)"
                valor={falta === null ? "Só aporte não basta" : falta === 0 ? "Nada" : moedaInteira(falta)}
                nota={falta === null ? "há dinheiro em classe com alvo de 0%" : falta === 0 ? "a carteira já está no alvo" : "sem vender nada"} />
      <Destaque titulo="Seu aporte do mês" valor={aporte === null ? "Não informado" : moedaInteira(aporte)}
                nota={notaDoPrazo(r, aporte)} cor="var(--cor-invest)" />
    </div>
  )
}

function Pizza({ titulo, linhas, campo }: { titulo: string; linhas: LinhaDivisao[]; campo: "atual_pct" | "alvo_pct" }) {
  const dados = linhas.filter((l) => l[campo] > 0).map((l) => ({ nome: l.rotulo, valor: l[campo], cor: corDaClasse(l.classe) }))
  return (
    <figure className="relative mx-auto w-full max-w-60">
      <GraficoPizza rotulo={`${titulo}: ${dados.map((d) => `${d.nome} ${pct(d.valor)}`).join(", ")}`}
                    dados={dados} altura={210} legenda={false} formatar={(v) => (v === null ? "N/D" : pct(v))} />
      <figcaption className="pointer-events-none absolute inset-0 flex items-center justify-center text-base font-semibold">{titulo}</figcaption>
    </figure>
  )
}

function situacao(l: LinhaDivisao) {
  if (Math.abs(l.diferenca_pp) < 0.05) return { sinal: "✓", texto: "no alvo" }
  const pontos = casasFixas(Math.abs(l.diferenca_pp), 1)
  return l.diferenca_pp > 0 ? { sinal: "▲", texto: `${pontos} acima` } : { sinal: "▼", texto: `${pontos} abaixo` }
}

function Barra({ l }: { l: LinhaDivisao }) {
  const s = situacao(l)
  return (
    <li className="text-sm">
      <div className="flex flex-wrap items-center gap-x-2">
        <Marca classe={l.classe} />
        <span className="font-medium">{l.rotulo}</span>
        <span className="ml-auto tabular-nums"><b>{pct(l.atual_pct)}</b><span style={suave}> de {pct(l.alvo_pct)}</span></span>
        <span className="w-full pl-5 text-xs tabular-nums sm:w-24 sm:pl-0 sm:text-right" style={suave}><span aria-hidden="true">{s.sinal} </span>{s.texto}</span>
      </div>
      <div className="relative mt-1.5 h-3 rounded-full" style={{ background: "var(--borda)" }} aria-hidden="true">
        <div className="h-3 rounded-full" style={{ width: `${limite(l.atual_pct)}%`, background: corDaClasse(l.classe) }} />
        <div className="absolute -top-1 h-5 w-1 -translate-x-1/2 rounded-full"
             style={{ left: `${Math.min(99.5, limite(l.alvo_pct))}%`, background: "var(--texto)", boxShadow: "0 0 0 2px var(--cartao)" }} />
      </div>
    </li>
  )
}

/** Hoje e alvo: as duas pizzas e, ao lado, uma barra por classe com o risco do alvo. */
export function HojeEAlvo({ linhas }: { linhas: LinhaDivisao[] }) {
  return (
    <div className="grid items-center gap-4 rounded-lg border p-3 xl:grid-cols-2" style={caixa}>
      <div className="grid gap-2 sm:grid-cols-2">
        <Pizza titulo="Hoje" linhas={linhas} campo="atual_pct" />
        <Pizza titulo="Alvo" linhas={linhas} campo="alvo_pct" />
      </div>
      <div>
        <ul className="space-y-3" aria-label="Hoje e alvo de cada classe">
          {linhas.map((l) => <Barra key={l.classe} l={l} />)}
        </ul>
        <p className="mt-2 text-xs" style={suave}>Barra: hoje. Risco: alvo. Diferença em pontos.</p>
      </div>
    </div>
  )
}

/** Para onde vai o próximo aporte: uma faixa só, dividida nas cores das classes. */
export function ProximoAporte({ linhas }: { linhas: LinhaDivisao[] }) {
  const destinos = linhas.filter((l) => l.aportar > 0)
  if (destinos.length === 0) return null
  return (
    <div className="rounded-lg border p-3" style={caixa}>
      <h4 className="mb-2 text-sm font-semibold">Para onde levar o próximo aporte</h4>
      <div aria-hidden="true" className="flex h-5 gap-0.5 overflow-hidden rounded-md">
        {destinos.map((l) => <div key={l.classe} style={{ flex: `${l.aportar} 1 0`, background: corDaClasse(l.classe) }} />)}
      </div>
      <ul className="mt-2 flex flex-wrap gap-x-5 gap-y-1 text-sm" aria-label="Destino do próximo aporte">
        {destinos.map((l) => (
          <li key={l.classe} className="flex items-center gap-2">
            <Marca classe={l.classe} />{l.rotulo} <b className="tabular-nums">{moedaInteira(l.aportar)}</b>
          </li>
        ))}
      </ul>
    </div>
  )
}
