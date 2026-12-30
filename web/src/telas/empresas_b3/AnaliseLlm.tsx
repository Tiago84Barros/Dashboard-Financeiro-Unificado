import { useState, type ReactNode } from "react"
import { Avisos } from "@/kit/Avisos"
import { DetalhesTecnicos } from "@/kit/DetalhesTecnicos"
import { KpiCard } from "@/kit/KpiCard"
import { TextoSimples } from "@/kit/TextoSimples"
import type { Tom } from "@/types"
import { executarAnaliseLlmB3 } from "./api"
import type { AnaliseLlmB3, CardAlocacaoB3, CardCarteiraB3, ConsolidadoAnaliseB3, EmpresaAnaliseB3, SecaoAnaliseB3 } from "./tipos"

// 🤖 Análise Qualitativa via LLM da carteira salva, como em views/analise_portfolio_b3.py
// e views/analise_portfolio_us.py: o mesmo painel serve às duas abas, cada uma com a
// sua rota e os seus textos. A API monta todos os textos; a tela só desenha. O
// resultado vive só nesta tela (o Streamlit guardava na sessão): 🗑️ Limpar apaga o
// que está à vista, nada no servidor.

const suave = { color: "var(--texto-suave)" }
const caixa = { borderColor: "var(--borda)", background: "var(--cartao)" }
const TOM: Record<CardCarteiraB3["mod"], Tom> = { pos: "positivo", neg: "negativo", neu: "texto" }

const TEXTO_CONVITE = "Clique **🚀 Executar Análise LLM** para o relatório qualitativo completo. O chat abaixo já " +
  "responde com os dados quantitativos reais da carteira (indicadores, fundamentos e documentos)."
const TEXTO_FONTES = "A análise combina **duas fontes**: os fundamentos do banco interno e uma segunda leitura na web " +
  "(Fundamentus + Status Invest). Onde as duas divergem, a LLM recebe o confronto explícito e trata o indicador " +
  "como incerto — a redistribuição de pesos usa esse mesmo sinal."
const TEXTO_ESPERA = "Analisando cada empresa e depois a carteira inteira. Pode levar alguns minutos."

interface PropsPainel {
  /** A rota da aba; a B3 é o padrão. */
  executar?: () => Promise<AnaliseLlmB3>
  /** Texto sobre as fontes, acima do botão; nulo quando a API o manda em `detalhes`. */
  textoFontes?: string | null
  textoConvite?: string
  tituloAlocacao?: string
  textoEspera?: string
  /** O que cada relatório cobre: "empresa" nas ações, "fundo" nos FIIs. */
  relatorios?: { rotulo: string; titulo: string }
}

const RELATORIOS = { rotulo: "Relatórios por empresa", titulo: "🏢 Relatórios por Empresa" }

export function PainelAnaliseLlm({
  executar: chamar = executarAnaliseLlmB3,
  textoFontes = TEXTO_FONTES,
  textoConvite = TEXTO_CONVITE,
  tituloAlocacao = "🎯 Alocação do Modelo (Quanti + Quali + Web)",
  textoEspera = TEXTO_ESPERA,
  relatorios = RELATORIOS,
}: PropsPainel = {}) {
  const [rodando, setRodando] = useState(false)
  const [erro, setErro] = useState<string | null>(null)
  const [res, setRes] = useState<AnaliseLlmB3 | null>(null)

  const executar = async () => {
    setRodando(true)
    setErro(null)
    try {
      setRes(await chamar())
    } catch (e) {
      setErro(e instanceof Error ? e.message : String(e))
    } finally {
      setRodando(false)
    }
  }

  return (
    <section aria-label="Análise Qualitativa via LLM" className="space-y-4">
      <h3 className="text-lg font-semibold">🤖 Análise Qualitativa via LLM</h3>
      {textoFontes && <p className="text-sm" style={suave}><TextoSimples texto={textoFontes} /></p>}
      <div className="flex flex-wrap gap-2">
        <button type="button" disabled={rodando} onClick={executar}
                className="rounded-lg px-4 py-2 text-sm font-semibold text-white disabled:opacity-60"
                style={{ background: "var(--primaria, #5B8DEF)" }}>
          🚀 Executar Análise LLM
        </button>
        {res && !rodando && (
          <button type="button" onClick={() => { setRes(null); setErro(null) }}
                  className="rounded-lg border px-4 py-2 text-sm" style={caixa}>
            🗑️ Limpar
          </button>
        )}
      </div>
      {rodando && <p role="status" className="text-sm" style={suave}>⏳ {textoEspera}</p>}
      {erro && <p role="alert" className="text-sm" style={{ color: "var(--cor-alerta)" }}>{erro}</p>}
      {!res && !rodando && !erro && (
        <div className="rounded-lg border p-3 text-sm" style={caixa}><TextoSimples texto={textoConvite} /></div>
      )}
      {res && <Resultado r={res} tituloAlocacao={tituloAlocacao} relatorios={relatorios} />}
    </section>
  )
}

function Resultado({ r, tituloAlocacao, relatorios }: {
  r: AnaliseLlmB3; tituloAlocacao: string; relatorios: { rotulo: string; titulo: string }
}) {
  return (
    <div className="space-y-6">
      {r.falha && <p role="alert" className="text-sm" style={{ color: "var(--cor-alerta)" }}>{r.falha}</p>}
      <Avisos avisos={r.avisos} />
      {r.consolidado && <Consolidado c={r.consolidado} />}
      {r.alocacao && r.alocacao.cards.length > 0 && <Alocacao a={r.alocacao} titulo={tituloAlocacao} />}
      {r.empresas.length > 0 && (
        <section aria-label={relatorios.rotulo} className="space-y-2">
          <h3 className="text-lg font-semibold">{relatorios.titulo}</h3>
          {r.empresas.map((e) => <Empresa key={e.ticker} e={e} />)}
        </section>
      )}
      {r.conclusao && (
        <section aria-label="Conclusão Estratégica" className="space-y-2">
          <h3 className="text-lg font-semibold">🏁 Conclusão Estratégica</h3>
          <div className="rounded-lg border p-3 text-sm" style={caixa}><TextoSimples texto={r.conclusao} /></div>
        </section>
      )}
      <DetalhesTecnicos detalhes={r.detalhes} />
    </div>
  )
}

function Cards({ cards, prefixo }: { cards: CardCarteiraB3[]; prefixo: string }) {
  if (cards.length === 0) return null
  return (
    <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
      {cards.map((k, i) => (
        <KpiCard key={`${k.rotulo}-${i}`} id={`${prefixo}-${i}`} titulo={k.rotulo} valor={k.valor} detalhe={k.sub}
                 tom={TOM[k.mod] ?? "texto"} />
      ))}
    </div>
  )
}

function Secoes({ secoes }: { secoes: SecaoAnaliseB3[] }) {
  return (
    <>
      {secoes.map((s, i) => (
        <div key={i} className="rounded-lg border p-3 text-sm" style={caixa}>
          {s.titulo && <div className="mb-1 text-xs font-semibold uppercase tracking-wide" style={suave}>{s.titulo}</div>}
          <TextoSimples texto={s.texto} />
        </div>
      ))}
    </>
  )
}

function Bloco({ titulo, aberto = false, children }: { titulo: string; aberto?: boolean; children: ReactNode }) {
  return (
    <details open={aberto} className="rounded-lg border p-3" style={caixa}>
      <summary className="cursor-pointer font-semibold">{titulo}</summary>
      <div className="mt-3 space-y-3 text-sm">{children}</div>
    </details>
  )
}

function Lista({ itens, icone }: { itens: string[]; icone: string }) {
  return (
    <ul className="space-y-1">
      {itens.map((t, i) => <li key={i}>{icone} <TextoSimples texto={t} /></li>)}
    </ul>
  )
}

function Consolidado({ c }: { c: ConsolidadoAnaliseB3 }) {
  return (
    <section aria-label="Relatório consolidado" className="space-y-3">
      <h3 className="text-lg font-semibold">📋 Relatório Consolidado do Portfólio</h3>
      <Cards cards={c.kpis} prefixo="analise" />
      {c.resumo.length > 0 && <Bloco titulo="📝 Resumo Executivo + Papel dos Ativos" aberto><Secoes secoes={c.resumo} /></Bloco>}
      {(c.fortes.length > 0 || c.fracos.length > 0) && (
        <Bloco titulo="💪 Pontos Fortes / Fracos">
          <div className="grid gap-3 sm:grid-cols-2">
            <div><div className="font-semibold">Pontos Fortes</div><Lista itens={c.fortes} icone="✅" /></div>
            <div><div className="font-semibold">Pontos Fracos</div><Lista itens={c.fracos} icone="⚠️" /></div>
          </div>
        </Bloco>
      )}
      {(c.estrategico.length > 0 || c.riscos.length > 0 || c.catalisadores.length > 0 || c.adequacao) && (
        <Bloco titulo="🔬 Relatório Estratégico">
          <Secoes secoes={c.estrategico} />
          {c.riscos.length > 0 && (
            <div>
              <div className="font-semibold">Riscos de transmissão</div>
              <ul className="space-y-2">
                {c.riscos.map((r, i) => (
                  <li key={i}>
                    ⚠️ <strong>{r.titulo}</strong>{r.texto && <> — <TextoSimples texto={r.texto} /></>}
                    {r.expostos && <div className="text-xs" style={suave}>Expostos: {r.expostos}</div>}
                    {r.monitorar && <div className="text-xs" style={suave}>Monitorar: {r.monitorar}</div>}
                  </li>
                ))}
              </ul>
            </div>
          )}
          {c.catalisadores.length > 0 && (
            <div>
              <div className="font-semibold">Catalisadores</div>
              <ul className="space-y-2">
                {c.catalisadores.map((k, i) => (
                  <li key={i}>
                    🚀 <strong>{k.titulo}</strong>{k.texto && <> — <TextoSimples texto={k.texto} /></>}
                    {k.expostos && <div className="text-xs" style={suave}>Expostos: {k.expostos}</div>}
                  </li>
                ))}
              </ul>
            </div>
          )}
          {c.adequacao && <Secoes secoes={[{ titulo: "Adequação da carteira", texto: c.adequacao }]} />}
        </Bloco>
      )}
    </section>
  )
}

const COR_DELTA: Record<CardAlocacaoB3["delta_tom"], string> = {
  pos: "var(--cor-positivo, #16a34a)", neg: "var(--cor-negativo, #dc2626)", neu: "var(--texto-suave)",
}

function Alocacao({ a, titulo }: { a: NonNullable<AnaliseLlmB3["alocacao"]>; titulo: string }) {
  return (
    <section aria-label="Alocação do Modelo" className="space-y-3">
      <h3 className="text-lg font-semibold">{titulo}</h3>
      <p className="text-xs" style={suave}>{a.nota}</p>
      <ul aria-label="Pesos sugeridos" className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-4">
        {a.cards.map((c) => (
          <li key={c.ticker} data-testid={`alocacao-${c.ticker}`} title={c.nome}
              className="flex flex-col items-center gap-1 rounded-lg border p-3 text-center" style={caixa}>
            <span className="relative inline-flex h-9 w-9 items-center justify-center overflow-hidden rounded-lg text-sm font-bold"
                  style={{ background: "color-mix(in srgb, #5B8DEF 25%, var(--cartao))" }}>
              {c.ticker.slice(0, 1)}
              {c.logo && (
                <img src={c.logo} alt="" loading="lazy" className="absolute inset-0 h-full w-full bg-white object-contain"
                     onError={(e) => { e.currentTarget.style.display = "none" }} />
              )}
            </span>
            <span className="text-sm font-extrabold">{c.ticker}</span>
            <span className="max-w-full truncate text-xs" style={suave}>{c.nome}</span>
            <span className="text-xl font-bold">{c.peso}</span>
            <span data-testid={`delta-${c.ticker}`} data-tom={c.delta_tom} className="text-xs"
                  style={{ color: COR_DELTA[c.delta_tom] }}>{c.delta}</span>
            <span className="rounded-full border px-2 text-xs" style={caixa}>{c.forca}</span>
          </li>
        ))}
      </ul>
    </section>
  )
}

function Empresa({ e }: { e: EmpresaAnaliseB3 }) {
  return (
    <details data-testid={`empresa-${e.ticker}`} className="rounded-lg border p-3" style={caixa}>
      <summary className="cursor-pointer whitespace-pre-wrap font-semibold">{e.cabecalho}</summary>
      <div className="mt-3 space-y-3 text-sm">
        {e.veto && <p role="alert" style={{ color: "var(--cor-alerta)" }}><TextoSimples texto={e.veto} /></p>}
        {e.ressalva && <p style={{ color: "var(--cor-alerta)" }}><TextoSimples texto={e.ressalva} /></p>}
        {e.balanco_quebrado && (
          <p data-testid={`balanco-${e.ticker}`} style={{ color: "var(--cor-alerta)" }}>
            🩹 <TextoSimples texto={e.balanco_quebrado} />
          </p>
        )}
        {e.sintese && <Secoes secoes={[{ titulo: "Síntese", texto: e.sintese }]} />}
        <Cards cards={e.kpis_dossie} prefixo={`dossie-${e.ticker}`} />
        <Secoes secoes={e.secoes} />
        {e.flags.map((f) => (
          <div key={f.titulo}>
            <div className="font-semibold">{f.titulo}</div>
            <Lista itens={f.itens} icone={f.icone} />
          </div>
        ))}
        {(e.riscos.length > 0 || e.sensibilidade.length > 0 || e.catalisadores.length > 0) && (
          <div className="grid gap-3 sm:grid-cols-2">
            <div className="space-y-2">
              {e.riscos.length > 0 && (
                <div>
                  <div className="font-semibold">Riscos</div>
                  <ul className="space-y-1">
                    {e.riscos.map((r, i) => (
                      <li key={i}>
                        ⚠️ <strong>{r.titulo}</strong>{r.texto && <> — <TextoSimples texto={r.texto} /></>}
                        {r.monitorar && <div className="text-xs" style={suave}>Monitorar: {r.monitorar}</div>}
                      </li>
                    ))}
                  </ul>
                </div>
              )}
              {e.sensibilidade.length > 0 && (
                <div>
                  <div className="font-semibold">Sensibilidade macro</div>
                  <div className="flex flex-wrap gap-1">
                    {e.sensibilidade.map((s, i) => <span key={i} className="rounded-full border px-2 text-xs" style={caixa}>{s}</span>)}
                  </div>
                </div>
              )}
            </div>
            {e.catalisadores.length > 0 && (
              <div>
                <div className="font-semibold">Catalisadores</div>
                <ul className="space-y-1">
                  {e.catalisadores.map((k, i) => (
                    <li key={i}>
                      🚀 <strong>{k.titulo}</strong>{k.texto && <> — <TextoSimples texto={k.texto} /></>}
                      {k.gatilho && <div className="text-xs" style={suave}>Janela/gatilho: {k.gatilho}</div>}
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        )}
        {e.monitoramento && <Secoes secoes={[{ titulo: "Próxima ação / monitoramento", texto: e.monitoramento }]} />}
        {e.cenarios.length > 0 && (
          <TabelaSimples rotulo={`Cenários ${e.ticker}`} cabecalho={["Cenário", "Probabilidade", "Impacto", "Fundamentação"]}
                         linhas={e.cenarios.map((c) => [c.cenario, c.probabilidade, c.impacto, c.fundamentacao])} />
        )}
        {e.score_detalhado.length > 0 && (
          <TabelaSimples rotulo={`Score qualitativo ${e.ticker}`}
                         cabecalho={["Critério", "Nota", "Peso", "Justificativa", "Evidência"]}
                         linhas={e.score_detalhado.map((s) => [s.criterio, s.nota, s.peso, s.justificativa, s.evidencia])} />
        )}
        {e.adequacao && <Secoes secoes={[{ titulo: "Adequação ao investidor", texto: e.adequacao }]} />}
        {e.alerta && <p style={{ color: "var(--cor-alerta)" }}>🔔 <TextoSimples texto={e.alerta} /></p>}
        {e.conclusao && (
          <div className="rounded-lg border p-3" style={caixa}>
            <div className="mb-1 text-xs font-semibold uppercase tracking-wide" style={suave}>Conclusão</div>
            <ul className="space-y-1">
              {e.conclusao.linhas.map((l, i) => <li key={i}><strong>{l.rotulo}:</strong> <TextoSimples texto={l.texto} /></li>)}
            </ul>
            {e.conclusao.tese && <p className="mt-2"><TextoSimples texto={e.conclusao.tese} /></p>}
          </div>
        )}
        <Cards cards={e.metricas} prefixo={`metricas-${e.ticker}`} />
      </div>
    </details>
  )
}

function TabelaSimples({ rotulo, cabecalho, linhas }: { rotulo: string; cabecalho: string[]; linhas: string[][] }) {
  return (
    <div className="overflow-x-auto">
      <table aria-label={rotulo} className="w-full text-left text-xs">
        <thead>
          <tr>{cabecalho.map((c) => <th key={c} className="border-b p-1" style={{ borderColor: "var(--borda)" }}>{c}</th>)}</tr>
        </thead>
        <tbody>
          {linhas.map((l, i) => (
            <tr key={i}>{l.map((v, j) => <td key={j} className="border-b p-1 align-top" style={{ borderColor: "var(--borda)" }}>{v}</td>)}</tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
