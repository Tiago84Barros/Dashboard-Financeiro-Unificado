import { useState, type ReactNode } from "react"
import { Avisos } from "@/kit/Avisos"
import { CarregaDados } from "@/kit/CarregaDados"
import { useFiltroUrl } from "@/kit/Filtros"
import { GraficoBarras } from "@/kit/GraficoBarras"
import { GraficoLinha } from "@/kit/GraficoLinha"
import { KpiCard } from "@/kit/KpiCard"
import { Secao } from "@/kit/Secao"
import { Tabela, type Coluna } from "@/kit/Tabela"
import { casasFixas, moeda } from "@/lib/format"
import { buscarHistorico, buscarProventosAtivo } from "./api"
import { EditorPosicaoAnterior } from "./EditorPosicaoAnterior"
import type { BasePorAtivo, EvolucaoHist, HistoricoInvest, PontoSnapshot, PosicaoAnterior, ProventosAtivo, ResumoProventos } from "./tipos"
import { valorKpi } from "./valorKpi"

const suave = { color: "var(--texto-suave)" }
const avisosSemDestaque = new Set([
  "tela.investimentos.vendas_sem_custo_pre_extrato",
  "tela.investimentos.valor_investido_sem_custo_em_fotos",
])
const estiloCampo = { borderColor: "var(--borda)", background: "var(--cartao)", color: "var(--texto)" } as const

interface Opcao { valor: string; rotulo: string; desabilitada?: boolean }

/** Grupo de botões de escolha única (o valor vai para a URL pelo chamador). */
function Botoes({ rotulo, opcoes, valor, aoEscolher }: { rotulo: string; opcoes: Opcao[]; valor: string; aoEscolher: (v: string) => void }) {
  return (
    <div role="group" aria-label={rotulo} className="flex flex-wrap items-center gap-1">
      <span className="mr-1 text-xs" style={suave}>{rotulo}</span>
      {opcoes.map((o) => (
        <button key={o.valor} type="button" aria-pressed={o.valor === valor} disabled={o.desabilitada}
                onClick={() => aoEscolher(o.valor)}
                className="rounded-md border px-2.5 py-1 text-sm disabled:opacity-50"
                style={{ ...estiloCampo, ...(o.valor === valor ? { borderColor: "var(--cor-info)", fontWeight: 600 } : {}) }}>
          {o.rotulo}
        </button>
      ))}
    </div>
  )
}

function Detalhe({ texto }: { texto: string | string[] }) {
  const textos = (Array.isArray(texto) ? texto : [texto]).filter(Boolean)
  if (textos.length === 0) return null
  return (
    <details className="mt-2 text-xs" style={suave}>
      <summary className="cursor-pointer">Detalhe técnico</summary>
      {textos.map((t) => <p key={t} className="mt-1">{t}</p>)}
    </details>
  )
}

/** Cartões repartindo a largura toda da seção: cada coluna tem no mínimo 13rem e
 * as colunas de uma linha crescem por igual até ocupar a tela de ponta a ponta. */
const GRADE_CARTOES = "grid gap-3 grid-cols-[repeat(auto-fit,minmax(13rem,1fr))]"

// ── Evolução Patrimonial ──

const COLUNAS_PERIODO: Coluna<PontoSnapshot>[] = [
  { chave: "rotulo", rotulo: "Período", valor: (l) => l.rotulo },
  { chave: "mercado", rotulo: "Valor de mercado", valor: (l) => l.mercado, alinhar: "dir", formatar: (v) => moeda(v as number) },
]

function PosicaoAnteriorBloco({ p, children }: { p: PosicaoAnterior; children?: ReactNode }) {
  const colunas: Coluna<PosicaoAnterior["pendentes"][number]>[] = [
    { chave: "ativo", rotulo: "Ativo", valor: (l) => l.ativo },
    { chave: "quantidade", rotulo: "Quantidade vendida", valor: (l) => l.quantidade, alinhar: "dir", formatar: (v) => casasFixas(v as number, 0) },
    { chave: "valor", rotulo: "Valor vendido", valor: (l) => l.valor, alinhar: "dir", formatar: (v) => moeda(v as number) },
    { chave: "primeira_venda", rotulo: "Primeira venda", valor: (l) => l.primeira_venda },
  ]
  return (
    <details className="mt-4 text-sm">
      <summary className="cursor-pointer font-semibold">Informar custos de compra</summary>
      <p className="mt-2">{p.explicacao}</p>
      {p.pendentes.length > 0 && (
        <div className="mt-2">
          <Tabela rotulo="Ativos sem custo antes do extrato" colunas={colunas} linhas={p.pendentes} idLinha={(l) => l.ativo} />
          <p className="mt-1 text-xs" style={suave}>{p.nota_pendentes}</p>
        </div>
      )}
      {p.declarados.length > 0 && (
        <ul aria-label="Posições declaradas" className="mt-2 list-disc pl-5">
          {p.declarados.map((d) => (
            <li key={d.ativo}>
              {d.ativo}: {casasFixas(d.quantidade, 0)} un., custo total {moeda(d.custo_total)}{d.nota ? ` · ${d.nota}` : ""}
            </li>
          ))}
        </ul>
      )}
      {children}
    </details>
  )
}

function Evolucao({ e }: { e: EvolucaoHist }) {
  const [periodo, gravar] = useFiltroUrl("periodo_evolucao", "Anos", ["Anos", "12 M", "Tudo"])
  const titulo = "📈 Evolução Patrimonial"
  const subtitulo = "Valor de mercado, custo e ganho total com proventos — histórico completo"
  if (e.vazio) {
    return <Secao titulo={titulo} subtitulo={subtitulo}><p className="text-sm" style={suave}>{e.vazio}</p></Secao>
  }
  const pontos = e.periodos[periodo] ?? []
  const linhas = [...pontos].reverse()
  return (
    <Secao titulo={titulo} subtitulo={subtitulo}>
      <div className={GRADE_CARTOES} data-testid="evolucao-cartoes">
        {e.cartoes.map((k, i) => (
          <KpiCard key={k.id} id={`hist-${k.id}`} titulo={k.titulo} valor={valorKpi(k)} detalhe={k.detalhe} tom={k.tom} atrasoMs={i * 40} />
        ))}
      </div>
      {e.parcelas && (
        <>
          <div className={`mt-3 ${GRADE_CARTOES}`} data-testid="evolucao-parcelas">
            {e.parcelas.parcelas.map((p, i) => (
              <KpiCard key={p.id} id={`hist-${p.id}`} titulo={p.titulo} valor={p.valor === null ? "—" : moeda(p.valor)}
                       detalhe={p.detalhe} tom={p.tom} atrasoMs={i * 40} />
            ))}
          </div>
          <p className="mt-2 text-xs" style={suave}>{e.parcelas.legenda}</p>
          <Detalhe texto={e.parcelas.metodologia.texto} />
        </>
      )}
      <div className="mt-4">
        <Botoes rotulo="Período" valor={periodo} aoEscolher={gravar}
                opcoes={["Anos", "12 M", "Tudo"].map((v) => ({ valor: v, rotulo: v }))} />
      </div>
      <div className="mt-3 grid gap-4 lg:grid-cols-[2fr_1fr]">
        <GraficoLinha rotulo="Evolução patrimonial" dados={pontos.map((p) => ({ ...p }))} categoria="rotulo"
                      series={[{ chave: "mercado", nome: "Valor de Mercado" }, { chave: "investido", nome: "Valor Investido", pontos: true }]}
                      extrasTooltip={[{ chave: "proventos", nome: "Proventos acumulados" }]} />
        <Tabela rotulo="Valor de mercado por período" colunas={COLUNAS_PERIODO} linhas={linhas} idLinha={(l) => l.rotulo} alturaMax={300} />
      </div>
      {/* Sob o gráfico não fica letra miúda solta: a legenda do crescimento e a
          procedência dividem o mesmo "Detalhe técnico", fechado. */}
      <Detalhe texto={[e.legenda_crescimento, e.procedencia?.texto ?? ""]} />
      {e.avisos.map((a) => {
        const destacar = !avisosSemDestaque.has(a.codigo)
        if (!destacar && !a.legenda) return null
        return (
          <div key={a.codigo + a.texto}>
            {destacar && <Avisos avisos={[a.texto]} />}
            {a.legenda && <p className="mt-1 text-xs" style={suave}>{a.legenda}</p>}
          </div>
        )
      })}
      {e.posicao_anterior && <EditorPosicaoAnterior inicial={e.posicao_anterior} Bloco={PosicaoAnteriorBloco} />}
    </Secao>
  )
}

// ── Proventos ──

function Proventos({ h }: { h: HistoricoInvest["proventos"] }) {
  const [visao, gravar] = useFiltroUrl("visao_proventos", "Mensal", ["Mensal", "Anual"])
  const r: ResumoProventos | null = visao === "Mensal" ? h.mensal : h.anual
  return (
    <Secao titulo="💵 Proventos" subtitulo="Dividendos e rendimentos recebidos">
      <Botoes rotulo="Visão" valor={visao} aoEscolher={gravar}
              opcoes={[{ valor: "Mensal", rotulo: "Mensal" }, { valor: "Anual", rotulo: "Anual" }]} />
      {r === null ? (
        <p className="mt-3 text-sm" style={suave}>{h.vazio}</p>
      ) : (
        <div className="mt-3">
          <GraficoBarras rotulo="Proventos recebidos" dados={r.serie.map((p) => ({ ...p }))} categoria="rotulo"
                         series={[{ chave: "total", nome: "Proventos", cor: "var(--cor-alerta)" }]}
                         referencia={r.media !== null && r.rotulo_media ? { valor: r.media, rotulo: r.rotulo_media } : undefined} />
          {visao === "Anual" ? (
            <>
              <p className="mt-2 text-right text-sm font-semibold">Total no período: {moeda(r.total)}</p>
              <p className="mt-1 text-xs" style={suave}>{r.resumo}</p>
            </>
          ) : (
            <p className="mt-2 text-sm"><span className="font-semibold">Total no período: {moeda(r.total)}</span> · <span style={suave}>{r.resumo}</span></p>
          )}
        </div>
      )}
    </Secao>
  )
}

// ── Proventos por ativo ──

const PADRAO_PERIODO = "Todo o histórico"
const LIMPO = "-"

/** A lista de ativos fica fechada: a tela mostra os que estão no gráfico e o
 *  usuário abre a lista só para escolher outros. */
function ListaAtivos({ opcoes, marcados, aoMudar }: { opcoes: string[]; marcados: string[]; aoMudar: (n: string[]) => void }) {
  const [aberta, setAberta] = useState(false)
  return (
    <div className="min-w-0 flex-1">
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <span className="text-xs" style={suave}>No gráfico:</span>
        <span>{marcados.length === 0 ? "nenhum ativo"
          : marcados.length === opcoes.length ? `todos os pagadores (${opcoes.length})`
          : marcados.join(", ")}</span>
        <button type="button" aria-expanded={aberta} aria-controls="lista-ativos-prov" onClick={() => setAberta(!aberta)}
                className="rounded-md border px-2.5 py-1 text-sm" style={estiloCampo}>
          {aberta ? "Fechar a lista" : `Escolher ativos (${marcados.length} de ${opcoes.length})`}
        </button>
      </div>
      {aberta && (
    <fieldset id="lista-ativos-prov" className="mt-2 min-w-0">
      <legend className="text-xs" style={suave}>Ativos</legend>
      <div className="mb-1 flex gap-2 text-xs">
        <button type="button" className="rounded-md border px-2 py-0.5" style={estiloCampo}
                disabled={marcados.length === opcoes.length} onClick={() => aoMudar([...opcoes])}>Marcar todos</button>
        <button type="button" className="rounded-md border px-2 py-0.5" style={estiloCampo}
                disabled={marcados.length === 0} onClick={() => aoMudar([])}>Desmarcar todos</button>
      </div>
      <div className="flex max-h-28 flex-wrap gap-x-3 gap-y-1 overflow-auto text-sm">
        {opcoes.map((t) => (
          <label key={t} className="flex items-center gap-1">
            <input type="checkbox" checked={marcados.includes(t)}
                   onChange={(ev) => aoMudar(ev.target.checked ? opcoes.filter((o) => marcados.includes(o) || o === t) : marcados.filter((m) => m !== t))} />
            {t}
          </label>
        ))}
      </div>
    </fieldset>
      )}
    </div>
  )
}

function Resultado({ d, tipoGrafico }: { d: ProventosAtivo; tipoGrafico: string }) {
  if (d.vazio) return <p className="mt-3 text-sm" style={suave}>{d.vazio}</p>
  const dados = d.periodos.map((p, i) => {
    const linha: Record<string, number | string | null> = { periodo: p }
    for (const s of d.series) linha[s.ticker] = s.valores[i] ?? null
    return linha
  })
  const series = d.series.map((s) => ({ chave: s.ticker, nome: s.ticker, cor: s.cor }))
  const colunas: Coluna<ProventosAtivo["ranking"][number]>[] = [
    { chave: "ativo", rotulo: "Ativo", valor: (l) => l.ativo },
    { chave: "total", rotulo: "Total", valor: (l) => l.total, alinhar: "dir", formatar: (v) => moeda(v as number) },
    { chave: "pct", rotulo: "% do selecionado", valor: (l) => l.pct, alinhar: "dir", formatar: (v) => casasFixas(v as number, 1) + "%" },
    { chave: "media", rotulo: d.rotulo_media, valor: (l) => l.media, alinhar: "dir", formatar: (v) => moeda(v as number) },
    { chave: "rentabilidade", rotulo: d.rotulo_rentabilidade, valor: (l) => l.rentabilidade, alinhar: "dir", formatar: (v) => (v === null ? "—" : casasFixas(v as number, 1) + "%") },
    { chave: "pagos", rotulo: "Períodos com pagamento", valor: (l) => l.pagos, alinhar: "dir" },
  ]
  return (
    <div className="mt-3">
      {tipoGrafico === "linhas" ? (
        <GraficoLinha rotulo="Proventos por ativo" dados={dados} categoria="periodo" series={series} legendaCompacta />
      ) : (
        <GraficoBarras rotulo="Proventos por ativo" dados={dados} categoria="periodo" series={series} empilhado={tipoGrafico === "empilhado"} legendaCompacta />
      )}
      <p className="mt-2 text-xs" style={suave}>{d.legenda}</p>
      {/* A tabela por ativo fica fechada: o gráfico já mostra a comparação e a
          tabela abre só quando o usuário quer ver os números. */}
      {d.ranking.length > 0 && (
        <details className="mt-3 rounded-xl border p-3" style={{ borderColor: "var(--borda)" }}>
          <summary className="cursor-pointer text-sm font-semibold">Ver tabela por ativo ({d.ranking.length})</summary>
          <div className="mt-3">
            <Tabela rotulo="Ranking dos pagadores" colunas={colunas} linhas={d.ranking} idLinha={(l) => l.ativo} />
          </div>
        </details>
      )}
    </div>
  )
}

function ProventosPorAtivo({ base, avisosAba }: { base: BasePorAtivo; avisosAba: string[] }) {
  const [situacao, gravarSituacao] = useFiltroUrl("situacao_prov", "Todos", base.situacoes)
  const periodos = [PADRAO_PERIODO, ...base.anos.map(String)]
  // Abre no ano mais recente com provento (o ano corrente, quando já pagou algo);
  // "Todo o histórico" segue na lista.
  const anoPadrao = base.anos.length > 0 ? String(Math.max(...base.anos)) : PADRAO_PERIODO
  const [periodo, gravarPeriodo] = useFiltroUrl("periodo_prov", anoPadrao, periodos)
  const [agrupUrl, gravarAgrup] = useFiltroUrl("agrup_prov", "Anual", ["Anual", "Mensal"])
  const [grafico, gravarGrafico] = useFiltroUrl("grafico_prov", "lado", ["lado", "empilhado", "linhas"])
  // "" = nunca mexeu (a API usa todos os pagadores); "-" = o usuário limpou tudo; senão, a lista.
  const [ativosUrl, gravarAtivos] = useFiltroUrl("ativos_prov", "")

  // A API recebe a situação da URL como está: ela nomeia a falha e cai em Todos sozinha.
  // O botão marcado e as opções seguem o que a API de fato usa.
  const situacaoExibida = base.carteira_indisponivel && situacao !== "Todos" ? "Todos" : situacao
  const opcoes = base.opcoes[situacaoExibida] ?? []
  const anoEscolhido = periodo !== PADRAO_PERIODO
  const agrup = anoEscolhido ? "Mensal" : agrupUrl
  const ativos: string[] | null = ativosUrl === "" ? null : ativosUrl === LIMPO ? [] : ativosUrl.split(",")
  const marcados = (ativos ?? opcoes).filter((t) => opcoes.includes(t))
  const mudarAtivos = (n: string[]) => gravarAtivos(n.length === 0 ? LIMPO : n.join(","))

  const titulo = "🏦 Proventos por ativo"
  const subtitulo = "Compare os pagadores ao longo do histórico ou dentro de um ano"
  if (base.vazio) {
    return <Secao titulo={titulo} subtitulo={subtitulo}><p className="text-sm" style={suave}>{base.vazio}</p></Secao>
  }
  const filtros = { situacao, periodo, agrup, ativos: ativos === null ? null : marcados }
  return (
    <Secao titulo={titulo} subtitulo={subtitulo}>
      <details className="mt-4 rounded-xl border p-4" style={{ borderColor: "var(--borda)", background: "var(--cartao)" }}>
        <summary className="cursor-pointer text-sm font-semibold">Opções de exibição</summary>
        <div className="mt-4 space-y-4">
        <div className="grid gap-4 lg:grid-cols-[minmax(0,2fr)_minmax(11rem,1fr)_minmax(0,1fr)]">
        <div className="[&_[role=group]>span]:w-full [&_[role=group]>span]:mb-1">
        <Botoes rotulo="Situação" valor={situacaoExibida} aoEscolher={gravarSituacao}
                opcoes={base.situacoes.map((s) => ({ valor: s, rotulo: s, desabilitada: base.carteira_indisponivel && s !== "Todos" }))} />
        </div>
        <label className="flex flex-col gap-1 text-xs" style={suave}>
          Período
          <select value={periodo} onChange={(ev) => gravarPeriodo(ev.target.value)} className="rounded-md border px-2 py-1.5 text-sm" style={estiloCampo}>
            {periodos.map((p) => <option key={p} value={p}>{p}</option>)}
          </select>
        </label>
        <div className="[&_[role=group]>span]:w-full [&_[role=group]>span]:mb-1">
        <Botoes rotulo="Agrupar" valor={agrup} aoEscolher={gravarAgrup}
                opcoes={[{ valor: "Anual", rotulo: "Anual", desabilitada: anoEscolhido }, { valor: "Mensal", rotulo: "Mensal" }]} />
        </div>
        </div>
        <div className="border-t pt-3" style={{ borderColor: "var(--borda)" }}>
        <Botoes rotulo="Gráfico" valor={grafico} aoEscolher={gravarGrafico}
                opcoes={[{ valor: "lado", rotulo: "Barras lado a lado" }, { valor: "empilhado", rotulo: "Barras empilhadas" }, { valor: "linhas", rotulo: "Linhas" }]} />
        </div>
        <div className="border-t pt-3" style={{ borderColor: "var(--borda)" }}>
        <ListaAtivos opcoes={opcoes} marcados={marcados} aoMudar={mudarAtivos} />
        </div>
      </div>
      </details>
      <CarregaDados discreto buscar={() => buscarProventosAtivo(filtros)} chave={JSON.stringify(filtros)}>
        {(d) => (
          <>
            {d.aviso && (
              <div role="note">
                {d.aviso.texto && <Avisos avisos={[d.aviso.texto]} />}
                {d.aviso.legenda && <p className="mt-1 text-xs" style={suave}>{d.aviso.legenda}</p>}
              </div>
            )}
            <Avisos avisos={d.avisos.filter((a) => !avisosAba.includes(a))} />
            <Resultado d={d} tipoGrafico={grafico} />
          </>
        )}
      </CarregaDados>
    </Secao>
  )
}

function Conteudo({ h }: { h: HistoricoInvest }) {
  return (
    <>
      <Evolucao e={h.evolucao} />
      <Proventos h={h.proventos} />
      <ProventosPorAtivo base={h.por_ativo_base} avisosAba={h.avisos} />
      <Avisos avisos={h.avisos} />
    </>
  )
}

/** Aba Histórico de Investimentos: evolução, proventos, proventos por ativo, risco e atribuição (só leitura). */
export function Historico() {
  return <CarregaDados buscar={buscarHistorico}>{(h) => <Conteudo h={h} />}</CarregaDados>
}
