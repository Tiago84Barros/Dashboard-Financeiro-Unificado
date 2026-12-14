import { useEffect, useRef, useState } from "react"
import { Avisos } from "@/kit/Avisos"
import { CarregaDados } from "@/kit/CarregaDados"
import { KpiCard } from "@/kit/KpiCard"
import { Tabela } from "@/kit/Tabela"
import type { Coluna, Valor } from "@/kit/Tabela"
import { TextoSimples } from "@/kit/TextoSimples"
import { corDoTom } from "@/lib/tons"
import { HistoricoCarteiraPadrao } from "@/telas/configuracoes/HistoricoCarteiraPadrao"
import { DetalhesTecnicos } from "@/telas/investimentos/Risco"
import { buscarCriacaoB3, buscarEstadoCriacaoB3, rodarCriacaoB3 } from "./api"
import type {
  CartaoRotaB3, CelulaB3, CriacaoSpecB3, EstadoCriacaoB3, NotaFatoresB3, ParametroCriacaoB3, ResultadoCriacaoB3, RotaValorB3,
  ValorControleB3,
} from "./tipos"

// Aba 🚀 Criação de Portfólio de Empresas B3 (etapas 6c1 e 3b). Monta a
// configuração e gera o portfólio no servidor, sem gravar nada. Selo do perfil,
// quadro de aprovação e a seleção são regra da API (core/criacao_portfolio_b3,
// core/b3_geracao_runner); a estratégia líder de cada segmento e salvar a
// carteira-padrão seguem no Streamlit.

type Valores = Record<string, ValorControleB3>

const suave = { color: "var(--texto-suave)" }
const borda = { borderColor: "var(--borda)" }
const caixa = { ...borda, background: "var(--cartao)" }
const campo = { ...borda, background: "var(--cartao)", color: "var(--texto)" } as const
const ESPERA_ESTADO_MS = 300
const NUMERO = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 2 })

type Execucao =
  | { tipo: "ocioso" }
  | { tipo: "rodando" }
  | { tipo: "pronto"; r: ResultadoCriacaoB3 }
  | { tipo: "erro"; mensagem: string }

export function AbaCriacaoB3() {
  return (
    <CarregaDados buscar={buscarCriacaoB3}>
      {(spec) => <Criacao spec={spec} />}
    </CarregaDados>
  )
}

function Criacao({ spec }: { spec: CriacaoSpecB3 }) {
  const t = spec.textos
  const [valores, setValores] = useState<Valores>(spec.valores)
  const [estado, setEstado] = useState<EstadoCriacaoB3>({ perfil: spec.perfil, aprovacao: spec.aprovacao })
  const [erro, setErro] = useState<string | null>(null)
  const [execucao, setExecucao] = useState<Execucao>({ tipo: "ocioso" })
  const [estrategia, setEstrategia] = useState<string>(t.estrategias[0]?.chave ?? "")
  const primeira = useRef(true)
  // Só a resposta do último clique vale: uma resposta atrasada não cobre a mais nova.
  const rodada = useRef(0)

  // O selo e o quadro de aprovação são regra da API: pergunta de novo quando os controles param de mudar.
  useEffect(() => {
    if (primeira.current) {
      primeira.current = false
      return
    }
    let vivo = true
    const id = setTimeout(() => {
      buscarEstadoCriacaoB3(valores).then(
        (e) => { if (vivo) { setEstado(e); setErro(null) } },
        (e: unknown) => { if (vivo) setErro(e instanceof Error ? e.message : String(e)) },
      )
    }, ESPERA_ESTADO_MS)
    return () => { vivo = false; clearTimeout(id) }
  }, [valores])

  // Mexeu nos controles: o resultado deixa de valer e a resposta em curso é descartada.
  const trocar = (novos: Valores) => {
    rodada.current += 1
    setExecucao({ tipo: "ocioso" })
    setValores((atual) => ({ ...atual, ...novos }))
  }
  const mudar = (chave: string, v: ValorControleB3) => trocar({ [chave]: v })

  const rodar = () => {
    const n = ++rodada.current
    setExecucao({ tipo: "rodando" })
    rodarCriacaoB3(valores).then(
      (r) => { if (n === rodada.current) setExecucao({ tipo: "pronto", r }) },
      (e: unknown) => {
        if (n === rodada.current) setExecucao({ tipo: "erro", mensagem: e instanceof Error ? e.message : String(e) })
      },
    )
  }

  return (
    <div className="pt-4">
      <h2 className="text-xl font-semibold">{spec.titulo}</h2>
      <div className="mt-1 text-sm" style={suave}><TextoSimples texto={t.intro} /></div>
      {spec.metadados.length > 0 && (
        <dl className="mt-3 flex flex-wrap gap-x-6 gap-y-1 text-xs" style={suave}>
          {spec.metadados.map((m) => (
            <div key={m.rotulo} className="flex gap-1"><dt>{m.rotulo}:</dt><dd>{m.valor}</dd></div>
          ))}
        </dl>
      )}
      <Avisos avisos={spec.avisos} />
      {spec.vazio ? (
        <p className="mt-4" style={suave}>{spec.vazio}</p>
      ) : (
        <>
          <PainelPerfil spec={spec} estado={estado} erro={erro}
                        aplicar={trocar} />
          <Parametros spec={spec} valores={valores} estado={estado} mudar={mudar} />
          <div className="mt-6 flex flex-wrap items-center gap-3">
            <button type="button" onClick={rodar} disabled={execucao.tipo === "rodando"}
                    aria-describedby="nota-streamlit-b3"
                    className="rounded-md px-4 py-2 text-sm font-semibold disabled:opacity-60"
                    style={{ background: "var(--cor-info)", color: "var(--cartao)" }}>
              {t.rotulo_botao}
            </button>
            <span id="nota-streamlit-b3" className="text-xs" style={suave}>{t.nota_streamlit}</span>
          </div>
          <div className="mt-4">
            {execucao.tipo === "ocioso" && <p className="text-sm" style={suave}>{t.sem_execucao}</p>}
            {execucao.tipo === "rodando" && (
              <p role="status" className="text-sm" style={suave}>Gerando… {t.nota_demora}</p>
            )}
            {execucao.tipo === "erro" && (
              <p role="alert" style={{ color: "var(--cor-negativo)" }}>{execucao.mensagem}</p>
            )}
            {execucao.tipo === "pronto" && (
              <Resultado r={execucao.r} textos={t} estrategia={estrategia} escolher={setEstrategia} />
            )}
          </div>
        </>
      )}
      <DetalhesTecnicos detalhes={[...spec.detalhes, ...estado.aprovacao.detalhes]} />
      <HistoricoCarteiraPadrao classe="b3" />
    </div>
  )
}

function PainelPerfil({ spec, estado, erro, aplicar }: {
  spec: CriacaoSpecB3; estado: EstadoCriacaoB3; erro: string | null; aplicar: (v: Valores) => void
}) {
  const t = spec.textos
  const { perfil } = estado
  const inicial = spec.perfis.some((p) => p.nome === perfil.ativo) ? perfil.ativo : spec.perfis[0]?.nome ?? ""
  const [escolhido, setEscolhido] = useState(inicial)
  const medido = spec.perfis.find((p) => p.nome === escolhido)
  return (
    <section className="mt-6 rounded-lg border p-4" style={caixa}>
      <div className="flex flex-wrap items-center gap-3">
        <h3 className="font-semibold">{t.titulo_perfil}</h3>
        <span data-testid="selo-perfil" className="rounded-full px-2 py-0.5 text-xs font-semibold"
              style={{ color: corDoTom(perfil.tom), border: `1px solid ${corDoTom(perfil.tom)}` }}>
          Em uso · {perfil.selo}
        </span>
      </div>
      <p className="mt-1 text-xs" style={suave}>{t.ajuda_perfil}</p>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        {/* O título visível é o h3 acima; o nome do controle fica para o leitor de tela. */}
        <select aria-label={t.titulo_perfil} value={escolhido} onChange={(e) => setEscolhido(e.target.value)}
                className="rounded-md border px-2 py-1.5 text-sm" style={campo}>
          {spec.perfis.map((p) => <option key={p.nome} value={p.nome}>{p.nome}</option>)}
        </select>
        <button type="button" disabled={!medido} onClick={() => medido && aplicar(medido.valores)}
                className="rounded-md border px-3 py-1.5 text-sm" style={campo}>
          {t.rotulo_aplicar}
        </button>
      </div>
      {medido && (medido.evidencias.length > 0 || medido.ressalva) && (
        <details className="mt-3 text-sm">
          <summary className="cursor-pointer">Por que este perfil: o que foi medido</summary>
          <ul className="mt-1 list-disc space-y-1 pl-5">
            {medido.evidencias.map((ev, i) => <li key={i}><TextoSimples texto={ev} /></li>)}
          </ul>
          {medido.ressalva && (
            <div className="mt-2 text-xs" style={{ color: "var(--cor-alerta)" }}><TextoSimples texto={medido.ressalva} /></div>
          )}
        </details>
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

function Parametros({ spec, valores, estado, mudar }: {
  spec: CriacaoSpecB3; valores: Valores; estado: EstadoCriacaoB3; mudar: (chave: string, v: ValorControleB3) => void
}) {
  const t = spec.textos
  const visivel = (p: ParametroCriacaoB3) => !p.depende_de || valores[p.depende_de] === true
  const soltos = spec.parametros.filter((p) => !p.grupo && visivel(p))
  // O quadro de aprovação fecha o grupo que tem o critério de aprovação, como no Streamlit.
  const grupoAprovacao = spec.parametros.find((p) => p.chave === "pb3_criterio_aprov2")?.grupo
  return (
    <section className="mt-6" aria-label={t.titulo_parametros}>
      <h3 className="font-semibold">{t.titulo_parametros}</h3>
      <p className="mt-1 text-xs" style={suave}>{t.legenda_parametros}</p>
      <div className="mt-3 grid gap-4 lg:grid-cols-2">
        {spec.grupos.map((g) => (
          <fieldset key={g} className="rounded-lg border p-3" style={caixa}>
            <legend className="px-1 text-sm font-semibold">{g}</legend>
            <div className="grid gap-3 sm:grid-cols-2">
              {spec.parametros.filter((p) => p.grupo === g && visivel(p)).map((p) => (
                <Controle key={p.chave} p={p} valor={valores[p.chave]} mudar={mudar} />
              ))}
              {spec.gate_quali.grupo === g && (
                <div className="sm:col-span-2">
                  <label className="flex items-start gap-2 text-sm" title={spec.gate_quali.ajuda}>
                    <input type="checkbox" checked={false} disabled readOnly className="mt-1" />
                    <span style={suave}>{spec.gate_quali.rotulo}</span>
                  </label>
                  <p className="mt-1 pl-6 text-xs" style={{ color: "var(--cor-alerta)" }}>{spec.gate_quali.aviso}</p>
                </div>
              )}
            </div>
            {g === grupoAprovacao && (
              <details className="mt-3 rounded-md border p-2 text-sm" style={borda}>
                <summary className="cursor-pointer font-semibold">{t.titulo_aprovacao}</summary>
                <div className="mt-2 space-y-2 text-xs" style={suave}>
                  {estado.aprovacao.legendas.map((l, i) => <TextoSimples key={i} texto={l} />)}
                </div>
              </details>
            )}
          </fieldset>
        ))}
      </div>
      {soltos.length > 0 && (
        <div className="mt-3 grid gap-3 sm:grid-cols-2">
          {soltos.map((p) => <Controle key={p.chave} p={p} valor={valores[p.chave]} mudar={mudar} />)}
        </div>
      )}
    </section>
  )
}

function Controle({ p, valor, mudar }: {
  p: ParametroCriacaoB3; valor: ValorControleB3 | undefined; mudar: (chave: string, v: ValorControleB3) => void
}) {
  const ajuda = p.ajuda ?? undefined
  if (p.tipo === "booleano") {
    return (
      <label className="flex items-start gap-2 text-sm sm:col-span-2" title={ajuda}>
        <input type="checkbox" checked={valor === true} onChange={(e) => mudar(p.chave, e.target.checked)} className="mt-1" />
        <span>{p.rotulo}</span>
      </label>
    )
  }
  if (p.tipo === "opcao") {
    return (
      <label className="flex flex-col gap-1 text-sm" title={ajuda}>
        <span style={suave}>{p.rotulo}</span>
        <select value={String(valor ?? "")} onChange={(e) => mudar(p.chave, e.target.value)}
                className="rounded-md border px-2 py-1.5 text-sm" style={campo}>
          {(p.opcoes ?? []).map((o) => <option key={o.valor} value={o.valor}>{o.rotulo}</option>)}
        </select>
      </label>
    )
  }
  if (p.deslizante) {
    return (
      <label className="flex flex-col gap-1 text-sm" title={ajuda}>
        <span style={suave}>{p.rotulo}: <strong>{typeof valor === "number" ? NUMERO.format(valor) : String(valor ?? "")}</strong></span>
        <input type="range" value={Number(valor ?? p.padrao)} min={p.min ?? undefined} max={p.max ?? undefined}
               step={p.passo} onChange={(e) => mudar(p.chave, Number(e.target.value))} />
      </label>
    )
  }
  return (
    <label className="flex flex-col gap-1 text-sm" title={ajuda}>
      <span style={suave}>{p.rotulo}</span>
      <input type="number" value={String(valor ?? "")}
             min={p.min ?? undefined} max={p.max ?? undefined} step={p.passo}
             onChange={(e) => mudar(p.chave, e.target.value === "" ? "" : Number(e.target.value))}
             className="rounded-md border px-2 py-1.5 text-sm" style={campo} />
    </label>
  )
}

function Resultado({ r, textos, estrategia, escolher }: {
  r: ResultadoCriacaoB3
  textos: CriacaoSpecB3["textos"]
  estrategia: string
  escolher: (chave: string) => void
}) {
  return (
    <section aria-label="Resultado da geração" data-testid="resultado-b3">
      <Avisos avisos={r.avisos} />
      {r.erro && <p role="alert" className="mt-3" style={{ color: "var(--cor-negativo)" }}>{r.erro}</p>}
      {r.vazio && <p className="mt-3" style={suave}>{r.vazio}</p>}
      {!r.erro && !r.vazio && (
        <p className="mt-3 text-xs" style={suave}>Segmentos avaliados: {r.n_segmentos} · gerado em {r.gerado_em}</p>
      )}
      {(r.rota_valor || r.nota_fatores) && (
        <SeletorEstrategia textos={textos} estrategia={estrategia} escolher={escolher} />
      )}
      {estrategia === "rota_valor" && r.rota_valor && <SecaoRotaValor s={r.rota_valor} />}
      {estrategia === "nota_fatores" && r.nota_fatores && <SecaoNotaFatores s={r.nota_fatores} />}
      <DetalhesTecnicos detalhes={r.detalhes} />
    </section>
  )
}

const formatoCasas = (n: number) => new Intl.NumberFormat("pt-BR", { minimumFractionDigits: n, maximumFractionDigits: n })
const SEM_DADO = "N/D"

/** Número com as casas pedidas pela API ("%.1f" no Streamlit); texto passa como veio. */
function formatarCelula(casas: number | null) {
  const fmt = casas === null ? null : formatoCasas(casas)
  return (v: Valor) => {
    if (v === null || (typeof v === "number" && Number.isNaN(v))) return SEM_DADO
    if (typeof v === "number" && fmt) return fmt.format(v)
    return String(v)
  }
}

/** Colunas da renda safra a safra, com o formato do Streamlit: Safra inteira,
 *  "(R$)" sem casas, "(%)" com uma. */
function casasDaRenda(coluna: string): number | null {
  if (coluna === "Safra") return null
  if (coluna.endsWith("(R$)")) return 0
  if (coluna.endsWith("(%)")) return 1
  return null
}

/** O seletor do Streamlit (st.radio horizontal). A estratégia do modo legado
 *  aparece desligada, com o motivo, para a lista não esconder que ela existe. */
function SeletorEstrategia({ textos, estrategia, escolher }: {
  textos: CriacaoSpecB3["textos"]
  estrategia: string
  escolher: (chave: string) => void
}) {
  return (
    <fieldset className="mt-6 border-t pt-4" style={borda}>
      <legend className="text-sm font-semibold" title={textos.ajuda_estrategia}>Estratégia</legend>
      <p className="mt-1 text-xs" style={suave}>{textos.ajuda_estrategia}</p>
      <div className="mt-2 flex flex-wrap gap-x-5 gap-y-2 text-sm">
        {textos.estrategias.map((e) => {
          const legado = e.chave === textos.estrategia_legado
          return (
            <label key={e.chave} className="flex items-center gap-2" style={legado ? suave : undefined}>
              <input type="radio" name="estrategia-b3" value={e.chave} checked={estrategia === e.chave}
                     disabled={legado} onChange={() => escolher(e.chave)} />
              {e.rotulo}{legado && <span className="text-xs"> (só no modo antigo)</span>}
            </label>
          )
        })}
      </div>
    </fieldset>
  )
}

function colunasDaSecao(tabela: RotaValorB3["tabela"]): Coluna<Record<string, CelulaB3>>[] {
  return (tabela?.colunas ?? []).map((c) => ({
    chave: c.chave, rotulo: c.rotulo, valor: (l) => l[c.chave] ?? null, formatar: formatarCelula(c.casas),
    ...(c.ajuda ? { ajuda: c.ajuda } : {}),
  }))
}

function Cartoes({ cartoes, prefixo }: { cartoes: CartaoRotaB3[]; prefixo: string }) {
  if (cartoes.length === 0) return null
  return (
    <div className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
      {cartoes.map((c, i) => (
        <div key={c.titulo} title={c.ajuda}>
          <KpiCard id={`${prefixo}-${i}`} titulo={c.titulo} valor={c.valor} quebraValor detalhe={c.delta ?? ""}
                   tom={c.positivo === true ? "positivo" : c.positivo === false ? "negativo" : "info"} />
        </div>
      ))}
    </div>
  )
}

function SecaoNotaFatores({ s }: { s: NotaFatoresB3 }) {
  const tabela = s.tabela
  return (
    <section className="mt-6" aria-label={s.titulo}>
      <h3 className="text-sm font-bold">{s.titulo}</h3>
      <p className="mt-1 text-xs" style={suave}>{s.legenda}</p>
      <Avisos avisos={s.avisos} />
      <Cartoes cartoes={s.cartoes} prefixo="nf" />
      {s.leitura && <p className="mt-3 text-xs" style={suave}>{s.leitura}</p>}
      {s.acumulado && (
        <>
          <Cartoes cartoes={s.acumulado.cartoes} prefixo="nf-acum" />
          {s.acumulado.legenda && <p className="mt-2 text-xs" style={suave}>{s.acumulado.legenda}</p>}
        </>
      )}
      {s.rodape && <p className="mt-2 text-xs" style={suave}>{s.rodape}</p>}
      {s.vazio && <p className="mt-3 text-sm" style={suave}><TextoSimples texto={s.vazio} /></p>}
      {s.previa && (
        <div className="mt-3 rounded-md border p-2 text-sm" style={caixa}>🕒 <TextoSimples texto={s.previa} /></div>
      )}
      {s.safra && <p className="mt-3 text-xs" style={suave}><TextoSimples texto={s.safra} /></p>}
      {tabela && tabela.linhas.length > 0 && (
        <div className="mt-2">
          <Tabela rotulo={s.titulo} colunas={colunasDaSecao(tabela)} linhas={tabela.linhas}
                  idLinha={(l) => String(l["Ticker"] ?? Object.values(l)[0])} />
        </div>
      )}
    </section>
  )
}

function SecaoRotaValor({ s }: { s: RotaValorB3 }) {
  const linhasRenda = s.renda
  const colunasRenda: Coluna<Record<string, CelulaB3>>[] = linhasRenda.length === 0 ? [] : Object.keys(linhasRenda[0]).map((c) => ({
    chave: c, rotulo: c, valor: (l) => l[c] ?? null, formatar: formatarCelula(casasDaRenda(c)),
  }))
  const tabela = s.tabela
  const colunasRota = colunasDaSecao(tabela)
  return (
    <section className="mt-6" aria-label={s.titulo}>
      <h3 className="text-sm font-bold">{s.titulo}</h3>
      <p className="mt-1 text-xs" style={suave}>{s.legenda}</p>
      <Avisos avisos={s.avisos} />
      <Cartoes cartoes={s.cartoes} prefixo="rota" />
      {s.leitura && <p className="mt-3 text-xs" style={suave}>{s.leitura}</p>}
      {s.ressalva && (
        <div className="mt-2 rounded-md border p-2 text-sm" style={caixa}>ℹ️ <TextoSimples texto={s.ressalva} /></div>
      )}
      {linhasRenda.length > 0 && (
        <details className="mt-3 rounded-md border p-2 text-sm" style={borda}>
          <summary className="cursor-pointer">Renda e retorno safra a safra</summary>
          <div className="mt-2">
            <Tabela rotulo="Renda e retorno safra a safra" colunas={colunasRenda} linhas={linhasRenda}
                    idLinha={(l) => String(Object.values(l)[0])} />
          </div>
        </details>
      )}
      {s.rodape && <p className="mt-2 text-xs" style={suave}>{s.rodape}</p>}
      {s.vazio && <p className="mt-3 text-sm" style={suave}>{s.vazio}</p>}
      {s.previa && (
        <div className="mt-3 rounded-md border p-2 text-sm" style={caixa}>🕒 <TextoSimples texto={s.previa} /></div>
      )}
      {s.safra && <p className="mt-3 text-xs" style={suave}>{s.safra}</p>}
      {tabela && tabela.linhas.length > 0 && (
        <div className="mt-2">
          <Tabela rotulo={s.titulo} colunas={colunasRota} linhas={tabela.linhas}
                  idLinha={(l) => String(l["Ticker"] ?? Object.values(l)[0])} />
        </div>
      )}
    </section>
  )
}
