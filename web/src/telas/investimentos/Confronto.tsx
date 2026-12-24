import type { ChipIA, ConfrontoIA, ItemConfrontoIA, KpiConfrontoIA, QualidadeIA, SecaoConfrontoIA } from "./tipos"
import { COR_TOM_IA } from "./coresIA"
import { Recolhivel } from "@/kit/Recolhivel"
import { Comparacao } from "./InteligenciaVisual"

// Sua carteira × Portfólio Global (etapa 4g2). Só desenha o que a API manda
// (core.inteligencia_ativos_tela.confronto): nenhuma conta de peso, nota ou troca mora aqui.

const suave = { color: "var(--texto-suave)" } as const
const borda = { borderColor: "var(--borda)" } as const
const COR = COR_TOM_IA

function Chip({ c }: { c: ChipIA }) {
  return (
    <span className="rounded-full border px-2 py-0.5 text-xs font-semibold"
          style={{ borderColor: COR[c.tom], color: COR[c.tom] }}>{c.rotulo}</span>
  )
}

function Qualidade({ q }: { q: QualidadeIA }) {
  return (
    <span style={{ color: COR[q.tom] }}>
      <b>{q.rotulo}</b>{q.nota && <span className="tabular-nums"> ({q.nota})</span>}
    </span>
  )
}

function Kpi({ k }: { k: KpiConfrontoIA }) {
  return (
    <div className="rounded-md border p-2.5" style={{ ...borda, borderTop: `3px solid ${COR[k.tom]}`, background: "var(--cartao)" }}>
      <div className="text-xs" style={suave}>{k.rotulo}</div>
      <div className="text-base font-semibold tabular-nums">
        {k.qualidade ? <Qualidade q={k.qualidade} /> : <span style={{ color: COR[k.tom] }}>{k.valor}</span>}
      </div>
      <div className="text-xs" style={suave}>{k.sub}</div>
    </div>
  )
}

export function Item({ x }: { x: ItemConfrontoIA }) {
  return (
    <li className="rounded-md border p-2.5 text-sm" style={borda}>
      <div className="flex flex-wrap items-center gap-2">
        <b>{x.ticker}</b>
        {x.entra && <><span aria-hidden="true">→</span><span className="sr-only">troca por</span><b>{x.entra}</b></>}
        {x.nome && <span style={suave}>{x.nome}</span>}
        <Chip c={x.chip} />
      </div>
      {x.pesos && <div className="mt-1 text-xs tabular-nums" style={suave}>{x.pesos}</div>}
      <p className="mt-1">{x.texto}</p>
      {x.motivos.length > 0 && (
        <ul className="mt-1 list-disc space-y-0.5 pl-5 text-xs">{x.motivos.map((m, i) => <li key={i}>{m}</li>)}</ul>
      )}
    </li>
  )
}

function Secao({ s }: { s: SecaoConfrontoIA }) {
  return (
    <details className="rounded-lg border" style={borda} open={s.aberta}>
      <summary className="cursor-pointer px-3 py-2 text-sm font-semibold">{s.titulo}</summary>
      <div className="space-y-2 px-3 pb-3">
        {s.vazio && <p className="text-sm italic" style={suave}>{s.vazio}</p>}
        {s.itens.length > 0 && <ul className="space-y-2">{s.itens.map((x, i) => <Item key={i} x={x} />)}</ul>}
        {s.subtitulo && <h5 className="pt-1 text-sm font-semibold">{s.subtitulo}</h5>}
        {s.itens_extra.length > 0 && <ul className="space-y-2">{s.itens_extra.map((x, i) => <Item key={i} x={x} />)}</ul>}
        {s.notas.map((n, i) => <p key={i} className="text-xs" style={suave}>{n}</p>)}
      </div>
    </details>
  )
}

/** Cada classe em três barras: a carteira de hoje, o modelo e a sua estratégia. */
function Distribuicao({ linhas }: { linhas: NonNullable<ConfrontoIA["distribuicao"]> }) {
  const medida = (valor: number | null, texto: string) => (valor === null ? null : { valor, texto })
  const max = Math.max(...linhas.flatMap((l) => [l.valores.real ?? 0, l.valores.modelo ?? 0, l.valores.estrategia ?? 0]), 0)
  return (
    <div className="grid gap-x-8 gap-y-4 sm:grid-cols-2">
      {linhas.map((l) => {
        const real = medida(l.valores.real, l.real)
        return real && (
          <Comparacao key={l.rotulo} max={max} nomes={["Hoje", "Modelo", "Estratégia"]}
                      c={{ chave: l.rotulo, rotulo: l.rotulo, ativo: real, historico: medida(l.valores.modelo, l.modelo), pares: medida(l.valores.estrategia, l.estrategia) }} />
        )
      })}
    </div>
  )
}

const th = "px-2 py-1 text-left text-xs font-semibold"
const td = "px-2 py-1 tabular-nums"

export function Confronto({ c }: { c: ConfrontoIA }) {
  return (
    <section className="space-y-3" aria-label={c.titulo_secao}>
      <h4 className="text-base font-semibold">{c.titulo_secao}</h4>
      <div className="space-y-3 rounded-lg border p-3" style={{ ...borda, background: "var(--cartao)" }}>
        <h5 className="text-sm font-semibold">{c.titulo}</h5>
        {!c.disponivel && <p className="text-sm italic" style={suave}>{c.texto}</p>}
        {c.disponivel && (
          <>
            <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
              {(c.kpis ?? []).map((k) => <Kpi key={k.rotulo} k={k} />)}
            </div>
            {(c.qualidade_por_classe ?? []).length > 0 && (
              <div className="overflow-x-auto">
                <table className="text-sm">
                  <caption className="sr-only">Qualidade por classe</caption>
                  <thead><tr style={suave}><th className={th}>Classe</th><th className={th}>Sua carteira</th><th className={th}>Modelo</th></tr></thead>
                  <tbody>
                    {(c.qualidade_por_classe ?? []).map((q) => (
                      <tr key={q.rotulo} className="border-t" style={borda}>
                        <td className="px-2 py-1">{q.rotulo}</td>
                        <td className={td}><Qualidade q={q.carteira} /></td>
                        <td className={td}><Qualidade q={q.modelo} /></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            <Distribuicao linhas={c.distribuicao ?? []} />
            {(c.distribuicao ?? []).length > 0 && (
              <Recolhivel>
              <div className="overflow-x-auto">
                <table className="text-sm">
                  <caption className="sr-only">Distribuição por classe</caption>
                  <thead>
                    <tr style={suave}>
                      <th className={th}>Classe</th><th className={th}>Real</th><th className={th}>Modelo</th>
                      <th className={th}>Estratégia</th><th className={th}>Real − modelo</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(c.distribuicao ?? []).map((k) => (
                      <tr key={k.rotulo} className="border-t" style={borda}>
                        <td className="px-2 py-1">{k.rotulo}</td>
                        <td className={td}>{k.real}</td><td className={td}>{k.modelo}</td><td className={td}>{k.estrategia}</td>
                        <td className={td} style={k.acentuada ? { color: "var(--cor-alerta)", fontWeight: 600 } : undefined}>
                          {k.diferenca}{k.acentuada && <span className="sr-only"> (acentuada)</span>}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              </Recolhivel>
            )}
            {(c.leituras ?? []).length > 0 && (
              <ul className="space-y-1.5">
                {(c.leituras ?? []).map((l, i) => (
                  <li key={i} className="flex flex-wrap items-baseline gap-2 text-sm"><Chip c={l.chip} /><span>{l.texto}</span></li>
                ))}
              </ul>
            )}
            {(c.avisos ?? []).length > 0 && (
              <ul className="space-y-1">
                {(c.avisos ?? []).map((a, i) => (
                  <li key={i} role="note" className="text-sm" style={{ color: "var(--cor-alerta)" }}>⚠️ {a}</li>
                ))}
              </ul>
            )}
            {(c.nota_qualidade || c.nota_base) && (
              <Recolhivel mostrar="Como ler" esconder="Esconder">
                {[c.nota_qualidade, c.nota_base].map((t, i) => t && <p key={i} className="text-xs" style={suave}>{t}</p>)}
              </Recolhivel>
            )}
          </>
        )}
      </div>
      {c.disponivel && (c.secoes ?? []).map((s) => <Secao key={s.titulo} s={s} />)}
    </section>
  )
}
