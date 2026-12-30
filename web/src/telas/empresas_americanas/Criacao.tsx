import { AcoesPortfolio } from "@/kit/AcoesPortfolio"
import { GloboEmpresas } from "@/kit/GloboEmpresas"
import { ProgressoPortfolio } from "@/kit/ProgressoPortfolio"
import { useEffect, useRef, useState } from "react"
import { useDados } from "@/hooks/useDados"
import { Avisos } from "@/kit/Avisos"
import { BaixarJson } from "@/kit/BaixarJson"
import { Carregando, FalhaAoCarregar } from "@/kit/CarregaDados"
import { GraficoDispersao } from "@/kit/GraficoDispersao"
import { GraficoPizza } from "@/kit/GraficoPizza"
import { KpiCard } from "@/kit/KpiCard"
import { Secao } from "@/kit/Secao"
import { Tabela } from "@/kit/Tabela"
import type { Coluna, Valor } from "@/kit/Tabela"
import { TextoSimples } from "@/kit/TextoSimples"
import { percentualDeFracao } from "@/lib/format"
import { corDoTom } from "@/lib/tons"
import { salvarCarteiraEstudoUS, salvarCarteiraPadraoUS } from "@/telas/configuracoes/carteiraPadraoApi"
import { HistoricoCarteiraPadrao } from "@/telas/configuracoes/HistoricoCarteiraPadrao"
import { RecadoDoEditor } from "@/telas/investimentos/EditoresComum"
import { useAcaoEditor } from "@/telas/investimentos/useAcaoEditor"
import { NotaDivisao } from "@/telas/investimentos/NotaDivisao"
import { buscarCriacao, buscarPerfil, rodarCriacao } from "./api"
import type {
  CarteiraEstudoUS, CriacaoResultado, CriacaoSpec, DadosAlocacao, EstadoPerfil, FundoEstudoUS, KpiCriacao, ParametroCriacao, ValorControle,
} from "./tipos"
import { TrajetoriaMacro } from "./TrajetoriaMacro"
import { ValidacaoHistoricaEua } from "./ValidacaoHistorica"

// Aba 🚀 Criação de Portfólio (etapa 5c). Rodar é só leitura: os controles vão na URL de
// um GET, a API roda a mesma regra do Streamlit e devolve tudo pronto. O botão 💾 manda
// à API só os controles da execução; ela grava o resultado que guardou do Rodar.

type Valores = Record<string, ValorControle>

/** Fixo aqui, igual ao da API: aparece antes de os controles chegarem. */
const TITULO = "🚀 Criação de Portfólio"
const suave = { color: "var(--texto-suave)" }
const borda = { borderColor: "var(--borda)" }
const caixa = { ...borda, background: "var(--cartao)" }
const campo = { ...borda, background: "var(--cartao)", color: "var(--texto)" } as const
const ESPERA_PERFIL_MS = 300
const SEM_VALORES: Valores = {}

/** Texto estável dos controles, na ordem da especificação, para comparar execuções. */
const assinatura = (parametros: ParametroCriacao[], v: Valores) =>
  JSON.stringify(parametros.map((p) => String(v[p.chave])))

type Execucao =
  | { tipo: "ocioso" }
  | { tipo: "rodando"; chave: string }
  | { tipo: "pronto"; r: CriacaoResultado; enviados: string; controles: Record<string, string> }
  | { tipo: "erro"; mensagem: string }

/** O globo aparece na hora, sem esperar os controles: o componente é um só para que eles não o desmontem ao chegar. */
export function AbaCriacao() {
  const { estado, recarregar } = useDados(buscarCriacao)
  const spec = estado.tipo === "ok" ? estado.dados : null
  // null enquanto valem os da API.
  const [mudados, setMudados] = useState<Valores | null>(null)
  const valores = mudados ?? spec?.valores ?? SEM_VALORES
  const [opcoes, setOpcoes] = useState(false)
  const [perfilNovo, setPerfil] = useState<EstadoPerfil | null>(null)
  const [erroPerfil, setErroPerfil] = useState<string | null>(null)
  const [execucao, setExecucao] = useState<Execucao>({ tipo: "ocioso" })
  const rodada = useRef(0)
  // Salvar troca a versão ativa: o histórico relê.
  const [salvas, setSalvas] = useState(0)
  const salvar = useAcaoEditor(() => setSalvas((n) => n + 1))

  const gravar = (controles: Record<string, string>, id: string) =>
    salvar.rodar(() => salvarCarteiraPadraoUS(controles, id))

  // O selo do perfil é regra da API: pergunta de novo quando os controles param de mudar.
  useEffect(() => {
    if (!mudados) return
    let vivo = true
    const id = setTimeout(() => {
      buscarPerfil(mudados).then(
        (p) => { if (vivo) { setPerfil(p); setErroPerfil(null) } },
        (e: unknown) => { if (vivo) setErroPerfil(e instanceof Error ? e.message : String(e)) },
      )
    }, ESPERA_PERFIL_MS)
    return () => { vivo = false; clearTimeout(id) }
  }, [mudados])

  const t = spec?.textos
  const mudar = (chave: string, v: ValorControle) => setMudados((atual) => ({ ...(atual ?? spec?.valores), [chave]: v }))

  const rodar = () => {
    const n = ++rodada.current
    const enviados = assinatura(spec?.parametros ?? [], valores)
    const controles = Object.fromEntries(Object.entries(valores).map(([k, v]) => [k, String(v)]))
    const chave = crypto.randomUUID()
    setExecucao({ tipo: "rodando", chave })
    rodarCriacao(valores, chave).then(
      (r) => { if (n === rodada.current) setExecucao({ tipo: "pronto", r, enviados, controles }) },
      (e: unknown) => {
        if (n === rodada.current) setExecucao({ tipo: "erro", mensagem: e instanceof Error ? e.message : String(e) })
      },
    )
  }

  const alterados = execucao.tipo === "pronto" && execucao.enviados !== assinatura(spec?.parametros ?? [], valores)

  return (
    <div>
      <h2 className="text-xl font-semibold">{spec?.titulo ?? TITULO}</h2>
      <Avisos avisos={spec?.avisos ?? []} />
      {spec && <NotaDivisao mercado="us" />}
      {spec && <SecaoCarteiraEstudo s={spec.estudo} aoSalvar={() => setSalvas((n) => n + 1)} />}
      {estado.tipo === "carregando" && <div className="mt-4"><Carregando /></div>}
      {estado.tipo === "erro" && <div className="mt-4"><FalhaAoCarregar mensagem={estado.mensagem} recarregar={recarregar} /></div>}
      {spec && (
        <AcoesPortfolio gerar={rodar} vazio={!!spec.vazio} bloqueado={execucao.tipo === "rodando"}
                        opcoes={opcoes} setOpcoes={setOpcoes} />
      )}
      {spec && opcoes && (
        <div className="space-y-4">
          {!spec.vazio && (
            <>
              <PainelPerfil spec={spec} perfil={perfilNovo ?? spec.perfil} erro={erroPerfil}
                            aplicar={(v) => setMudados((atual) => ({ ...(atual ?? spec.valores), ...v }))} />
              <Controles spec={spec} valores={valores} mudar={mudar} />
            </>
          )}
          <HistoricoCarteiraPadrao key={salvas} classe="us" aoRestaurar={() => {
            rodada.current += 1
            setExecucao({ tipo: "ocioso" })
          }} />
        </div>
      )}
      {spec?.vazio ? (
        <p className="mt-4" style={suave}>{spec.vazio}</p>
      ) : (
        <>
          {t && alterados && <p className="mt-3 text-sm" style={{ color: "var(--cor-alerta)" }}>{t.parametros_alterados}</p>}
          <div className="mt-4">
            {t && execucao.tipo === "rodando" && (
              <ProgressoPortfolio modo="us" chave={execucao.chave} nota={t.nota_demora} />
            )}
            <GloboEmpresas mercado="eua" fase={execucao.tipo} selecionadas={execucao.tipo === "pronto"
              ? execucao.r.selecionadas?.cards.map((c) => ({ ticker: c.symbol, peso: parseFloat(c.peso) || null })) : undefined} />
            {execucao.tipo === "erro" && (
              <p role="alert" style={{ color: "var(--cor-negativo)" }}>{execucao.mensagem}</p>
            )}
            {t && execucao.tipo === "pronto" && execucao.r.resumo && (
              <div className="mt-6 space-y-2" data-testid="salvar-carteira-us">
                <button type="button" title={t.salvar_ajuda}
                        disabled={salvar.ocupado || alterados || !execucao.r.execucao
                                  || Boolean(execucao.r.resumo.bloqueio_publicacao)}
                        onClick={() => { if (execucao.r.execucao) void gravar(execucao.controles, execucao.r.execucao) }}
                        className="rounded-md px-4 py-2 text-sm font-semibold disabled:cursor-not-allowed disabled:opacity-50"
                        style={{ background: "var(--cor-info)", color: "var(--cartao)" }}>
                  {salvar.ocupado ? "Salvando…" : t.salvar_botao}
                </button>
                <p className="text-xs" style={suave}>{t.salvar_ajuda}</p>
                <RecadoDoEditor recado={salvar.recado} />
              </div>
            )}
            {spec && execucao.tipo === "pronto" && <Resultado r={execucao.r} spec={spec} />}
          </div>
        </>
      )}
    </div>
  )
}

function PainelPerfil({ spec, perfil, erro, aplicar }: {
  spec: CriacaoSpec; perfil: EstadoPerfil; erro: string | null; aplicar: (v: Valores) => void
}) {
  const t = spec.textos
  const inicial = spec.perfis.some((p) => p.nome === perfil.ativo) ? perfil.ativo : spec.perfis[0]?.nome ?? ""
  const [escolhido, setEscolhido] = useState(inicial)
  const medido = spec.perfis.find((p) => p.nome === escolhido)
  return (
    <section className="mt-6 rounded-lg border p-4" style={caixa} aria-label={t.titulo_perfil}>
      <div className="flex flex-wrap items-center gap-3">
        <h3 className="font-semibold">{t.titulo_perfil}</h3>
        <span data-testid="selo-perfil" className="rounded-full px-2 py-0.5 text-xs font-semibold"
              style={{ color: corDoTom(perfil.tom), border: `1px solid ${corDoTom(perfil.tom)}` }}>
          {perfil.selo}
        </span>
      </div>
      <div className="mt-3 flex flex-wrap items-end gap-2">
        <label className="flex flex-col gap-1 text-sm">
          <span style={suave}>Perfil</span>
          <select value={escolhido} onChange={(e) => setEscolhido(e.target.value)}
                  className="rounded-md border px-2 py-1.5 text-sm" style={campo}>
            {spec.perfis.map((p) => <option key={p.nome} value={p.nome}>{p.nome}</option>)}
          </select>
        </label>
        <button type="button" disabled={!medido} onClick={() => medido && aplicar(medido.valores)}
                className="rounded-md border px-3 py-1.5 text-sm" style={campo}>
          Aplicar perfil
        </button>
      </div>
      {medido?.ressalva && <p className="mt-1 text-xs" style={{ color: "var(--cor-alerta)" }}>{medido.ressalva}</p>}
      {perfil.personalizado && <p className="mt-2 text-sm" style={suave}>{perfil.personalizado}</p>}
      {perfil.alertas.length > 0 && (
        <ul className="mt-2 space-y-1 text-sm" aria-label="Alertas do perfil" style={{ color: "var(--cor-alerta)" }}>
          {perfil.alertas.map((a, i) => <li key={i}>⚠️ <TextoSimples texto={a} /></li>)}
        </ul>
      )}
      {erro && <p role="alert" className="mt-2 text-xs" style={{ color: "var(--cor-negativo)" }}>{erro}</p>}
    </section>
  )
}

function Controles({ spec, valores, mudar }: {
  spec: CriacaoSpec; valores: Valores; mudar: (chave: string, v: ValorControle) => void
}) {
  return (
    <section className="mt-6" aria-label="Parâmetros">
      <div className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {spec.parametros.map((p) => {
          if (p.depende_de && valores[p.depende_de] !== true) return null
          const bloqueado = Boolean(p.exige_historico && !spec.historico_disponivel)
          return <Controle key={p.chave} p={p} valor={valores[p.chave]} bloqueado={bloqueado} mudar={mudar} />
        })}
      </div>
    </section>
  )
}

function Controle({ p, valor, bloqueado, mudar }: {
  p: ParametroCriacao; valor: ValorControle | undefined; bloqueado: boolean; mudar: (chave: string, v: ValorControle) => void
}) {
  const ajuda = p.ajuda ?? undefined
  if (p.tipo === "booleano") {
    return (
      <label className="flex items-start gap-2 text-sm" title={ajuda}>
        <input type="checkbox" checked={valor === true} disabled={bloqueado}
               onChange={(e) => mudar(p.chave, e.target.checked)} className="mt-1" />
        <span>{p.rotulo}</span>
      </label>
    )
  }
  if (p.tipo === "opcao") {
    return (
      <label className="flex flex-col gap-1 text-sm" title={ajuda}>
        <span style={suave}>{p.rotulo}</span>
        <select value={String(valor ?? "")} disabled={bloqueado} onChange={(e) => mudar(p.chave, e.target.value)}
                className="rounded-md border px-2 py-1.5 text-sm" style={campo}>
          {(p.opcoes ?? []).map((o) => <option key={o.valor} value={o.valor}>{o.rotulo}</option>)}
        </select>
      </label>
    )
  }
  return (
    <label className="flex flex-col gap-1 text-sm" title={ajuda}>
      <span style={suave}>{p.rotulo}</span>
      <input type="number" value={String(valor ?? "")} disabled={bloqueado}
             min={p.min ?? undefined} max={p.max ?? undefined} step={p.passo}
             onChange={(e) => mudar(p.chave, e.target.value === "" ? "" : Number(e.target.value))}
             className="rounded-md border px-2 py-1.5 text-sm" style={campo} />
    </label>
  )
}

function Kpis({ id, kpis }: { id: string; kpis: KpiCriacao[] }) {
  return (
    <div className={`grid gap-3 sm:grid-cols-2 ${kpis.length === 5 ? "lg:grid-cols-5" : "lg:grid-cols-4"}`}>
      {kpis.map((k) => (
        <KpiCard key={k.id} id={`${id}-${k.id}`} titulo={k.rotulo} valor={k.valor} quebraValor
                 detalhe={k.detalhe ?? k.ajuda ?? ""} tom={k.alerta ? "alerta" : k.tom ?? "info"} />
      ))}
    </div>
  )
}

/** Tabela de registros já formatados pela API (as chaves são os cabeçalhos). */
function TabelaRegistros({ rotulo, linhas }: { rotulo: string; linhas: Record<string, string | number | null>[] }) {
  if (linhas.length === 0) return null
  const colunas: Coluna<Record<string, string | number | null>>[] = Object.keys(linhas[0]).map((k) => ({
    chave: k, rotulo: k, valor: (l) => l[k] ?? null,
  }))
  return <Tabela rotulo={rotulo} colunas={colunas} linhas={linhas} idLinha={(l) => String(Object.values(l)[0])} />
}

function Alocacao({ dados, prefixo }: { dados: DadosAlocacao; prefixo: string }) {
  return (
    <div>
      <h3 className="text-sm font-semibold">Por setor</h3>
      <GraficoPizza rotulo={`${prefixo}: alocação por setor`} dados={dados.setores} formatar={(v) => percentualDeFracao(v)} />
    </div>
  )
}

function Resultado({ r, spec }: { r: CriacaoResultado; spec: CriacaoSpec }) {
  const t = spec.textos
  return (
    <div>
      {r.erro && <p role="alert" style={{ color: "var(--cor-negativo)" }}>{r.erro}</p>}
      {r.vazio && <p style={suave}>{r.vazio}</p>}
      <Avisos avisos={r.avisos} />

      {r.revisao && (
        <Secao titulo={r.revisao.titulo} subtitulo={r.revisao.legenda}>
          <Kpis id="revisao" kpis={r.revisao.kpis} />
          {r.revisao.sem_ativo && <p className="mt-3 text-sm" style={suave}>{r.revisao.sem_ativo}</p>}
          <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {r.revisao.cards.map((c) => (
              <div key={c.ticker} data-testid={`revisao-${c.ticker}`} className="rounded-lg border p-3" style={caixa}>
                <div className="flex items-baseline justify-between gap-2">
                  <strong>{c.ticker}</strong><span className="text-lg font-semibold">{c.peso}</span>
                </div>
                <p className="text-xs" style={suave}>{c.categoria}{c.grupo ? ` · ${c.grupo}` : ""}</p>
                <p className="mt-1 text-sm" style={{ color: corDoTom(c.tom) }}>{c.score}</p>
                {c.situacao && <p className="mt-1 text-xs" style={suave}>{c.situacao}</p>}
              </div>
            ))}
          </div>
          {r.revisao.tabela.length > 0 && (
            <details className="mt-4">
              <summary className="cursor-pointer text-sm">Ver composição em tabela</summary>
              <div className="mt-2"><TabelaRegistros rotulo="Composição em tabela" linhas={r.revisao.tabela} /></div>
            </details>
          )}
          {r.revisao.metas.length > 0 && (
            <details className="mt-2">
              <summary className="cursor-pointer text-sm">Metas por categoria e composição obtida</summary>
              <div className="mt-2"><TabelaRegistros rotulo="Metas por categoria" linhas={r.revisao.metas} /></div>
            </details>
          )}
          {r.revisao.alocacao && <div className="mt-4"><Alocacao dados={r.revisao.alocacao} prefixo="Revisão" /></div>}
          <div className="mt-4"><BaixarJson dados={r.revisao.exportacao} /></div>
        </Secao>
      )}

      {r.macro?.contexto && <p className="mt-4 text-xs" style={suave}>{r.macro.contexto}</p>}
      {r.macro?.trajetoria && (
        <TrajetoriaMacro key={JSON.stringify(r.valores)} textos={r.macro.trajetoria} valores={r.valores} />
      )}

      {r.composicao && (
        <Secao titulo={t.titulos.composicao}>
          <Kpis id="composicao" kpis={r.composicao} />
        </Secao>
      )}

      {r.sem_carteira && <p className="mt-6 text-sm" style={{ color: "var(--cor-alerta)" }}>{r.sem_carteira}</p>}

      {r.selecionadas && (
        <Secao titulo={t.titulos.selecionadas} subtitulo={r.selecionadas.legenda}>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {r.selecionadas.cards.map((c) => (
              <div key={c.symbol} data-testid={`selecionada-${c.symbol}`} className="rounded-lg border p-3" style={caixa}>
                <div className="flex items-center gap-2">
                  <span className="relative inline-flex h-9 w-9 shrink-0 items-center justify-center overflow-hidden rounded-lg text-sm font-bold"
                        style={{ background: "color-mix(in srgb, #5B8DEF 25%, var(--cartao))" }}>
                    <span aria-hidden="true">{c.symbol.slice(0, 1)}</span>
                    {c.logo && (
                      <img src={c.logo} alt="" loading="lazy" className="absolute inset-0 h-full w-full bg-white object-contain"
                           onError={(e) => { e.currentTarget.style.display = "none" }} />
                    )}
                  </span>
                  <strong>{c.symbol}</strong><span className="ml-auto text-lg font-semibold">{c.peso}</span>
                </div>
                <p className="truncate text-sm" title={c.nome}>{c.nome}</p>
                <p className="text-xs" style={suave}>{c.setor} · {c.industria}</p>
                <dl className="mt-2 grid grid-cols-2 gap-x-3 gap-y-0.5 text-xs">
                  <dt style={suave}>Score</dt><dd>{c.score}</dd>
                  <dt style={suave}>Capital</dt><dd>{c.capital}</dd>
                  <dt style={suave}>Impacto macro</dt><dd>{c.impacto_macro}</dd>
                  <dt style={suave}>Giro</dt><dd>{c.giro}</dd>
                </dl>
              </div>
            ))}
          </div>
        </Secao>
      )}

      {r.piso && (
        <Secao titulo={t.titulos.piso} subtitulo={r.piso.legenda}>
          {r.piso.reprovados.length > 0 && (
            <ul className="space-y-1 text-sm">
              {r.piso.reprovados.map((x) => <li key={x.ticker}>❌ <strong>{x.ticker}</strong> ({x.industria}): {x.motivo}</li>)}
            </ul>
          )}
          {r.piso.substituicoes.length > 0 && (
            <ul className="mt-2 space-y-1 text-sm">
              {r.piso.substituicoes.map((s) => (
                <li key={`${s.saiu}-${s.entrou}`}>🔁 <strong>{s.entrou}</strong> entra no lugar de <strong>{s.saiu}</strong> ({s.industria})</li>
              ))}
            </ul>
          )}
          {r.piso.sem_substituto && <p className="mt-2 text-sm" style={suave}>{r.piso.sem_substituto}</p>}
          {r.piso.afrouxado && (
            <div className="mt-2 text-sm">
              <TextoSimples texto={r.piso.afrouxado.texto} />
              <ul className="mt-1 space-y-1">
                {r.piso.afrouxado.linhas.map((x) => (
                  <li key={x.ticker}><strong>{x.ticker}</strong> ({x.industria}): {x.motivo} · {x.cessao}</li>
                ))}
              </ul>
            </div>
          )}
          {r.piso.preservada && <p className="mt-2 text-sm" style={suave}>{r.piso.preservada}</p>}
        </Secao>
      )}

      {r.portao && (
        <details open={r.portao.aberto} className="mt-8 rounded-lg border p-3" style={caixa}>
          <summary className="cursor-pointer font-semibold">{r.portao.titulo}</summary>
          <p className="mt-2 text-xs" style={suave}>{r.portao.legenda}</p>
          <ul className="mt-2 space-y-1 text-sm">
            {r.portao.linhas.map((l, i) => <li key={i}><TextoSimples texto={l.texto} /></li>)}
          </ul>
        </details>
      )}

      {r.resumo && (
        <Secao titulo={t.titulos.resumo}>
          <Kpis id="resumo" kpis={r.resumo.kpis} />
          {r.resumo.bloqueio_publicacao && (
            <p className="mt-3 text-sm" style={{ color: "var(--cor-negativo)" }}>{r.resumo.bloqueio_publicacao}</p>
          )}
        </Secao>
      )}

      {r.alocacao && <div className="mt-6"><Alocacao dados={r.alocacao} prefixo="Carteira" /></div>}

      {r.dispersao && r.dispersao.length > 0 && (
        <Secao titulo={t.titulos.dispersao}>
          <GraficoDispersao rotulo={t.titulos.dispersao}
                            pontos={r.dispersao.map((p) => ({ x: p.x, y: p.y, nome: p.nome, grupo: p.setor, tamanho: p.peso }))}
                            rotuloX={t.rotulos_dispersao.coverage ?? "x"} rotuloY={t.rotulos_dispersao.entry_score ?? "y"}
                            rotuloGrupo={t.rotulos_dispersao.sector_group} rotuloTamanho={t.rotulos_dispersao.weight}
                            formatarTamanho={(v) => percentualDeFracao(v)} altura={430} />
        </Secao>
      )}

      {r.validacao && (
        <Secao titulo={t.titulos.validacao}>
          {r.validacao.texto && <p className="text-sm">{r.validacao.texto}</p>}
          {r.validacao.aviso && <p className="mt-1 text-sm" style={suave}>{r.validacao.aviso}</p>}
          {r.validacao.disponivel && <div className="mt-3"><ValidacaoHistoricaEua /></div>}
        </Secao>
      )}

    </div>
  )
}

const pctInteiro = (v: Valor) => `${Number(v).toFixed(0)}%`

/** Os três fundos de índice do estudo, prontos para salvar. Fica antes da criação com
 *  empresas e não muda nada nela. */
function SecaoCarteiraEstudo({ s, aoSalvar }: { s: CarteiraEstudoUS; aoSalvar: () => void }) {
  const salvar = useAcaoEditor(aoSalvar)
  const colunas: Coluna<FundoEstudoUS>[] = [
    { chave: "ticker", rotulo: s.colunas.ticker, valor: (l) => l.ticker },
    { chave: "nome", rotulo: s.colunas.nome, valor: (l) => l.nome },
    { chave: "carteira_pct", rotulo: s.colunas.carteira_pct, valor: (l) => l.carteira_pct, formatar: pctInteiro },
    { chave: "patrimonio_pct", rotulo: s.colunas.patrimonio_pct, valor: (l) => l.patrimonio_pct, formatar: pctInteiro },
  ]
  return (
    <section className="mt-6" aria-label={s.titulo}>
      <h3 className="text-sm font-bold">{s.titulo}</h3>
      <p className="mt-1 text-xs" style={suave}>{s.legenda}</p>
      <div className="mt-2">
        <Tabela rotulo={s.titulo} colunas={colunas} linhas={s.tabela} idLinha={(l) => l.ticker} />
      </div>
      <ul className="mt-2 list-disc rounded-md border p-2 pl-6 text-sm" style={caixa}>
        {s.limites.map((l) => <li key={l}>{l}</li>)}
      </ul>
      <div className="mt-3 space-y-2">
        <button type="button" title={s.salvar.ajuda} disabled={salvar.ocupado}
                onClick={() => void salvar.rodar(salvarCarteiraEstudoUS)}
                className="rounded-md px-4 py-2 text-sm font-semibold disabled:cursor-not-allowed disabled:opacity-50"
                style={{ background: "var(--cor-info)", color: "var(--cartao)" }}>
          {salvar.ocupado ? "Salvando…" : s.salvar.botao}
        </button>
        <p className="text-xs" style={suave}>{s.salvar.ajuda}</p>
        <RecadoDoEditor recado={salvar.recado} />
      </div>
    </section>
  )
}
