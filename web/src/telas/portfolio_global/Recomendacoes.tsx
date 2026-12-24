// Recomendações do motor de movimentação (etapa 4h3b). Todo texto, número e
// cor vem pronto de core.portfolio_global_recomendacoes via API; aqui só se
// exibe. A ordem dos cards também vem pronta (rec.ordenar_acoes).
import { KpiCard } from "@/kit/KpiCard"
import { Secao } from "@/kit/Secao"
import { LogoAtivo } from "@/kit/LogoAtivo"
import type { AlvoMotor, CardRec, EscolhaAlvo, Logos, RecomendacoesPg } from "./tipos"

const suave = { color: "var(--texto-suave)" }
const borda = { borderColor: "var(--borda)" }

/** O rádio do Streamlit: trocar o alvo busca a tela de novo, como o rerun do Streamlit. */
function Alvo({ alvo, aoTrocar }: { alvo: EscolhaAlvo; aoTrocar: (a: AlvoMotor) => void }) {
  return (
    <fieldset className="flex flex-wrap items-center gap-2 text-sm" title={alvo.ajuda}>
      <legend className="sr-only">{alvo.rotulo}</legend>
      <span aria-hidden className="mr-1 font-medium">{alvo.rotulo}</span>
      {alvo.opcoes.map((o) => (
        <label key={o.id} className="flex cursor-pointer items-center gap-1.5 rounded-full border px-3 py-1"
               style={{ ...borda, background: o.id === alvo.escolhido ? "var(--cartao)" : "transparent" }}>
          <input type="radio" name="alvo-motor" value={o.id} checked={o.id === alvo.escolhido}
                 onChange={() => aoTrocar(o.id)} />
          {o.titulo}
        </label>
      ))}
    </fieldset>
  )
}

function Card({ c, logo }: { c: CardRec; logo?: string | null }) {
  return (
    <article data-testid={`rec-${c.symbol}`} aria-label={`${c.symbol}: ${c.rotulo}`}
             className="rounded-md border p-3" style={{ background: "var(--cartao)", ...borda, borderLeft: `4px solid ${c.accent}` }}>
      <div className="mb-1 flex items-center justify-between gap-2">
        <span className="flex items-center gap-2">
          <LogoAtivo symbol={c.symbol} logo={logo} />
          <span className="text-sm font-extrabold">{c.symbol}</span>
        </span>
        <span className="rounded-full px-2 py-0.5 text-xs font-bold"
              style={{ color: c.accent, background: `color-mix(in srgb, ${c.accent} 15%, transparent)` }}>{c.rotulo}</span>
      </div>
      <div className="text-base font-extrabold">{c.pesos}</div>
      <div className="mb-1 text-xs" style={suave}>{c.custo}</div>
      {c.score && <div className="text-xs" style={suave}>{c.score}</div>}
      {c.componentes.length > 0 && (
        <div className="mt-1 text-xs" style={suave}>
          {c.componentes.map((x, i) => (
            <span key={x.nome}>{i > 0 && " · "}{x.nome} <strong style={{ color: "var(--texto)" }}>{x.valor}</strong></span>
          ))}
        </div>
      )}
      {c.macro && (
        <div className="mt-1 text-xs"
             style={{ color: c.macro.tom === "positivo" ? "var(--cor-positivo)" : "var(--cor-negativo)" }}>{c.macro.texto}</div>
      )}
      {c.aviso_nao_calibrado && (
        <div className="mt-2 border-t pt-2 text-xs" style={{ ...borda, color: "var(--cor-alerta)" }}>{c.aviso_nao_calibrado}</div>
      )}
    </article>
  )
}

export function Recomendacoes({ r, aoTrocarAlvo, logos }: {
  r: RecomendacoesPg
  aoTrocarAlvo: (a: AlvoMotor) => void
  logos?: Logos
}) {
  return (
    <Secao titulo={r.titulo} subtitulo={r.caption ?? undefined}>
      <div className="space-y-3">
        {r.alvo && <Alvo alvo={r.alvo} aoTrocar={aoTrocarAlvo} />}
        {r.info && <p role="status" className="rounded-lg border px-3 py-2 text-sm" style={borda}>{r.info}</p>}
        {r.resumo.length > 0 && (
          <div data-testid="rec-resumo" className="grid gap-3 sm:grid-cols-3 lg:grid-cols-5">
            {r.resumo.map((x, i) => (
              <KpiCard key={x.id} id={`rec-resumo-${x.id}`} titulo={x.titulo} valor={x.valor} detalhe="" tom="texto"
                       cor={x.accent} atrasoMs={i * 40} />
            ))}
          </div>
        )}
        {r.nao_calibrado && (
          <div title={r.nao_calibrado.ajuda} className="sm:max-w-xs">
            <KpiCard id="rec-nao-calibrado" titulo={r.nao_calibrado.titulo} valor={r.nao_calibrado.valor} detalhe=""
                     tom={r.nao_calibrado.positivo ? "positivo" : "negativo"} cor={r.nao_calibrado.accent} />
          </div>
        )}
        {r.cards.length > 0 && (
          <div data-testid="rec-cards" className="grid gap-3 md:grid-cols-2">
            {r.cards.map((c) => <Card key={c.symbol} c={c} logo={logos?.get(c.symbol)} />)}
          </div>
        )}
      </div>
    </Secao>
  )
}
