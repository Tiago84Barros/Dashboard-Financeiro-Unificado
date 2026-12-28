import { SeloFonte } from "@/kit/SeloFonte"
import { moeda, moedaInteira } from "@/lib/format"
import { corDoTom } from "@/lib/tons"
import { estiloSuave } from "@/telas/configuracoes/estilos"
import type { Numero, NumeroComDetalhes } from "./tipos"

function valorNaTela(n: Numero, formatar = moeda): string {
  if (n.baixo === null) return "faltando"
  return n.alto === null ? formatar(n.baixo) : `${formatar(n.baixo)} a ${formatar(n.alto)}`
}

const corDoValor = (n: Numero) => corDoTom(n.baixo === null ? "alerta" : n.tom)

/** Grau de certeza, fonte e data. O ponto colorido só repete o que o texto já diz. */
function Origem({ n, comSelo = true }: { n: Numero; comSelo?: boolean }) {
  return (
    <div className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs" style={estiloSuave}>
      <span className="min-w-0 break-words">
        <span aria-hidden className="mr-1.5 inline-block size-1.5 rounded-full align-middle" style={{ background: corDoTom(n.selo.tom) }} />
        {n.selo.rotulo}
      </span>
      {comSelo && n.desatualizado && <SeloFonte rotulo="desatualizado" tom="alerta" />}
    </div>
  )
}

function Observacoes({ textos }: { textos: (string | null)[] }) {
  return textos.filter(Boolean).map((t) => (
    <p key={t} className="mt-1 break-words text-xs" style={estiloSuave}>{t}</p>
  ))
}

function Detalhes({ detalhes }: { detalhes: Numero[] }) {
  return detalhes.map((d) => (
    <div key={d.rotulo} role="group" aria-label={d.rotulo} className="mt-3 border-t pt-3 text-sm" style={{ borderColor: "var(--borda)" }}>
      <div className="flex flex-wrap items-baseline justify-between gap-x-3">
        <span style={estiloSuave}>{d.rotulo}</span>
        <strong className="tabular-nums" style={{ color: corDoValor(d) }}>{valorNaTela(d)}</strong>
      </div>
      <Origem n={d} />
      <Observacoes textos={[d.falta, d.nota]} />
    </div>
  ))
}

interface PropsBloco {
  n: Numero & Partial<Pick<NumeroComDetalhes, "detalhes">>
  /** Troca o nome na tela; o grupo continua com o rótulo da API. */
  titulo?: string
  /** Troca o valor em reais por outro texto, se o dado existe. */
  valor?: string
  /** Uma linha curta sob o número. Some quando o número falta. */
  legenda?: string
}

/**
 * Número grande sem os centavos. O valor exato, a fonte e a data ficam em
 * "De onde vem"; o que falta e o que está velho aparecem sem precisar abrir.
 */
export function BlocoNumero({ n, titulo = n.rotulo, valor, legenda }: PropsBloco) {
  const detalhes = n.detalhes ?? []
  return (
    <div role="group" aria-label={n.rotulo} className="min-w-0">
      <div className="text-sm" style={estiloSuave}>{titulo}</div>
      <div className="mt-0.5 break-words text-2xl font-bold tabular-nums" style={{ color: valor ? "var(--texto)" : corDoValor(n) }}>
        {valor ?? valorNaTela(n, moedaInteira)}
      </div>
      {n.baixo !== null && <Observacoes textos={[legenda ?? null]} />}
      {n.desatualizado && <div className="mt-1 text-xs"><SeloFonte rotulo="desatualizado" tom="alerta" /></div>}
      <Observacoes textos={[n.falta]} />
      <details className="mt-1 text-xs">
        <summary className="cursor-pointer" style={estiloSuave}>De onde vem</summary>
        {!valor && n.baixo !== null && <p className="mt-1 tabular-nums">Valor exato: {valorNaTela(n)}</p>}
        <Origem n={n} comSelo={false} />
        <Observacoes textos={[n.nota, n.aviso]} />
        <Detalhes detalhes={detalhes} />
      </details>
    </div>
  )
}
