import { Avisos } from "@/kit/Avisos"
import { CarregaDados } from "@/kit/CarregaDados"
import { useFiltroUrl } from "@/kit/Filtros"
import { Secao } from "@/kit/Secao"
import { casasFixas, moeda, valido } from "@/lib/format"
import { corDoTom } from "@/lib/tons"
import type { Tom } from "@/types"
import { buscarAnalisePosicoes } from "./api"
import { DetalhesTecnicos } from "./Risco"
import type { CardAtivo, ClasseCards, GrupoPosicoes, LinhaPosicao, PosicoesInvest, TabelaPosicoes, TomCard } from "./tipos"

const suave = { color: "var(--texto-suave)" }
const ND = "—"
const alinhar = { l: "text-left", r: "text-right", c: "text-center" } as const

/** Tom do card → cor. `suave`/`sem_base` apagam; `muted` é o texto normal. */
function corDoTomCard(t: TomCard): string {
  if (t === "suave" || t === "sem_base") return "var(--texto-suave)"
  if (t === "muted") return "var(--texto)"
  return corDoTom(t as Tom)
}

const dinheiro = (v: number | null | undefined) => (valido(v) ? moeda(v) : ND)
const pct = (v: number | null | undefined, casas: number) => (valido(v) ? `${casasFixas(v, casas)}%` : ND)

function Nada() { return <span style={suave}>{ND}</span> }

function Menor({ children, cor }: { children: React.ReactNode; cor?: string }) {
  return <span className="block text-xs font-normal" style={{ color: cor ?? "var(--texto-suave)" }}>{children}</span>
}

function CelulaAtivo({ l }: { l: LinhaPosicao }) {
  return (
    <>
      <div className="font-semibold">
        {l.ticker}
        {l.tag && <span className="ml-1.5 rounded border px-1 text-[0.65rem] font-semibold" style={{ borderColor: "var(--borda)", ...suave }}>{l.tag}</span>}
      </div>
      {l.nome && <div className="max-w-48 truncate text-xs font-normal" style={suave} title={l.nome}>{l.nome}</div>}
    </>
  )
}

function Linha({ l, cor }: { l: LinhaPosicao; cor: string }) {
  return (
    <tr data-testid={`pos-${l.ticker}`} className="border-t" style={{ borderColor: "var(--borda)" }}>
      <th scope="row" className="sticky left-0 z-[1] px-3 py-2 text-left" style={{ background: "var(--cartao)" }}><CelulaAtivo l={l} /></th>
      <td className="px-3 py-2 text-right">{dinheiro(l.total_investido)}</td>
      <td className="px-3 py-2 text-right">{l.quantidade_texto}</td>
      <td className="px-3 py-2 text-right">{valido(l.dividendos_12m) ? moeda(l.dividendos_12m) : <Nada />}</td>
      <td className="px-3 py-2 text-right">
        {valido(l.preco_medio) ? moeda(l.preco_medio) : <Nada />}
        {valido(l.preco_medio) && valido(l.preco_medio_usd) && <Menor>US$ {casasFixas(l.preco_medio_usd, 2)}</Menor>}
      </td>
      <td className="px-3 py-2 text-right">
        {dinheiro(l.valor_mercado)}
        {l.rentab_texto && l.rentab_tom && <Menor cor={corDoTom(l.rentab_tom)}>{l.rentab_seta} {l.rentab_texto}</Menor>}
      </td>
      <td className="px-3 py-2 text-right">
        <div className="flex items-center justify-end gap-2">
          {pct(l.pct_patrimonio, 2)}
          <span aria-hidden className="inline-block h-1.5 w-14 rounded-full" style={{ background: "var(--borda)" }}>
            <span className="block h-1.5 rounded-full" style={{ width: `${valido(l.largura_peso) ? l.largura_peso : 0}%`, background: cor }} />
          </span>
        </div>
      </td>
      <td className="px-3 py-2 text-right">{valido(l.pct_setor) ? pct(l.pct_setor, 1) : <Nada />}<Menor>{l.setor}</Menor></td>
      <td className="px-3 py-2 text-center">
        {l.aporte_texto ? <>{l.aporte_texto}{l.aporte_nota && <Menor>{l.aporte_nota}</Menor>}</> : <Nada />}
      </td>
      <td className="px-3 py-2 text-left">
        {l.corretoras.length === 0 ? <Nada /> : l.corretoras.map((c) => (
          <span key={c} className="mr-1 inline-block rounded-md border px-2 py-0.5 text-xs font-semibold" style={{ borderColor: "var(--borda)" }}>{c}</span>
        ))}
      </td>
    </tr>
  )
}

function LinhaGrupo({ g }: { g: GrupoPosicoes }) {
  return (
    <tr data-testid={`grupo-${g.grupo}`} className="border-t font-bold" style={{ borderColor: "var(--borda)", background: "var(--cartao)" }}>
      <th scope="row" className="sticky left-0 z-[1] px-3 py-2.5 text-left uppercase tracking-wide"
          style={{ background: "var(--cartao)", boxShadow: `inset 3px 0 0 ${g.cor}` }}>
        <span className="inline-flex items-center gap-2 text-xs">
          <i aria-hidden className="inline-block h-2.5 w-2.5 rounded-sm" style={{ background: g.cor }} />
          {g.icone} {g.grupo}
          <span className="rounded-full border px-2 text-[0.68rem] font-semibold normal-case tracking-normal" style={{ borderColor: "var(--borda)", ...suave }}>{g.rotulo_n}</span>
        </span>
      </th>
      <td className="px-3 py-2.5 text-right">{dinheiro(g.total_investido)}</td>
      <td />
      <td className="px-3 py-2.5 text-right">{valido(g.dividendos_12m) ? moeda(g.dividendos_12m) : <Nada />}</td>
      <td />
      <td className="px-3 py-2.5 text-right">{dinheiro(g.valor_mercado)}</td>
      <td className="px-3 py-2.5 text-right">{pct(g.pct_patrimonio, 2)}</td>
      <td /><td /><td />
    </tr>
  )
}

function Tabela({ t }: { t: TabelaPosicoes }) {
  const { total } = t
  return (
    <div className="rounded-md border" style={{ background: "var(--cartao)", borderColor: "var(--borda)" }}>
      <div className="flex flex-wrap items-start justify-between gap-3 p-4">
        <div>
          <h3 className="font-semibold">{t.titulo}</h3>
          <p className="text-xs" style={suave}>{t.n_ativos} ativos em {t.n_tipos} {t.rotulo_tipos} · valor de mercado {dinheiro(total.valor_mercado)}</p>
        </div>
        <ul aria-label="Legenda por tipo" className="flex flex-wrap gap-2">
          {t.grupos.map((g) => (
            <li key={g.grupo} className="inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs" style={{ borderColor: "var(--borda)" }}>
              <i aria-hidden className="inline-block h-2 w-2 rounded-sm" style={{ background: g.cor }} />
              {g.grupo} <b>{pct(g.pct_patrimonio, 1)}</b>
            </li>
          ))}
        </ul>
      </div>
      <div className="max-h-[70vh] overflow-auto">
        <table className="w-full min-w-[60rem] border-collapse text-sm" aria-label={t.titulo}>
          <thead>
            <tr>
              {t.colunas.map((c, i) => (
                <th key={c.rotulo} scope="col" title={c.dica || undefined}
                    className={`sticky top-0 px-3 py-2 text-xs font-semibold ${alinhar[c.alinhamento]} ${i === 0 ? "left-0 z-[3]" : "z-[2]"}`}
                    style={{ background: "var(--cartao)", ...suave }}>
                  {c.rotulo}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {t.grupos.map((g) => [
              <LinhaGrupo key={`g-${g.grupo}`} g={g} />,
              ...g.linhas.map((l) => <Linha key={`${g.grupo}-${l.ticker}`} l={l} cor={g.cor} />),
            ])}
          </tbody>
          <tfoot>
            <tr data-testid="pos-total" className="border-t-2 font-extrabold" style={{ borderColor: "var(--borda)" }}>
              <th scope="row" className="sticky bottom-0 left-0 z-[3] px-3 py-3 text-left text-xs uppercase tracking-wide" style={{ background: "var(--cartao)" }}>
                {total.rotulo}
              </th>
              <td className="sticky bottom-0 z-[2] px-3 py-3 text-right" style={{ background: "var(--cartao)" }}>{dinheiro(total.total_investido)}</td>
              <td className="sticky bottom-0 z-[2]" style={{ background: "var(--cartao)" }} />
              <td className="sticky bottom-0 z-[2] px-3 py-3 text-right" style={{ background: "var(--cartao)" }}>{valido(total.dividendos_12m) ? moeda(total.dividendos_12m) : <Nada />}</td>
              <td className="sticky bottom-0 z-[2]" style={{ background: "var(--cartao)" }} />
              <td className="sticky bottom-0 z-[2] px-3 py-3 text-right" style={{ background: "var(--cartao)" }}>{dinheiro(total.valor_mercado)}</td>
              <td className="sticky bottom-0 z-[2] px-3 py-3 text-right" style={{ background: "var(--cartao)" }}>{pct(total.pct_patrimonio, 2)}</td>
              <td className="sticky bottom-0 z-[2]" style={{ background: "var(--cartao)" }} colSpan={3} />
            </tr>
          </tfoot>
        </table>
      </div>
      <p data-testid="pos-rodape" className="border-t px-4 py-3 text-xs leading-relaxed" style={{ borderColor: "var(--borda)", ...suave }}>
        {t.rodape.map(([neg, texto], i) => <span key={i}><b style={{ color: "var(--texto)" }}>{neg}</b>{texto}</span>)}
        {t.aviso_ausentes_texto && <> <b style={{ color: "var(--texto)" }}>{t.aviso_ausentes_texto[0]}</b>{t.aviso_ausentes_texto[1]}</>}
      </p>
    </div>
  )
}

function Card({ c }: { c: CardAtivo }) {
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
        {c.metricas.map((m, i) => (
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
    </div>
  )
}

function Cards({ classes }: { classes: ClasseCards[] }) {
  return (
    <div className="mt-4 space-y-6">
      {classes.map((k) => {
        const h = k.cabecalho
        return (
          <div key={h.nome} data-testid={`classe-${h.nome}`}>
            <div className="mb-2 flex flex-wrap items-baseline gap-x-3 border-l-4 pl-3" style={{ borderColor: h.cor }}>
              <h3 className="text-base font-extrabold">{h.nome}</h3>
              <span className="text-xs" style={suave}>
                {h.rotulo_n} · {h.valor_mercado_texto} · {h.pct_texto} da carteira ·{" "}
                <span style={{ color: corDoTomCard(h.tom) }}>Ret. s/ custo {h.seta} {h.retorno_texto}</span>
              </span>
            </div>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
              {k.cards.map((c) => <Card key={c.ticker} c={c} />)}
            </div>
          </div>
        )
      })}
    </div>
  )
}

function Conteudo({ p }: { p: PosicoesInvest }) {
  const [cards, gravar] = useFiltroUrl("cards", "", ["", "1"])
  if (!p.tem_posicoes || !p.tabela) return null
  return (
    <Secao titulo="🗂️ Posições da Carteira">
      <Avisos avisos={p.avisos} />
      <Tabela t={p.tabela} />
      <button type="button" aria-pressed={cards === "1"} onClick={() => gravar(cards === "1" ? "" : "1")}
              className="mt-4 rounded-md border px-3 py-1.5 text-sm"
              style={{ borderColor: cards === "1" ? "var(--cor-info)" : "var(--borda)", background: "var(--cartao)", color: "var(--texto)", fontWeight: cards === "1" ? 600 : 400 }}>
        Ver posições em cards, por classe
      </button>
      {cards === "1" && <Cards classes={p.classes} />}
      <DetalhesTecnicos detalhes={p.detalhes} />
    </Secao>
  )
}

/** Análise › Visão Geral: Posições da Carteira (`views/investimentos.py`; tabela por tipo e cards por classe). */
export function AnalisePosicoes() {
  return <CarregaDados buscar={buscarAnalisePosicoes}>{(p) => <Conteudo p={p} />}</CarregaDados>
}
