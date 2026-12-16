import { ProgressoPortfolio } from "@/kit/ProgressoPortfolio"
import { useEffect, useRef, useState } from "react"
import { Avisos } from "@/kit/Avisos"
import { BaixarJson } from "@/kit/BaixarJson"
import { CarregaDados } from "@/kit/CarregaDados"
import { GraficoDispersao } from "@/kit/GraficoDispersao"
import { GraficoPizza } from "@/kit/GraficoPizza"
import { KpiCard } from "@/kit/KpiCard"
import { Secao } from "@/kit/Secao"
import { Tabela } from "@/kit/Tabela"
import type { Coluna } from "@/kit/Tabela"
import { TextoSimples } from "@/kit/TextoSimples"
import { percentualDeFracao } from "@/lib/format"
import { corDoTom } from "@/lib/tons"
import { salvarCarteiraPadraoUS } from "@/telas/configuracoes/carteiraPadraoApi"
import { HistoricoCarteiraPadrao } from "@/telas/configuracoes/HistoricoCarteiraPadrao"
import { RecadoDoEditor } from "@/telas/investimentos/EditoresComum"
import { useAcaoEditor } from "@/telas/investimentos/useAcaoEditor"
import { DetalhesTecnicos } from "@/kit/DetalhesTecnicos"
import { buscarCriacao, buscarPerfil, rodarCriacao } from "./api"
import type {
  CriacaoResultado, CriacaoSpec, DadosAlocacao, EstadoPerfil, KpiCriacao, LinhaAuditoria,
  ParametroCriacao, Travessia, ValorControle, ValorTabela,
} from "./tipos"
import { TrajetoriaMacro } from "./TrajetoriaMacro"
import { ValidacaoHistoricaEua } from "./ValidacaoHistorica"

// Aba 🚀 Criação de Portfólio (etapa 5c). Rodar é só leitura: os controles vão na URL de
// um GET, a API roda a mesma regra do Streamlit e devolve tudo pronto. O botão 💾 manda
// à API só os controles da execução; ela grava o resultado que guardou do Rodar.

type Valores = Record<string, ValorControle>

const suave = { color: "var(--texto-suave)" }
const borda = { borderColor: "var(--borda)" }
const caixa = { ...borda, background: "var(--cartao)" }
const campo = { ...borda, background: "var(--cartao)", color: "var(--texto)" } as const
const ESPERA_PERFIL_MS = 300
const INTEIRO = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 0 })

/** Texto estável dos controles, na ordem da especificação, para comparar execuções. */
const assinatura = (parametros: ParametroCriacao[], v: Valores) =>
  JSON.stringify(parametros.map((p) => String(v[p.chave])))

export function AbaCriacao() {
  return (
    <CarregaDados buscar={buscarCriacao}>
      {(spec) => <Criacao spec={spec} />}
    </CarregaDados>
  )
}

type Execucao =
  | { tipo: "ocioso" }
  | { tipo: "rodando"; chave: string }
  | { tipo: "pronto"; r: CriacaoResultado; enviados: string; controles: Record<string, string> }
  | { tipo: "erro"; mensagem: string }

function Criacao({ spec }: { spec: CriacaoSpec }) {
  const t = spec.textos
  const [valores, setValores] = useState<Valores>(spec.valores)
  const [perfil, setPerfil] = useState<EstadoPerfil>(spec.perfil)
  const [erroPerfil, setErroPerfil] = useState<string | null>(null)
  const [execucao, setExecucao] = useState<Execucao>({ tipo: "ocioso" })
  const primeira = useRef(true)
  const rodada = useRef(0)
  // Salvar troca a versão ativa: o histórico relê e o "carteira salva" vem da resposta.
  const [salvas, setSalvas] = useState(0)
  const salvar = useAcaoEditor(() => setSalvas((n) => n + 1))

  const gravar = (controles: Record<string, string>, id: string) => salvar.rodar(async () => {
    const resposta = await salvarCarteiraPadraoUS(controles, id)
    setExecucao((atual) => (atual.tipo === "pronto" && atual.r.execucao === id && atual.r.resumo
      ? { ...atual, r: { ...atual.r, resumo: { ...atual.r.resumo, carteira_salva: resposta.carteira_salva } } }
      : atual))
    return resposta
  })

  // O selo do perfil é regra da API: pergunta de novo quando os controles param de mudar.
  useEffect(() => {
    if (primeira.current) {
      primeira.current = false
      return
    }
    let vivo = true
    const id = setTimeout(() => {
      buscarPerfil(valores).then(
        (p) => { if (vivo) { setPerfil(p); setErroPerfil(null) } },
        (e: unknown) => { if (vivo) setErroPerfil(e instanceof Error ? e.message : String(e)) },
      )
    }, ESPERA_PERFIL_MS)
    return () => { vivo = false; clearTimeout(id) }
  }, [valores])

  const mudar = (chave: string, v: ValorControle) => setValores((atual) => ({ ...atual, [chave]: v }))

  const rodar = () => {
    const n = ++rodada.current
    const enviados = assinatura(spec.parametros, valores)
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

  const alterados = execucao.tipo === "pronto" && execucao.enviados !== assinatura(spec.parametros, valores)

  return (
    <div>
      <h2 className="text-xl font-semibold">{spec.titulo}</h2>
      <p className="mt-1 text-sm" style={suave}>{t.intro}</p>
      <p className="mt-1 text-sm" style={suave}>{t.duas_etapas}</p>
      <div className="mt-2" style={suave}><TextoSimples texto={t.universo_acoes} /></div>
      {spec.metadados.length > 0 && (
        <dl className="mt-3 flex flex-wrap gap-x-6 gap-y-1 text-xs" style={suave}>
          {spec.metadados.map((m) => (
            <div key={m.rotulo} className="flex gap-1"><dt>{m.rotulo}:</dt><dd>{m.valor}</dd></div>
          ))}
        </dl>
      )}
      <Avisos avisos={spec.avisos} />
      <DetalhesTecnicos detalhes={spec.detalhes} />
      {spec.vazio ? (
        <p className="mt-4" style={suave}>{spec.vazio}</p>
      ) : (
        <>
          <PainelPerfil spec={spec} perfil={perfil} erro={erroPerfil}
                        aplicar={(v) => setValores((atual) => ({ ...atual, ...v }))} />
          <Controles spec={spec} valores={valores} mudar={mudar} />
          <div className="mt-6 flex flex-wrap items-center gap-3">
            <button type="button" onClick={rodar} disabled={execucao.tipo === "rodando"}
                    className="rounded-md px-4 py-2 text-sm font-semibold disabled:opacity-60"
                    style={{ background: "var(--cor-info)", color: "var(--cartao)" }}>
              🚀 Rodar Criação de Portfólio
            </button>
            <span className="text-xs" style={suave}>{t.nota_streamlit}</span>
          </div>
          {alterados && <p className="mt-3 text-sm" style={{ color: "var(--cor-alerta)" }}>{t.parametros_alterados}</p>}
          <div className="mt-4">
            {execucao.tipo === "ocioso" && <TextoSimples texto={t.sem_execucao} />}
            {execucao.tipo === "rodando" && (
              <ProgressoPortfolio modo="us" chave={execucao.chave} nota={t.nota_demora} />
            )}
            {execucao.tipo === "erro" && (
              <p role="alert" style={{ color: "var(--cor-negativo)" }}>{execucao.mensagem}</p>
            )}
            {execucao.tipo === "pronto" && execucao.r.resumo && (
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
            {execucao.tipo === "pronto" && <Resultado r={execucao.r} spec={spec} />}
          </div>
          <details className="mt-8 rounded-lg border p-3" style={caixa}>
            <summary className="cursor-pointer font-semibold">{t.titulos.metodologia}</summary>
            <div className="mt-2"><TextoSimples texto={t.metodologia} /></div>
          </details>
        </>
      )}
      {/* O resultado compara a carteira com a ativa ("carteira_salva"): outra versão ativa o deixa velho. */}
      <HistoricoCarteiraPadrao key={salvas} classe="us" aoRestaurar={() => {
        rodada.current += 1
        setExecucao({ tipo: "ocioso" })
      }} />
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
      <p className="mt-1 text-xs" style={suave}>{t.ajuda_perfil}</p>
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
      {medido && (
        <>
          <p className="mt-2 text-sm">{medido.resumo}</p>
          {medido.ressalva && <p className="mt-1 text-xs" style={{ color: "var(--cor-alerta)" }}>{medido.ressalva}</p>}
          {medido.evidencias.length > 0 && (
            <details className="mt-2 text-sm">
              <summary className="cursor-pointer">{t.titulo_evidencias}</summary>
              <ul className="mt-1 list-disc space-y-1 pl-5">
                {medido.evidencias.map((ev, i) => <li key={i}><TextoSimples texto={ev} /></li>)}
              </ul>
            </details>
          )}
        </>
      )}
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
      <p className="text-xs" style={suave}>{spec.textos.legenda_parametros}</p>
      <div className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {spec.parametros.map((p) => {
          if (p.depende_de && valores[p.depende_de] !== true) return null
          const bloqueado = Boolean(p.exige_historico && !spec.historico_disponivel)
          return <Controle key={p.chave} p={p} valor={valores[p.chave]} bloqueado={bloqueado} mudar={mudar} />
        })}
      </div>
      <p className="mt-2 text-xs" style={suave}>{spec.textos.legenda_tetos}</p>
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
    <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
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

const casas = (n: number) => new Intl.NumberFormat("pt-BR", { minimumFractionDigits: n, maximumFractionDigits: n })
const UMA_CASA = casas(1)
const DUAS_CASAS = casas(2)
const vazioTabela = (v: ValorTabela) => v === null || (typeof v === "number" && Number.isNaN(v))

/** Formatação das colunas da Travessia, a mesma do Streamlit: margens com "%.1f%%",
 *  razão com duas casas (já arredondada na API), estilos com "%.1f". */
function formatarCiclo(chave: string, pct: boolean) {
  return (v: ValorTabela) => {
    if (vazioTabela(v)) return "N/D"
    if (typeof v !== "number") return String(v)
    if (pct) return `${UMA_CASA.format(v)}%`
    if (chave === "razao") return DUAS_CASAS.format(v)
    return INTEIRO.format(v)
  }
}

function SecaoTravessia({ titulo, dados }: { titulo: string; dados: Travessia }) {
  const { ciclo, estilos } = dados
  const colunasCiclo: Coluna<Record<string, ValorTabela>>[] = dados.colunas_ciclo.map((c) => ({
    chave: c.chave, rotulo: c.rotulo, valor: (l) => l[c.chave] ?? null, formatar: formatarCiclo(c.chave, c.pct),
  }))
  const colunasEstilos: Coluna<Record<string, ValorTabela>>[] = (estilos?.colunas ?? []).map((c) => ({
    chave: c, rotulo: c, valor: (l) => l[c] ?? null,
    formatar: estilos?.numericas.includes(c) ? (v) => (vazioTabela(v) ? "N/D" : UMA_CASA.format(Number(v))) : undefined,
  }))
  return (
    <Secao titulo={titulo}>
      <h3 className="text-sm font-semibold">{dados.titulo_ciclo}</h3>
      {!ciclo.medido ? (
        ciclo.legenda && <p className="mt-1 text-sm" style={suave}>{ciclo.legenda}</p>
      ) : (
        <>
          <div className="mt-2 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {ciclo.cards.map((c) => (
              <KpiCard key={c.id} id={`ciclo-${c.id}`} titulo={c.rotulo} valor={c.valor} detalhe={c.detalhe ?? ""} tom="info" />
            ))}
          </div>
          {ciclo.legenda && <div className="mt-2 text-xs" style={suave}><TextoSimples texto={ciclo.legenda} /></div>}
          {ciclo.linhas.length > 0 && (
            <div className="mt-3">
              <Tabela rotulo={dados.titulo_ciclo} colunas={colunasCiclo} linhas={ciclo.linhas}
                      idLinha={(l) => String(l.ticker)} alturaMax={420} />
              {ciclo.ordem && <p className="mt-1 text-xs" style={suave}>{ciclo.ordem}</p>}
            </div>
          )}
        </>
      )}
      {estilos && (
        <details className="mt-4 rounded-lg border p-3" style={caixa}>
          <summary className="cursor-pointer font-semibold">{estilos.titulo}</summary>
          <div className="mt-2">
            <Tabela rotulo={estilos.titulo} colunas={colunasEstilos} linhas={estilos.linhas}
                    idLinha={(l) => String(l[estilos.colunas[0]])} alturaMax={420} />
          </div>
          <p className="mt-2 text-xs" style={suave}>{estilos.legenda}</p>
        </details>
      )}
    </Secao>
  )
}

function Alocacao({ dados, prefixo }: { dados: DadosAlocacao; prefixo: string }) {
  return (
    <div className="grid gap-4 md:grid-cols-2">
      <div>
        <h3 className="text-sm font-semibold">Por ativo</h3>
        <GraficoPizza rotulo={`${prefixo}: alocação por ativo`} dados={dados.ativos} formatar={(v) => percentualDeFracao(v)} />
      </div>
      <div>
        <h3 className="text-sm font-semibold">Por setor</h3>
        <GraficoPizza rotulo={`${prefixo}: alocação por setor`} dados={dados.setores} formatar={(v) => percentualDeFracao(v)} />
      </div>
    </div>
  )
}

const COLUNAS_AUDITORIA: [keyof LinhaAuditoria, string][] = [
  ["industria", "Indústria"], ["setor", "Setor"], ["status", "Status"], ["empresas", "Empresas"],
  ["lideres", "Líderes"], ["score_lideres", "Score dos líderes"], ["vantagem", "Vantagem"],
  ["cobertura", "Cobertura"], ["spread", "Spread"], ["rank_ic", "Rank-IC"], ["motivo", "Motivo"],
]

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

      {r.filtros && (
        <Secao titulo={t.titulos.filtros} subtitulo={r.filtros.resumo?.legenda}>
          {r.filtros.resumo && (
            <Tabela rotulo="Filtros do universo" linhas={r.filtros.resumo.linhas} idLinha={(l) => l.criterio}
                    colunas={[
                      { chave: "criterio", rotulo: "Critério", valor: (l) => l.criterio },
                      { chave: "removidas", rotulo: "Removidas", valor: (l) => l.removidas, alinhar: "dir",
                        formatar: (v) => (typeof v === "number" ? INTEIRO.format(v) : String(v)) },
                    ]} />
          )}
          <div className="mt-3"><TextoSimples texto={r.filtros.tratamento} /></div>
        </Secao>
      )}

      {r.auditoria && (
        <Secao titulo={t.titulos.auditoria} subtitulo={r.auditoria.legenda}>
          <Tabela rotulo="Auditoria por indústria" linhas={r.auditoria.linhas} alturaMax={420}
                  idLinha={(l) => `${l.setor}|${l.industria}`}
                  colunas={COLUNAS_AUDITORIA.map(([chave, rotulo]) => ({
                    chave, rotulo, valor: (l: LinhaAuditoria) => l[chave],
                    ajuda: chave === "rank_ic" ? t.rank_ic_ajuda : undefined,
                  }))} />
        </Secao>
      )}

      {r.sem_carteira && <p className="mt-6 text-sm" style={{ color: "var(--cor-alerta)" }}>{r.sem_carteira}</p>}

      {r.selecionadas && (
        <Secao titulo={t.titulos.selecionadas} subtitulo={r.selecionadas.legenda}>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {r.selecionadas.cards.map((c) => (
              <div key={c.symbol} data-testid={`selecionada-${c.symbol}`} className="rounded-lg border p-3" style={caixa}>
                <div className="flex items-baseline justify-between gap-2">
                  <strong>{c.symbol}</strong><span className="text-lg font-semibold">{c.peso}</span>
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

      {r.travessia && <SecaoTravessia titulo={t.titulos.travessia} dados={r.travessia} />}

      {r.resumo && (
        <Secao titulo={t.titulos.resumo}>
          <Kpis id="resumo" kpis={r.resumo.kpis} />
          {r.resumo.bloqueio_publicacao && (
            <p className="mt-3 text-sm" style={{ color: "var(--cor-negativo)" }}>{r.resumo.bloqueio_publicacao}</p>
          )}
          {r.resumo.carteira_salva && <p className="mt-3 text-sm" style={suave}>{r.resumo.carteira_salva}</p>}
          {r.resumo.info && <p className="mt-2 text-xs" style={suave}>{r.resumo.info}</p>}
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
          <p className="text-sm">{r.validacao.texto}</p>
          {r.validacao.aviso && <p className="mt-1 text-sm" style={{ color: "var(--cor-alerta)" }}>{r.validacao.aviso}</p>}
          {r.validacao.disponivel && <div className="mt-3"><ValidacaoHistoricaEua /></div>}
        </Secao>
      )}

      <DetalhesTecnicos detalhes={r.detalhes} />
    </div>
  )
}
