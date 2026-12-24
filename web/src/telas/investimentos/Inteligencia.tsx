import { type ReactNode, useState } from "react"
import { Avisos } from "@/kit/Avisos"
import { CarregaDados } from "@/kit/CarregaDados"
import { buscarInteligencia } from "./api"
import { Confronto } from "./Confronto"
import { VisaoGeral } from "./VisaoGeral"
import { AnaliseDetalhada } from "./AnaliseDetalhada"
import { Estrategia } from "./Estrategia"
import { DetalhesTecnicos } from "@/kit/DetalhesTecnicos"
import { BarraMeta, Certeza, Dimensoes, Estatisticas, Paineis, Panorama, Sinal, type PainelAtivo } from "./InteligenciaVisual"
import { Recolhivel } from "@/kit/Recolhivel"
import type { AtivoIA, BlocoIA, CartaoIA, GrupoIA, IdCartaoIA, InteligenciaPayload, ManchetIA, MetricaIA, OnboardingIA, TomIA } from "./tipos"

// A tela só desenha os blocos que a API manda (core.inteligencia_ativos_tela): nenhuma regra de
// decisão, peso ou leitura mora aqui. Texto sempre como texto: nada de HTML vindo da API.

const suave = { color: "var(--texto-suave)" } as const
const borda = { borderColor: "var(--borda)" } as const
const COR_TOM: Record<TomIA, string> = {
  bom: "var(--cor-positivo)", normal: "var(--texto)", atencao: "var(--cor-alerta)",
  ruim: "var(--cor-negativo)", mudo: "var(--texto-suave)",
}
const TITULO_TECNICO = "Ver a análise técnica completa"

/** Só http(s) vira link (a API já filtra; a web confere de novo). */
const linkSeguro = (url: string | null) => (url && /^https?:\/\//i.test(url) ? url : null)

function Info({ texto }: { texto: string }) {
  return (
    <p role="status" className="rounded-md border px-3 py-2 text-sm"
       style={{ ...borda, color: "var(--cor-info)" }}>ℹ️ {texto}</p>
  )
}

function Lista({ itens }: { itens: string[] }) {
  return <ul className="list-disc space-y-1 pl-5 text-sm">{itens.map((t, i) => <li key={i}>{t}</li>)}</ul>
}

function Manchete({ m }: { m: ManchetIA }) {
  const url = linkSeguro(m.url)
  return (
    <li className="text-sm">
      <div className="text-xs" style={suave}>{m.meta}</div>
      {url
        ? <a href={url} target="_blank" rel="noopener noreferrer" className="underline-offset-2 hover:underline"
             style={{ color: "var(--cor-info)" }}>{m.titulo}</a>
        : <span>{m.titulo}</span>}
    </li>
  )
}

/** Régua da métrica: o ativo (ponto cheio), os pares (vazados) e o típico dos pares (traço). Sem lado bom nem ruim. */
function Regua({ mt }: { mt: MetricaIA }) {
  return (
    <div className="relative mx-1.5 mb-2.5 mt-3.5 h-1.5 rounded" style={{ background: "var(--borda)" }} aria-hidden="true">
      {mt.mediana_pos !== null && (
        <div title="Típico dos pares" className="absolute -top-1 h-3.5 w-0.5 -ml-px opacity-55"
             style={{ left: `${mt.mediana_pos}%`, background: "var(--texto)" }} />
      )}
      {mt.pontos.map((pt) => {
        const tam = pt.eh_ativo ? 12 : 9
        return (
          <div key={`${pt.ticker}-${pt.eh_ativo}`} title={`${pt.ticker}: ${pt.texto}`} data-testid={pt.eh_ativo ? "ponto-ativo" : "ponto-par"}
               className="absolute rounded-full"
               style={{ left: `${pt.posicao}%`, top: 3 - tam / 2, width: tam, height: tam, marginLeft: -tam / 2,
                        background: pt.eh_ativo ? "var(--cor-info)" : "var(--cartao)",
                        border: `2px solid ${pt.eh_ativo ? "var(--cartao)" : "var(--texto-suave)"}` }} />
        )
      })}
    </div>
  )
}

function Metrica({ mt, comparar }: { mt: MetricaIA; comparar: boolean }) {
  return (
    <div className="rounded-md border p-3" style={borda} title={mt.leitura}>
      <div className="flex items-baseline justify-between gap-2">
        <span className="text-sm">{mt.rotulo}</span>
        <b className="tabular-nums">{mt.texto_ativo}</b>
      </div>
      {comparar && <Regua mt={mt} />}
      {mt.posicao && <div className="text-xs" style={suave}>{mt.posicao}</div>}
    </div>
  )
}

/** As réguas à vista; o significado e o valor de cada par, num botão. */
function Metricas({ itens, comparar }: { itens: MetricaIA[]; comparar: boolean }) {
  return (
    <div>
      <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">{itens.map((mt) => <Metrica key={mt.rotulo} mt={mt} comparar={comparar} />)}</div>
      <Recolhivel>
        <dl className="grid gap-3 text-xs sm:grid-cols-2 lg:grid-cols-3">
          {itens.map((mt) => (
            <div key={mt.rotulo}>
              <dt className="font-semibold">{mt.rotulo}: <span className="tabular-nums">{mt.texto_ativo}</span></dt>
              {[mt.o_que_mede, mt.referencia, mt.tipico, mt.pares].filter(Boolean).map((t, i) => <dd key={i} className="tabular-nums" style={suave}>{t}</dd>)}
            </div>
          ))}
        </dl>
      </Recolhivel>
    </div>
  )
}

export function Bloco({ b }: { b: BlocoIA }): ReactNode {
  switch (b.tipo) {
    case "titulo": return <h5 className="pt-1 text-sm font-semibold">{b.texto}</h5>
    case "nota": return <p className="text-xs" style={suave}>{b.texto}</p>
    case "vazio": return <p className="text-sm italic" style={suave}>{b.texto}</p>
    case "paragrafos":
      return <div className="space-y-1.5">{b.itens.map((t, i) => <p key={i} className={b.lead ? "text-base" : "text-sm"}>{t}</p>)}</div>
    case "lista": return <Lista itens={b.itens} />
    case "pesos":
      return (
        <ul className="space-y-1 text-sm">
          {b.itens.map((p, i) => (
            <li key={i}>
              {p.rotulo && <b style={{ color: p.rotulo === "A favor" ? "var(--cor-positivo)" : "var(--cor-negativo)" }}>{p.rotulo}: </b>}
              {p.texto}
            </li>
          ))}
        </ul>
      )
    case "leituras":
      return (
        <div className="grid gap-2 sm:grid-cols-2">
          {b.itens.map((lt) => (
            <div key={lt.rotulo} className="rounded-md border p-2.5" style={borda}>
              <div className="text-xs" style={suave}>{lt.rotulo}</div>
              <div className="text-sm font-semibold" style={{ color: COR_TOM[lt.tom] }}>{lt.leitura}</div>
              {lt.frases.map((f, i) => <p key={i} className="mt-1 text-xs">{f}</p>)}
            </div>
          ))}
        </div>
      )
    case "alertas":
      return (
        <ul className="space-y-1.5">
          {b.itens.map((al, i) => (
            <li key={i} role="note" className="rounded-md border px-3 py-2 text-sm"
                style={{ borderColor: al.critico ? "var(--cor-negativo)" : "var(--cor-alerta)" }}>
              {al.rotulo && <b>{al.rotulo}: </b>}{al.texto}
            </li>
          ))}
        </ul>
      )
    case "dimensoes":
      return (
        <div className="grid gap-2 sm:grid-cols-2">
          {b.itens.map((dm) => (
            <div key={dm.rotulo} className="rounded-md border p-2.5" style={borda}>
              <div className="flex items-baseline justify-between gap-2">
                <span className="text-sm font-semibold">{dm.rotulo}</span>
                <span className="text-sm font-semibold" style={{ color: COR_TOM[dm.tom] }}>{dm.leitura}</span>
              </div>
              {dm.contagem && <div className="text-xs" style={suave}>{dm.contagem}</div>}
              {dm.criterios.length > 0 && (
                <ul className="mt-1 space-y-0.5 text-xs">
                  {dm.criterios.map((c, i) => (
                    <li key={i}><b style={{ color: COR_TOM[c.tom] }}>{c.sinal}</b> {c.texto}</li>
                  ))}
                </ul>
              )}
            </div>
          ))}
        </div>
      )
    case "trocas":
      return (
        <div className="space-y-2">
          {b.itens.map((t) => (
            <div key={t.ticker} className="rounded-md border p-2.5 text-sm" style={borda}>
              <div><b>{t.ticker}</b>{t.nome && <span style={suave}> · {t.nome}</span>}</div>
              <p className="text-xs" style={suave}>{t.apresentacao}</p>
              <ul className="mt-1 space-y-0.5 text-xs">
                {t.vantagens.map((v, i) => <li key={`v${i}`}><b style={{ color: "var(--cor-positivo)" }}>✓</b> {v}</li>)}
                {t.desvantagens.map((v, i) => <li key={`d${i}`}><b style={{ color: "var(--cor-negativo)" }}>✗</b> {v}</li>)}
              </ul>
              <p className="mt-1">{t.conclusao}</p>
            </div>
          ))}
        </div>
      )
    case "legenda":
      return (
        <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs" style={suave}>
          {b.itens.map((x) => (
            <span key={x.ticker}>
              <span aria-hidden="true">{x.ativo ? "● " : "○ "}</span>
              <b style={x.ativo ? { color: "var(--texto)" } : undefined}>{x.ticker}</b>{x.nome ? ` ${x.nome}` : ""}
            </span>
          ))}
          {b.tipico && <span><span aria-hidden="true">┃ </span>{b.tipico}</span>}
        </div>
      )
    case "metricas": return <Metricas itens={b.itens} comparar={b.comparar} />
    case "rotulados":
      return (
        <ul className="space-y-1 text-sm">
          {b.itens.map((x) => (
            <li key={x.rotulo}><b>{x.rotulo}</b> {x.texto}{x.extra && <span style={suave}> {x.extra}</span>}</li>
          ))}
        </ul>
      )
    case "manchetes": return <ul className="space-y-2">{b.itens.map((m, i) => <Manchete key={i} m={m} />)}</ul>
    case "documentos":
      return (
        <ul className="space-y-2">
          {b.itens.map((d, i) => (
            <li key={i} className="text-sm">
              <div className="text-xs" style={suave}>{d.meta}</div>
              <div className="font-medium">{d.titulo}</div>
              {d.frases.length > 0 && <Lista itens={d.frases} />}
            </li>
          ))}
        </ul>
      )
    case "macro":
      return <Estatisticas itens={b.itens.map((x) => ({ rotulo: x.rotulo, valor: x.valor, destaque: x.destaque, direcao: x.tendencia,
                                                        explica: x.porque, alerta: x.divergente }))} />
    case "cenario":
      return <Estatisticas itens={b.itens.map((x) => ({ rotulo: x.rotulo, valor: x.valor, destaque: x.destaque, direcao: x.seta,
                                                        explica: x.o_que_e }))} />
  }
}

function Cartao({ c }: { c: CartaoIA }) {
  return (
    <div className="space-y-2 rounded-lg border p-3" data-aviso={c.aviso || undefined}
         style={{ borderColor: c.aviso ? "var(--cor-alerta)" : "var(--borda)", background: "var(--cartao)" }}>
      {c.blocos.map((b, i) => <Bloco key={i} b={b} />)}
    </div>
  )
}

const ROTULO_PAINEL: Record<IdCartaoIA, string> = {
  conferir: "Vale conferir", explicacao: "Entenda a sugestão", trocas: "Por qual trocar", pares: "Empresas parecidas",
  papel: "Por que você tem", noticias: "Notícias", relatorios: "Documentos", macro: "Economia",
}

function paineisDoAtivo(a: AtivoIA): PainelAtivo[] {
  const itens = a.cartoes.map((c, i): PainelAtivo => ({
    id: `${c.id ?? "cartao"}-${i}`, rotulo: c.id ? ROTULO_PAINEL[c.id] : "Mais", alerta: c.id === "conferir",
    conteudo: () => <Cartao c={c} />,
  }))
  // O que pede atenção vem primeiro.
  itens.sort((x, y) => Number(y.alerta ?? false) - Number(x.alerta ?? false))
  itens.push({ id: "tecnico", rotulo: TITULO_TECNICO,
               conteudo: () => <div className="space-y-3">{a.tecnico.map((c, i) => <Cartao key={i} c={c} />)}</div> })
  return itens
}

const COLUNAS = "grid grid-cols-[1fr_auto] items-center gap-x-4 gap-y-2 md:grid-cols-[9rem_1fr_8rem_9rem_10.5rem]"

function Ativo({ a, max }: { a: AtivoIA; max: number }) {
  const [aberto, setAberto] = useState(false)
  const v = a.visual
  const [hoje, ideal, fazer, certeza] = a.posicao
  return (
    <details className="border-t first:border-t-0" style={borda} data-testid={`ativo-${a.ticker}`} onToggle={(e) => setAberto(e.currentTarget.open)}>
      <summary aria-label={a.rotulo} className={`cursor-pointer px-3 py-3 text-sm ${COLUNAS}`}>
        <span className="min-w-0 truncate" title={a.nome ?? undefined}>
          <span aria-hidden="true" className="mr-1.5 inline-block text-xs" style={suave}>{aberto ? "▾" : "▸"}</span><b>{a.ticker}</b>
        </span>
        <span className="order-last col-span-2 md:order-none md:col-span-1">
          {v.peso !== null && <BarraMeta peso={v.peso} meta={v.ideal} max={max} rotulo={`Pesa ${hoje.valor}, ideal ${ideal.valor}`} />}
        </span>
        <span className="hidden text-right tabular-nums md:block"><b>{hoje.valor}</b> <span className="text-xs" style={suave}>/ {ideal.valor}</span></span>
        <span className="hidden grid-cols-3 md:grid">{v.dimensoes.map((d) => <Sinal key={d.chave} d={d} />)}</span>
        <span className="justify-self-end rounded-full border px-2.5 py-0.5 text-xs font-semibold" style={{ borderColor: "var(--cor-info)", color: "var(--cor-info)" }}>{a.decisao_rotulo}</span>
      </summary>
      {aberto && (
        <div className="space-y-4 px-3 pb-4 pt-1">
          <div className="flex flex-wrap items-start justify-between gap-x-8 gap-y-3">
            <div className="max-w-prose space-y-1">
              {v.porque.map((t, i) => <p key={i} className={i === 0 ? "text-base font-medium" : "text-sm"}>{t}</p>)}
              {v.pratica.map((t, i) => <p key={i} className="text-sm"><span aria-hidden="true" style={{ color: "var(--cor-info)" }}>→ </span>{t}</p>)}
            </div>
            <div className="space-y-1.5 text-xs">
              <div className="tabular-nums"><b className="text-sm">{hoje.detalhe}</b> {ideal.detalhe && <span style={suave}>· {ideal.detalhe}</span>}</div>
              <div><b>{fazer.valor}</b>{fazer.detalhe && <span style={suave}> · {fazer.detalhe}</span>}</div>
              <Certeza nivel={v.certeza} texto={certeza.valor} />
              {certeza.detalhe && <div style={suave}>{certeza.detalhe}</div>}
            </div>
          </div>
          <Dimensoes v={v} />
          <Paineis itens={paineisDoAtivo(a)} />
        </div>
      )}
    </details>
  )
}

/** Os ativos de uma classe: a lista já é o gráfico (barra = hoje, traço = ideal), na mesma escala. */
function ListaAtivos({ ativos }: { ativos: AtivoIA[] }) {
  const max = Math.max(...ativos.flatMap((a) => [a.visual.peso ?? 0, a.visual.ideal ?? 0]), 0) * 1.05
  return (
    <div className="rounded-lg border" style={{ ...borda, background: "var(--cartao)" }}>
      <div aria-hidden="true" className={`hidden border-b px-3 py-2 text-xs md:grid ${COLUNAS}`} style={{ ...borda, ...suave }}>
        <span>Ativo</span><span>Peso hoje (barra) e ideal (traço)</span><span className="text-right">Hoje / ideal</span>
        <span className="grid grid-cols-3 text-center"><span>Saúde</span><span>Preço</span><span>Bolsa</span></span><span className="text-right">O que fazer</span>
      </div>
      {ativos.map((a) => <Ativo key={a.ticker} a={a} max={max} />)}
    </div>
  )
}

function Grupo({ g }: { g: GrupoIA }) {
  return (
    <section className="space-y-2" aria-label={g.rotulo}>
      <header className="flex flex-wrap items-baseline justify-between gap-2 border-b pb-1" style={borda}>
        <h4 className="text-base font-semibold">{g.icone} {g.rotulo}</h4>
        <span className="text-sm tabular-nums">{g.valor} · {g.peso}</span>
      </header>
      {/* A meta das classes já está no gráfico do topo; a da reserva traz os meses de gastos, que ele não mostra. */}
      {g.meta && g.chave === "reserva" && <p className="text-xs" style={suave}>{g.meta}</p>}
      {g.lista && g.vazio && <p className="text-sm italic" style={suave}>{g.vazio}</p>}
      {g.lista && g.titulos.length > 0 && (
        <ul className="rounded-lg border" style={{ ...borda, background: "var(--cartao)" }}>
          {g.titulos.map((t) => (
            <li key={t.ticker} className="grid grid-cols-[1fr_auto] items-center gap-x-4 gap-y-1.5 border-t px-3 py-2 text-sm first:border-t-0 md:grid-cols-[18rem_1fr_7rem_4rem]" style={borda}>
              <span className="min-w-0 truncate" title={t.nome ?? undefined}><b>{t.ticker}</b>{t.nome && <span className="text-xs" style={suave}> {t.nome}</span>}</span>
              <span className="order-last col-span-2 md:order-none md:col-span-1">
                {t.parte !== null && (
                  <span role="img" aria-label={t.parte_texto ?? undefined} title={t.parte_texto ?? undefined} className="block h-2 rounded" style={{ background: "var(--borda)" }}>
                    <span className="block h-2 rounded-r" style={{ width: `${t.parte}%`, background: "var(--cor-info)" }} />
                  </span>
                )}
              </span>
              <span className="text-right tabular-nums">{t.valor}</span>
              <span className="hidden text-right tabular-nums md:block" style={suave}>{t.peso}</span>
            </li>
          ))}
        </ul>
      )}
      {g.ativos.length > 0 && <ListaAtivos ativos={g.ativos} />}
    </section>
  )
}

function Onboarding({ o }: { o: OnboardingIA }) {
  return (
    <section className="space-y-3 rounded-lg border p-4" style={{ ...borda, background: "var(--cartao)" }} aria-label={o.titulo}>
      <div className="text-xs font-semibold uppercase tracking-wide" style={{ color: "var(--cor-info)" }}>{o.kicker}</div>
      <h4 className="text-lg font-semibold">{o.titulo}</h4>
      {o.paragrafos.map((p, i) => <p key={i} className="text-sm">{p}</p>)}
      <p className="text-sm" style={suave}>{o.onde}</p>
      <div>
        <div className="text-sm font-semibold">{o.para_liberar}</div>
        <ul className="mt-1 space-y-0.5 text-sm">
          {o.checklist.map((c) => (
            <li key={c.rotulo}>
              <span aria-hidden="true" style={{ color: c.feito ? "var(--cor-positivo)" : "var(--texto-suave)" }}>{c.feito ? "✓" : "○"}</span>{" "}
              {c.rotulo}<span className="sr-only">{c.feito ? " (feito)" : " (falta)"}</span>
            </li>
          ))}
        </ul>
      </div>
      <p className="text-sm" style={suave}>{o.liberado}</p>
      <div>
        <div role="progressbar" aria-label={o.progresso} aria-valuemin={0} aria-valuemax={100} aria-valuenow={o.pct}
             className="h-2 rounded" style={{ background: "var(--borda)" }}>
          <div className="h-2 rounded" style={{ width: `${Math.max(0, Math.min(100, o.pct))}%`, background: "var(--cor-info)" }} />
        </div>
        <p className="mt-1 text-xs" style={suave}>{o.progresso}</p>
      </div>
    </section>
  )
}

/** Portão fechado: a configuração mora logo abaixo do cartão, como no Streamlit ("aqui mesmo"). */
function EstrategiaAqui({ aoConcluir }: { aoConcluir: (texto: string) => void }) {
  return (
    <section className="space-y-3 rounded-lg border p-4" style={borda} aria-label="Estratégia de Investimentos">
      <h4 className="text-base font-semibold">🎯 Estratégia de Investimentos</h4>
      <Estrategia aoConcluir={aoConcluir} />
    </section>
  )
}

/** Portão aberto: a estratégia vigente, recolhida, no fim da página (como _render_minha_estrategia). */
function MinhaEstrategia({ aoConcluir }: { aoConcluir: (texto: string) => void }) {
  // Só busca a estratégia quando a pessoa abre o painel: a análise acima não precisa dela.
  const [aberta, setAberta] = useState(false)
  return (
    <section className="space-y-2" aria-label="Minha estratégia">
      <h4 className="text-base font-semibold">Minha estratégia</h4>
      <p className="text-xs" style={suave}>
        A premissa de toda a análise acima. Alterar abre uma nova versão; a atual continua valendo até você concluir a
        edição.
      </p>
      <details className="rounded-lg border" style={borda} onToggle={(e) => setAberta(e.currentTarget.open)}>
        <summary className="cursor-pointer px-3 py-2 text-sm font-semibold">✏️ Ver ou alterar minha estratégia</summary>
        <div className="px-3 pb-3">{aberta && <Estrategia aoConcluir={aoConcluir} />}</div>
      </details>
    </section>
  )
}

function Conteudo({ p, aoConcluir }: { p: InteligenciaPayload; aoConcluir: (texto: string) => void }) {
  return (
    <div className="space-y-4">
      <header>
        <h3 className="text-lg font-semibold">{p.titulo}</h3>
        <p className="mt-1 text-sm" style={suave}>{p.nota}</p>
      </header>
      {p.info && <Info texto={p.info} />}
      {p.onboarding && <Onboarding o={p.onboarding} />}
      {p.onboarding && <EstrategiaAqui aoConcluir={aoConcluir} />}
      {p.resumida && (
        <>
          <Panorama linhas={p.resumida.panorama} ativos={p.resumida.grupos.flatMap((g) => g.ativos)} />
          <details className="rounded-lg border" style={borda}>
            <summary className="cursor-pointer px-3 py-2 text-sm font-semibold">
              {p.resumida.cenario.blocos[0]?.tipo === "titulo" ? p.resumida.cenario.blocos[0].texto : "Cenário"}
            </summary>
            <div className="px-3 pb-3"><Cartao c={{ ...p.resumida.cenario, blocos: p.resumida.cenario.blocos.slice(1) }} /></div>
          </details>
          {p.resumida.grupos.map((g) => <Grupo key={g.chave} g={g} />)}
        </>
      )}
      {p.confronto && <Confronto c={p.confronto} />}
      {p.visao_geral && <VisaoGeral v={p.visao_geral} />}
      {p.detalhada && <AnaliseDetalhada d={p.detalhada} />}
      {p.avisos.length > 0 && (
        // Cada cartão já diz, no lugar, o dado que faltou; a lista junta tudo, recolhida (no Streamlit ela nem aparece).
        <details className="rounded-lg border" style={borda}>
          <summary className="cursor-pointer px-3 py-2 text-sm" style={{ color: "var(--cor-alerta)" }}>
            ⚠️ Dados que faltaram nesta análise ({p.avisos.length})
          </summary>
          <div className="px-3 pb-3"><Avisos avisos={p.avisos} /></div>
        </details>
      )}
      {p.liberada && <MinhaEstrategia aoConcluir={aoConcluir} />}
      <DetalhesTecnicos detalhes={p.detalhes} />
    </div>
  )
}

/**
 * Aba 🧠 Inteligência dos Ativos. Portão fechado → o cartão e a configuração da estratégia logo abaixo;
 * concluir a estratégia relê a aba, que abre a análise (como o st.rerun do Streamlit).
 */
export function Inteligencia() {
  const [rodada, setRodada] = useState(0)
  const [concluida, setConcluida] = useState<string | null>(null)
  function aoConcluir(texto: string) {
    setConcluida(texto)
    setRodada((r) => r + 1)
  }
  return (
    <div className="space-y-3">
      {concluida && <p role="status" className="text-sm" style={{ color: "var(--cor-positivo)" }}>{concluida}</p>}
      <CarregaDados buscar={buscarInteligencia} chave={String(rodada)}>
        {(p) => <Conteudo p={p} aoConcluir={aoConcluir} />}
      </CarregaDados>
    </div>
  )
}
