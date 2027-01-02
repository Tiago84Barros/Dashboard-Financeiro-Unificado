import { AcoesPortfolio } from "@/kit/AcoesPortfolio"
import { useEffect, useMemo, useRef, useState } from "react"
import { Avisos } from "@/kit/Avisos"
import { CarteiraVisual } from "./CarteiraVisual"
import { Paineis } from "./Paineis"
import { SafrasVisual } from "./SafrasVisual"
import { GloboEmpresas } from "@/kit/GloboEmpresas"
import { ProgressoPortfolio } from "@/kit/ProgressoPortfolio"
import { Carregando, FalhaAoCarregar } from "@/kit/CarregaDados"
import { useDados } from "@/hooks/useDados"
import { KpiCard } from "@/kit/KpiCard"
import { Tabela } from "@/kit/Tabela"
import type { Coluna, Valor } from "@/kit/Tabela"
import { TextoSimples } from "@/kit/TextoSimples"
import { GraficoBarras } from "@/kit/GraficoBarras"
import { GraficoLinha } from "@/kit/GraficoLinha"
import { moeda, percentualFixo } from "@/lib/format"
import { corDoTom } from "@/lib/tons"
import { salvarCarteiraPadraoB3 } from "@/telas/configuracoes/carteiraPadraoApi"
import { HistoricoCarteiraPadrao } from "@/telas/configuracoes/HistoricoCarteiraPadrao"
import { RecadoDoEditor } from "@/telas/investimentos/EditoresComum"
import { DetalhesTecnicos } from "@/kit/DetalhesTecnicos"
import { useAcaoEditor } from "@/telas/investimentos/useAcaoEditor"
import { NotaDivisao } from "@/telas/investimentos/NotaDivisao"
import { buscarCriacaoB3, buscarEstadoCriacaoB3, rodarCriacaoB3 } from "./api"
import type {
  CartaoRotaB3, CelulaB3, CriacaoSpecB3, EstadoCriacaoB3, ParametroCriacaoB3, ResultadoCriacaoB3, RotaValorB3,
  SafrasB3, SalvarCarteiraB3, TabelaB3, ValorControleB3,
} from "./tipos"

// Aba 🚀 Criação de Portfólio de Empresas B3. Uma carteira só, a da rota de
// valor: a lista a comprar, o salvar, os cartões das empresas e o desempenho
// safra a safra, na ordem do Streamlit. Selo do perfil e seleção são regra da
// API (core/criacao_portfolio_b3, core/b3_geracao_runner). O botão 💾 reenvia só
// o id da geração: a API grava a carteira que ela guardou (api/b3_gravacao,
// core/b3_carteira_gravacao).

type Valores = Record<string, ValorControleB3>

/** Fixo aqui, igual ao da API: o cabeçalho e o globo não esperam os controles. */
const TITULO = "🚀 Criação de Portfólio"
const SEM_VALORES: Valores = {}
const suave = { color: "var(--texto-suave)" }
const borda = { borderColor: "var(--borda)" }
const caixa = { ...borda, background: "var(--cartao)" }
const campo = { ...borda, background: "var(--cartao)", color: "var(--texto)" } as const
const ESPERA_ESTADO_MS = 300
const NUMERO = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 2 })

type Execucao =
  | { tipo: "ocioso" }
  | { tipo: "rodando"; chave: string }
  | { tipo: "pronto"; r: ResultadoCriacaoB3 }
  | { tipo: "erro"; mensagem: string }

export function AbaCriacaoB3() {
  const { estado: carga, recarregar } = useDados(buscarCriacaoB3)
  const spec = carga.tipo === "ok" ? carga.dados : null
  const t = spec?.textos
  const [opcoes, setOpcoes] = useState(false)
  // null enquanto valem os da API.
  const [mudados, setMudados] = useState<Valores | null>(null)
  const valores = mudados ?? spec?.valores ?? SEM_VALORES
  const [estadoNovo, setEstado] = useState<EstadoCriacaoB3 | null>(null)
  const estado = estadoNovo ?? spec
  const [erro, setErro] = useState<string | null>(null)
  const [execucao, setExecucao] = useState<Execucao>({ tipo: "ocioso" })
  // Salvar troca a versão ativa: o histórico da carteira-modelo relê.
  const [salvas, setSalvas] = useState(0)
  // Só a resposta do último clique vale: uma resposta atrasada não cobre a mais nova.
  const rodada = useRef(0)

  // O selo do perfil é regra da API: pergunta de novo quando os controles param de mudar.
  useEffect(() => {
    if (!mudados) return
    let vivo = true
    const id = setTimeout(() => {
      buscarEstadoCriacaoB3(mudados).then(
        (e) => { if (vivo) { setEstado(e); setErro(null) } },
        (e: unknown) => { if (vivo) setErro(e instanceof Error ? e.message : String(e)) },
      )
    }, ESPERA_ESTADO_MS)
    return () => { vivo = false; clearTimeout(id) }
  }, [mudados])

  // Mexeu nos controles: o resultado deixa de valer e a resposta em curso é descartada.
  const trocar = (novos: Valores) => {
    rodada.current += 1
    setExecucao({ tipo: "ocioso" })
    setMudados((atual) => ({ ...(atual ?? spec?.valores), ...novos }))
  }
  const mudar = (chave: string, v: ValorControleB3) => trocar({ [chave]: v })
  const rodar = () => {
    const n = ++rodada.current
    const chave = crypto.randomUUID()
    setExecucao({ tipo: "rodando", chave })
    rodarCriacaoB3(valores, chave).then(
      (r) => { if (n === rodada.current) setExecucao({ tipo: "pronto", r }) },
      (e: unknown) => {
        if (n === rodada.current) setExecucao({ tipo: "erro", mensagem: e instanceof Error ? e.message : String(e) })
      },
    )
  }

  return (
    <div>
      <h2 className="text-xl font-semibold">{spec?.titulo ?? TITULO}</h2>
      <Avisos avisos={spec?.avisos ?? []} />
      {spec && <NotaDivisao mercado="b3" />}
      {carga.tipo === "carregando" && <div className="mt-4"><Carregando discreto /></div>}
      {carga.tipo === "erro" && <div className="mt-4"><FalhaAoCarregar mensagem={carga.mensagem} recarregar={recarregar} /></div>}
      {spec && (
        <AcoesPortfolio gerar={rodar} vazio={!!spec.vazio} bloqueado={execucao.tipo === "rodando"}
                        opcoes={opcoes} setOpcoes={setOpcoes} />
      )}
      {spec && estado && opcoes && (
        <div className="space-y-4">
          {!spec.vazio && (
            <>
              <PainelPerfil spec={spec} estado={estado} erro={erro} aplicar={trocar} />
              <Parametros spec={spec} valores={valores} mudar={mudar} />
            </>
          )}
          <DetalhesTecnicos detalhes={spec.detalhes} />
          <HistoricoCarteiraPadrao key={salvas} classe="b3" />
        </div>
      )}
      {spec?.vazio && <p className="mt-4" style={suave}>{spec.vazio}</p>}
      <div className="mt-4">
        {execucao.tipo === "rodando" && (
          <ProgressoPortfolio modo="b3" key={execucao.chave} chave={execucao.chave} nota={t?.nota_demora ?? ""} />
        )}
        <GloboEmpresas mercado="b3" fase={execucao.tipo}
                       selecionadas={execucao.tipo === "pronto" ? escolhidas(execucao.r) : undefined} />
        {execucao.tipo === "erro" && (
          <p role="alert" style={{ color: "var(--cor-negativo)" }}>{execucao.mensagem}</p>
        )}
        {execucao.tipo === "pronto" && <Resultado r={execucao.r} aoSalvar={() => setSalvas((n) => n + 1)} />}
      </div>
    </div>
  )
}

/** As empresas da carteira a comprar, para o globo. */
function escolhidas(r: ResultadoCriacaoB3) {
  return r.rota_valor?.tabela?.linhas.map((l) => ({ ticker: String(l["Ticker"]), peso: null }))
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

function Parametros({ spec, valores, mudar }: {
  spec: CriacaoSpecB3; valores: Valores; mudar: (chave: string, v: ValorControleB3) => void
}) {
  const t = spec.textos
  const visivel = (p: ParametroCriacaoB3) => !p.depende_de || valores[p.depende_de] === true
  const soltos = spec.parametros.filter((p) => !p.grupo && visivel(p))
  return (
    <details className="mt-6 rounded-lg border px-4 py-3" style={borda}>
      <summary className="cursor-pointer font-semibold">{t.titulo_parametros}</summary>
      <p className="mt-1 text-xs" style={suave}>{t.legenda_parametros}</p>
      <div className="mt-3 grid gap-4 lg:grid-cols-2">
        {spec.grupos.map((g) => (
          <fieldset key={g} className="rounded-lg border p-3" style={caixa}>
            <legend className="px-1 text-sm font-semibold">{g}</legend>
            <div className="grid gap-3 sm:grid-cols-2">
              {spec.parametros.filter((p) => p.grupo === g && visivel(p)).map((p) => (
                <Controle key={p.chave} p={p} valor={valores[p.chave]} mudar={mudar} />
              ))}
            </div>
          </fieldset>
        ))}
      </div>
      {soltos.length > 0 && (
        <div className="mt-3 grid gap-3 sm:grid-cols-2">
          {soltos.map((p) => <Controle key={p.chave} p={p} valor={valores[p.chave]} mudar={mudar} />)}
        </div>
      )}
    </details>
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

function Resultado({ r, aoSalvar }: { r: ResultadoCriacaoB3; aoSalvar: () => void }) {
  const rota = r.rota_valor
  const salvar = rota?.salvar
  return (
    <section aria-label="Resultado da geração" data-testid="resultado-b3">
      <Avisos avisos={r.avisos} />
      {r.erro && <p role="alert" className="mt-3" style={{ color: "var(--cor-negativo)" }}>{r.erro}</p>}
      {r.vazio && <p className="mt-3" style={suave}>{r.vazio}</p>}
      {rota && <CarteiraAComprar s={rota} />}
      {rota?.painel && <Paineis p={rota.painel} />}
      {salvar && !r.erro && !r.vazio && <SalvarCarteira key={salvar.execucao} s={salvar} aoSalvar={aoSalvar} />}
      {r.safras && <SafraASafra s={r.safras} />}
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

/** Colunas no computador, uma por cartão, para caberem na mesma linha. Classes inteiras: o Tailwind lê o texto do arquivo. */
const COLUNAS = ["", "lg:grid-cols-1", "lg:grid-cols-2", "lg:grid-cols-3", "lg:grid-cols-4", "lg:grid-cols-5", "lg:grid-cols-6"]

function Cartoes({ cartoes, prefixo }: { cartoes: CartaoRotaB3[]; prefixo: string }) {
  if (cartoes.length === 0) return null
  return (
    <div className={`mt-3 grid gap-3 sm:grid-cols-2 ${COLUNAS[cartoes.length] ?? "lg:grid-cols-4"}`}>
      {cartoes.map((c, i) => (
        <div key={c.titulo} title={c.ajuda}>
          <KpiCard id={`${prefixo}-${i}`} titulo={c.titulo} valor={c.valor} quebraValor detalhe={c.delta ?? ""}
                   tom={c.positivo === true ? "positivo" : c.positivo === false ? "negativo" : "info"} />
        </div>
      ))}
    </div>
  )
}

/** 💾 Salvar como portfólio padrão: os cartões e a regra do botão vêm da API; o clique só
 *  reenvia o id da geração. Desligado com o motivo quando a carteira é inviável ou relaxada. */
function SalvarCarteira({ s, aoSalvar }: { s: SalvarCarteiraB3; aoSalvar: () => void }) {
  const salvar = useAcaoEditor(aoSalvar)
  return (
    <div className="mt-6 border-t pt-4" style={borda} aria-label={s.titulo} role="group"
         data-testid="salvar-carteira-b3">
      <h4 className="text-sm font-bold">{s.titulo}</h4>
      <p className="mt-1 text-xs" style={suave}>{s.legenda}</p>
      {s.cartoes.length > 0 && <Cartoes cartoes={s.cartoes} prefixo="salvar" />}
      <div className="mt-3 space-y-2">
        <button type="button" disabled={salvar.ocupado || !s.pode_salvar}
                title={s.motivo ?? undefined}
                onClick={() => { void salvar.rodar(() => salvarCarteiraPadraoB3(s.execucao)) }}
                className="rounded-md px-4 py-2 text-sm font-semibold disabled:cursor-not-allowed disabled:opacity-50"
                style={{ background: "var(--cor-info)", color: "var(--cartao)" }}>
          {salvar.ocupado ? "Salvando…" : s.rotulo}
        </button>
        {!s.pode_salvar && s.motivo && <p className="text-xs" style={suave}>{s.motivo}</p>}
        <RecadoDoEditor recado={salvar.recado} />
      </div>
    </div>
  )
}

function TabelaDaApi({ rotulo, tabela }: { rotulo: string; tabela: TabelaB3 }) {
  const colunas: Coluna<Record<string, CelulaB3>>[] = tabela.colunas.map((c) => ({
    chave: c.chave, rotulo: c.rotulo, valor: (l) => l[c.chave] ?? null, formatar: formatarCelula(c.casas),
    ...(c.ajuda ? { ajuda: c.ajuda } : {}),
  }))
  return (
    <Tabela rotulo={rotulo} colunas={colunas} linhas={tabela.linhas}
            idLinha={(l) => String(l["Ticker"] ?? Object.values(l)[0])} />
  )
}

/** A carteira a comprar: cartões da medição, a safra ou prévia e as empresas. */
function CarteiraAComprar({ s }: { s: RotaValorB3 }) {
  const renda: TabelaB3 = {
    colunas: Object.keys(s.renda[0] ?? {}).map((c) => ({ chave: c, rotulo: c, casas: casasDaRenda(c), ajuda: null })),
    linhas: s.renda,
  }
  return (
    <section className="mt-6" aria-label={s.titulo}>
      <h3 className="text-sm font-bold">{s.titulo}</h3>
      <Avisos avisos={s.avisos} />
      <Cartoes cartoes={s.cartoes} prefixo="rota" />
      {s.renda.length > 0 && (
        <details className="mt-3 rounded-md border p-2 text-sm" style={borda}>
          <summary className="cursor-pointer">Renda e retorno safra a safra</summary>
          <div className="mt-2"><TabelaDaApi rotulo="Renda e retorno safra a safra" tabela={renda} /></div>
        </details>
      )}
      {s.previa && (
        <div className="mt-3 rounded-md border p-2 text-sm" style={caixa}>🕒 <TextoSimples texto={s.previa} /></div>
      )}
      {s.safra && <div className="mt-3 text-xs" style={suave}><TextoSimples texto={s.safra} /></div>}
      {s.tabela && s.tabela.linhas.length > 0 && (
        <div className="mt-2"><CarteiraVisual rotulo={s.titulo} tabela={s.tabela} empresas={s.painel?.empresas} /></div>
      )}
      {s.vazio && <p className="mt-3 text-sm" style={suave}>{s.vazio}</p>}
      {s.cuidados && (
        <div className="mt-2 text-xs" style={suave} data-testid="cuidados"><TextoSimples texto={s.cuidados} /></div>
      )}
    </section>
  )
}

/** Cada linha da API é um ponto; o gráfico quer uma linha por data com uma coluna por série. */
function porCategoria<P extends { serie: string; valor: number }>(pontos: P[], categoria: (p: P) => string) {
  const linhas = new Map<string, Record<string, number | string>>()
  for (const p of pontos) {
    const nome = categoria(p)
    linhas.set(nome, { ...(linhas.get(nome) ?? { categoria: nome }), [p.serie]: p.valor })
  }
  return [...linhas.values()]
}

const series = (ordem: string[], cores: Record<string, string>, pontos = false) =>
  ordem.map((nome) => ({ chave: nome, nome, cor: cores[nome], pontos }))

const SEM_CORES: Record<string, string> = {}

/** "🗂️ Desempenho safra a safra", como no Streamlit (views/portfolio_b3_safras). */
function SafraASafra({ s }: { s: SafrasB3 }) {
  const [acumulado, setAcumulado] = useState(false)
  // A safra aberta fica destacada no gráfico; a que está sob o mouse vale enquanto ele está nela.
  const [aberta, setAberta] = useState<string | null>(null)
  const [apontada, setApontada] = useState<string | null>(null)
  const g = s.grafico
  const barras = useMemo(() => (g ? porCategoria(g.barras.pontos, (p) => String(p.safra)) : []), [g])
  const soma = acumulado ? g?.acumulado : null
  return (
    <section className="mt-6 border-t pt-4" style={borda} aria-label={s.titulo}>
      <h3 className="text-sm font-bold">{s.titulo}</h3>
      {s.vazio && <p className="mt-2 text-sm" style={suave}><TextoSimples texto={s.vazio} /></p>}
      {s.topo && (
        <>
          <div className="mt-1 text-xs" style={suave}><TextoSimples texto={s.topo.legenda} /></div>
          <Cartoes cartoes={s.topo.cartoes} prefixo="safras" />
          {s.topo.tabela && <div className="mt-2">
            <SafrasVisual rotulo={s.titulo} tabela={s.topo.tabela} cores={g?.barras.cores ?? SEM_CORES}
                          aberta={aberta} aoAbrir={setAberta} aoApontar={setApontada} />
          </div>}
          {s.topo.rodape.map((r) => (
            <div key={r} className="mt-2 text-xs" style={suave}><TextoSimples texto={r} /></div>
          ))}
        </>
      )}
      {g && (
        <div className="mt-4">
          {g.acumulado && (
            <div className="mb-2 flex flex-wrap gap-2">
              {[g.rotulo_ano, g.rotulo_acumulado].map((rotulo, i) => (
                <button key={rotulo} type="button" aria-pressed={acumulado === (i === 1)}
                        onClick={() => setAcumulado(i === 1)} className="rounded-md border px-3 py-1.5 text-sm"
                        style={acumulado === (i === 1) ? { ...campo, borderColor: "var(--cor-info)" } : campo}>
                  {rotulo}
                </button>
              ))}
            </div>
          )}
          {soma ? (
            <>
              <GraficoLinha rotulo={g.rotulo_acumulado} categoria="categoria" formatar={moeda}
                            dados={porCategoria(soma.pontos, (p) => p.data)}
                            series={series(soma.ordem, soma.cores, true)} />
              <p className="mt-2 text-xs" style={suave}>{soma.legenda_linha}</p>
              <Cartoes cartoes={soma.cartoes} prefixo="acumulado" />
              <div className="mt-2 text-xs" style={suave}><TextoSimples texto={soma.legenda} /></div>
            </>
          ) : (
            <>
              <GraficoBarras rotulo={g.rotulo_ano} categoria="categoria" formatar={(v) => percentualFixo(v)}
                             formatarEixo={(v) => percentualFixo(v)}
                             dados={barras} destaque={apontada ?? aberta}
                             series={series(g.barras.ordem, g.barras.cores)} />
              <div className="mt-2 text-xs" style={suave}><TextoSimples texto={g.barras.legenda} /></div>
            </>
          )}
        </div>
      )}
    </section>
  )
}
