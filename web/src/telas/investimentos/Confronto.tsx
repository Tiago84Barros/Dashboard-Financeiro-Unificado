import type { ChipIA, ConfrontoIA, ItemConfrontoIA, KpiConfrontoIA, QualidadeIA, SecaoConfrontoIA } from "./tipos"
import { COR_TOM_IA } from "./coresIA"
import { Recolhivel } from "@/kit/Recolhivel"
import { GraficoPizza } from "@/kit/GraficoPizza"
import { Paineis } from "./InteligenciaVisual"
import { CORES } from "./PizzaTitulos"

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

/** Um ativo em uma linha; a explicação só aparece quando a pessoa pede. */
export function Item({ x }: { x: ItemConfrontoIA }) {
  return (
    <li className="space-y-1 rounded-md border p-2.5 text-sm" style={{ ...borda, borderLeft: `3px solid ${COR[x.chip.tom]}` }}>
      <div className="flex flex-wrap items-center gap-2">
        <b>{x.ticker}</b>
        {x.entra && <><span aria-hidden="true">→</span><span className="sr-only">troca por</span><b>{x.entra}</b></>}
        {x.nome && <span className="text-xs" style={suave}>{x.nome}</span>}
        <Chip c={x.chip} />
      </div>
      {x.pesos && <div className="text-xs tabular-nums" style={suave}>{x.pesos}</div>}
      <Recolhivel mostrar="Por quê?" esconder="Esconder">
        <p>{x.texto}</p>
        {x.motivos.length > 0 && (
          <ul className="mt-1 list-disc space-y-0.5 pl-5 text-xs">{x.motivos.map((m, i) => <li key={i}>{m}</li>)}</ul>
        )}
      </Recolhivel>
    </li>
  )
}

function Secao({ s }: { s: SecaoConfrontoIA }) {
  const lista = (itens: ItemConfrontoIA[]) =>
    itens.length > 0 && <ul className="grid gap-2 lg:grid-cols-2">{itens.map((x, i) => <Item key={i} x={x} />)}</ul>
  return (
    <div className="space-y-2">
      {s.vazio && <p className="text-sm italic" style={suave}>{s.vazio}</p>}
      {lista(s.itens)}
      {s.subtitulo && <h5 className="pt-1 text-sm font-semibold">{s.subtitulo}</h5>}
      {lista(s.itens_extra)}
      {s.notas.map((n, i) => <p key={i} className="text-xs" style={suave}>{n}</p>)}
    </div>
  )
}

type LinhaClasse = NonNullable<ConfrontoIA["distribuicao"]>[number]
const PIZZAS: { chave: keyof LinhaClasse["valores"]; titulo: string }[] = [
  { chave: "real", titulo: "Sua carteira hoje" },
  { chave: "modelo", titulo: "Carteira modelo" },
  { chave: "estrategia", titulo: "Sua estratégia" },
]
const corDaClasse = (i: number) => CORES[i] ?? "var(--texto-suave)"
const pct = (v: number | null) => v === null ? "—" : `${v.toLocaleString("pt-BR", { minimumFractionDigits: 1, maximumFractionDigits: 1 })}%`

/** Três pizzas com a mesma cor por classe: a carteira de hoje, o modelo e a sua estratégia. */
function Distribuicao({ linhas }: { linhas: LinhaClasse[] }) {
  const pizzas = PIZZAS.flatMap(({ chave, titulo }) => {
    const dados = linhas.map((l, i) => ({ nome: l.rotulo, valor: l.valores[chave] ?? 0, cor: corDaClasse(i) })).filter((d) => d.valor > 0)
    if (!dados.length) return []
    // O que não está nestas classes vira fatia cinza: sem ela, a pizza aumentaria as outras fatias.
    const resto = 100 - dados.reduce((t, d) => t + d.valor, 0)
    // Alvo ausente não é zero: a fatia cinza não pode afirmar que o resto está fora destas classes.
    const semAlvo = linhas.filter((l) => l.valores[chave] === null).map((l) => l.rotulo)
    const nome = semAlvo.length ? "Sem alvo conhecido ou fora destas classes" : "Fora destas classes"
    return [{ titulo, semAlvo, resto: resto > 0.5 ? nome : null, dados: resto > 0.5 ? [...dados, { nome, valor: resto, cor: "var(--texto-suave)" }] : dados }]
  })
  if (!pizzas.length) return null
  const restos = [...new Set(pizzas.flatMap((p) => p.resto ?? []))]
  return (
    <div className="space-y-3">
      <p className="text-xs" style={suave}>Cada cor é uma classe de ativo. A fatia mostra quanto do dinheiro está nela. Compare a mesma cor nas pizzas.</p>
      <div className="grid gap-4 md:grid-cols-3">
        {pizzas.map((p) => (
          <figure key={p.titulo} className="mx-auto w-full max-w-72">
            <figcaption className="text-center text-sm font-semibold">{p.titulo}</figcaption>
            <GraficoPizza rotulo={`${p.titulo}: divisão por classe`} dados={p.dados} altura={220} legenda={false} formatar={pct} />
            {p.semAlvo.length > 0 && <p className="text-center text-xs" style={suave}>Sem alvo conhecido: {p.semAlvo.join(", ")}.</p>}
          </figure>
        ))}
      </div>
      <ul className="flex flex-wrap justify-center gap-2" aria-label="Diferença para o modelo, por classe">
        {linhas.map((l, i) => (
          <li key={l.rotulo} className="flex items-center gap-2 rounded-md border px-2.5 py-1.5 text-xs"
              style={{ borderColor: l.acentuada ? "var(--cor-alerta)" : "var(--borda)" }}>
            <span aria-hidden="true" className="size-3 shrink-0 rounded-sm" style={{ background: corDaClasse(i) }} />
            <span>{l.rotulo}</span>
            <b className="tabular-nums" style={l.acentuada ? { color: "var(--cor-alerta)" } : undefined}>
              {l.diferenca}{l.acentuada && <span className="sr-only"> (diferença acentuada)</span>}
            </b>
          </li>
        ))}
        {restos.map((nome) => (
          <li key={nome} className="flex items-center gap-2 rounded-md border px-2.5 py-1.5 text-xs" style={borda}>
            <span aria-hidden="true" className="size-3 shrink-0 rounded-sm" style={{ background: "var(--texto-suave)" }} />{nome}
          </li>
        ))}
      </ul>
      <p className="text-center text-xs" style={suave}>O número ao lado da classe é a sua carteira menos o modelo, em pontos percentuais (pp).</p>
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
            <div className="grid grid-cols-2 gap-2 lg:grid-cols-4">
              {(c.kpis ?? []).map((k) => <Kpi key={k.rotulo} k={k} />)}
            </div>
            <Distribuicao linhas={c.distribuicao ?? []} />
            {(c.distribuicao ?? []).length + (c.qualidade_por_classe ?? []).length > 0 && (
              <Recolhivel>
              <div className="space-y-3">
              {(c.distribuicao ?? []).length > 0 && <div className="overflow-x-auto">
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
              </div>}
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
              </div>
              </Recolhivel>
            )}
            {(c.leituras ?? []).length > 0 && (
              <div className="space-y-2">
                <h5 className="text-sm font-semibold">Onde a diferença é grande</h5>
                <Paineis itens={(c.leituras ?? []).map((l, i) => ({
                  id: String(i), rotulo: [l.rotulo, l.chip.rotulo].filter(Boolean).join(" · "),
                  conteudo: () => <p className="text-sm">{l.texto}</p>,
                }))} />
              </div>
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
      {c.disponivel && (c.secoes ?? []).length > 0 && (
        <Paineis itens={(c.secoes ?? []).map((s) => ({ id: s.titulo, rotulo: s.titulo, conteudo: () => <Secao s={s} /> }))} />
      )}
    </section>
  )
}
