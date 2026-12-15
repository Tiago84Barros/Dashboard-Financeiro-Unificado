import { useState } from "react"
import { cardTemMais } from "./cardAtivo"
import type { CardAtivo } from "./tipos"
import { corDoTomCard } from "./tomCard"

const suave = { color: "var(--texto-suave)" }

/**
 * Cartão enxuto: só as linhas marcadas ``resumo`` pela API, até o usuário pedir o cartão inteiro.
 * Com `aberto`/`alternar`, quem desenha a lista controla a abertura (para o "Expandir todos").
 */
export function CardDoAtivo({ c, aberto: abertoFora, alternar }: { c: CardAtivo; aberto?: boolean; alternar?: () => void }) {
  const [abertoAqui, abrir] = useState(false)
  const aberto = abertoFora ?? abertoAqui
  const enxuto = cardTemMais(c)
  const visiveis = enxuto && !aberto ? c.metricas.filter((m) => m.resumo) : c.metricas
  return (
    <div data-testid={`card-${c.ticker}`} className="rounded-md border border-t-4 p-3"
         style={{ background: "var(--cartao)", borderColor: "var(--borda)", borderTopColor: c.cor }}>
      <div className="mb-2 flex items-center gap-2">
        <span data-testid="card-iniciais" className="relative inline-flex h-9 w-9 shrink-0 items-center justify-center overflow-hidden rounded-lg text-[0.6rem] font-bold"
              style={{ background: `color-mix(in srgb, ${c.cor} 25%, var(--cartao))`, color: "var(--texto)" }}>
          {c.iniciais}
          {c.logo && (
            <img src={c.logo} alt="" loading="lazy" className="absolute inset-0 h-full w-full bg-white object-contain"
                 onError={(e) => { e.currentTarget.style.display = "none" }} />
          )}
        </span>
        <div className="min-w-0">
          <div className="truncate text-sm font-extrabold">{c.nome_curto}</div>
          <div className="text-xs" style={suave}>{c.ticker}</div>
        </div>
      </div>
      <span data-testid="card-classe" className="mb-2 inline-block rounded px-1.5 py-0.5 text-[0.58rem] font-bold uppercase tracking-widest"
            style={{ background: `${c.cor}33`, color: "var(--texto)" }}>{c.classe}</span>
      <dl className="space-y-1 text-sm">
        {visiveis.map((m, i) => (
          <div key={`${m.rotulo}-${i}`} data-testid="card-metrica" className="flex items-baseline justify-between gap-2">
            <dt className="text-xs" style={suave}>
              {m.rotulo}
              {m.eh_cotacao && (
                <span data-testid="card-ponto" aria-hidden className="ml-1 inline-block h-[7px] w-[7px] rounded-full align-middle"
                      style={{ background: corDoTomCard(c.cotacao.ponto_tom) }} />
              )}
            </dt>
            <dd className="font-semibold" style={{ color: corDoTomCard(m.tom) }}>{m.valor}</dd>
          </div>
        ))}
      </dl>
      {enxuto && (
        <button type="button" data-testid="card-expandir" aria-expanded={aberto} onClick={alternar ?? (() => abrir(!aberto))}
                className="mt-2 text-xs font-semibold underline-offset-2 hover:underline" style={{ color: "var(--cor-info)" }}>
          {aberto ? "Ver menos" : `Ver tudo (${c.metricas.length})`}
        </button>
      )}
    </div>
  )
}
