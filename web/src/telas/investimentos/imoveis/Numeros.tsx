import type { ReactNode } from "react"
import { Cartao } from "@/kit/Cartao"
import { SeloFonte } from "@/kit/SeloFonte"
import { moeda } from "@/lib/format"
import { corDoTom } from "@/lib/tons"
import { estiloSuave } from "@/telas/configuracoes/estilos"
import type { Numero, NumeroComDetalhes } from "./tipos"

function valorNaTela(n: Numero): string {
  if (n.baixo === null) return "faltando"
  return n.alto === null ? moeda(n.baixo) : `${moeda(n.baixo)} a ${moeda(n.alto)}`
}

const corDoValor = (n: Numero) => corDoTom(n.baixo === null ? "alerta" : n.tom)

/** Grau de certeza, fonte e data. O ponto colorido só repete o que o texto já diz. */
function Origem({ n }: { n: Numero }) {
  return (
    <div className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs" style={estiloSuave}>
      <span className="min-w-0 break-words">
        <span aria-hidden className="mr-1.5 inline-block size-1.5 rounded-full align-middle" style={{ background: corDoTom(n.selo.tom) }} />
        {n.selo.rotulo}
      </span>
      {n.desatualizado && <SeloFonte rotulo="desatualizado" tom="alerta" />}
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

interface PropsCartao {
  n: Numero & Partial<Pick<NumeroComDetalhes, "detalhes">>
  /** Troca o nome na tela; o grupo continua com o rótulo da API. */
  titulo?: string
  /** Troca o valor em reais por outro texto, se o dado existe. */
  valor?: string
  children?: ReactNode
}

export function CartaoNumero({ n, titulo = n.rotulo, valor, children }: PropsCartao) {
  return (
    <Cartao>
      <div role="group" aria-label={n.rotulo} className="min-w-0">
        <div className="text-sm" style={estiloSuave}>{titulo}</div>
        <div className="mt-1 break-words text-xl font-bold tabular-nums" style={{ color: valor ? "var(--texto)" : corDoValor(n) }}>{valor ?? valorNaTela(n)}</div>
        {children}
        <Origem n={n} />
        <Observacoes textos={[n.falta, n.nota, n.aviso]} />
        <Detalhes detalhes={n.detalhes ?? []} />
      </div>
    </Cartao>
  )
}
