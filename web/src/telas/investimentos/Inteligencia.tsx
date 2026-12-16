import { type ReactNode, useState } from "react"
import { Avisos } from "@/kit/Avisos"
import { CarregaDados } from "@/kit/CarregaDados"
import { buscarInteligencia } from "./api"
import { Confronto } from "./Confronto"
import { VisaoGeral } from "./VisaoGeral"
import { AnaliseDetalhada } from "./AnaliseDetalhada"
import { Estrategia } from "./Estrategia"
import { DetalhesTecnicos } from "@/kit/DetalhesTecnicos"
import type { AtivoIA, BlocoIA, CartaoIA, GrupoIA, InteligenciaPayload, ManchetIA, MetricaIA, OnboardingIA, TomIA } from "./tipos"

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
      <div className="text-sm font-semibold">{mt.rotulo}</div>
      {mt.o_que_mede && <div className="text-xs" style={suave}>{mt.o_que_mede}</div>}
      <div className="mt-1 flex flex-wrap items-baseline gap-2">
        <b className="tabular-nums">{mt.texto_ativo}</b>
        {mt.posicao && <span className="text-xs" style={suave}>{mt.posicao}</span>}
      </div>
      {mt.referencia && <div className="text-xs" style={suave}>{mt.referencia}</div>}
      {comparar && <Regua mt={mt} />}
      {mt.tipico && <div className="text-xs tabular-nums" style={suave}>{mt.tipico}</div>}
      {mt.pares && <div className="text-xs tabular-nums" style={suave}>{mt.pares}</div>}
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
    case "metricas":
      return <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">{b.itens.map((mt) => <Metrica key={mt.rotulo} mt={mt} comparar={b.comparar} />)}</div>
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
      return (
        <div className="grid gap-2 sm:grid-cols-2">
          {b.itens.map((x) => (
            <div key={x.rotulo} className="rounded-md border p-2.5 text-sm" style={borda}>
              <div className="flex items-baseline justify-between gap-2">
                <span className="font-semibold">{x.rotulo}</span>
                {x.tendencia && <span className="text-xs" style={suave}>{x.tendencia}</span>}
              </div>
              <div className="tabular-nums">{x.valor}</div>
              {x.porque && <p className="mt-1 text-xs" style={suave}>{x.porque}</p>}
              {x.divergente && <p className="mt-1 text-xs" style={{ color: "var(--cor-alerta)" }}>⚠️ {x.divergente}</p>}
            </div>
          ))}
        </div>
      )
    case "cenario":
      return (
        <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
          {b.itens.map((x) => (
            <div key={x.rotulo} className="rounded-md border p-2.5 text-sm" style={borda}>
              <div className="font-semibold">{x.rotulo}</div>
              {x.o_que_e && <div className="text-xs" style={suave}>{x.o_que_e}</div>}
              {x.valor
                ? <>
                    <div className="mt-1 tabular-nums">{x.valor}</div>
                    {x.seta && (
                      <div className="text-xs" style={{ color: x.tendencia === "alta" ? "var(--cor-positivo)"
                        : x.tendencia === "queda" ? "var(--cor-negativo)" : "var(--texto-suave)" }}>{x.seta}</div>
                    )}
                  </>
                : <div className="mt-1 text-xs italic" style={suave}>sem dado</div>}
            </div>
          ))}
        </div>
      )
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

function Posicao({ a }: { a: AtivoIA }) {
  return (
    <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
      {a.posicao.map((p) => (
        <div key={p.rotulo} className="rounded-md border p-2.5" style={{ ...borda, background: "var(--cartao)" }}>
          <div className="text-xs" style={suave}>{p.rotulo}</div>
          <div className="text-base font-semibold tabular-nums" style={p.acao ? { color: "var(--cor-info)" } : undefined}>{p.valor}</div>
          {p.detalhe && <div className="text-xs" style={suave}>{p.detalhe}</div>}
        </div>
      ))}
    </div>
  )
}

function Ativo({ a }: { a: AtivoIA }) {
  return (
    <details className="rounded-lg border" style={borda} data-testid={`ativo-${a.ticker}`}>
      <summary className="cursor-pointer px-3 py-2 text-sm font-semibold">{a.rotulo}</summary>
      <div className="space-y-3 px-3 pb-3">
        <Posicao a={a} />
        {a.cartoes.map((c, i) => <Cartao key={i} c={c} />)}
        <details className="rounded-md border" style={borda}>
          <summary className="cursor-pointer px-3 py-2 text-sm" style={suave}>{TITULO_TECNICO}</summary>
          <div className="space-y-3 px-3 pb-3">{a.tecnico.map((c, i) => <Cartao key={i} c={c} />)}</div>
        </details>
      </div>
    </details>
  )
}

function Grupo({ g }: { g: GrupoIA }) {
  return (
    <section className="space-y-2" aria-label={g.rotulo}>
      <header className="flex flex-wrap items-baseline justify-between gap-2 border-b pb-1" style={borda}>
        <h4 className="text-base font-semibold">{g.icone} {g.rotulo}</h4>
        <span className="text-sm tabular-nums">{g.valor} · {g.peso}</span>
      </header>
      {g.meta && <p className="text-xs" style={suave}>{g.meta}</p>}
      {g.lista && g.vazio && <p className="text-sm italic" style={suave}>{g.vazio}</p>}
      {g.lista && g.titulos.length > 0 && (
        <ul className="space-y-1.5">
          {g.titulos.map((t) => (
            <li key={t.ticker} className="rounded-md border px-3 py-2 text-sm" style={borda}>
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <span><b>{t.ticker}</b>{t.nome && <span style={suave}> · {t.nome}</span>}</span>
                <span className="tabular-nums">{t.valor} · {t.peso}</span>
              </div>
              {t.parte !== null && (
                <div className="mt-1 flex items-center gap-2">
                  <div className="h-1.5 flex-1 rounded" style={{ background: "var(--borda)" }} aria-hidden="true">
                    <div className="h-1.5 rounded" style={{ width: `${t.parte}%`, background: "var(--cor-info)" }} />
                  </div>
                  <span className="text-xs tabular-nums" style={suave}>{t.parte_texto}</span>
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
      {g.ativos.map((a) => <Ativo key={a.ticker} a={a} />)}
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
