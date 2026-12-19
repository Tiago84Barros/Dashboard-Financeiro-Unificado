import { useEffect, useRef, useState } from "react"
import { Avisos } from "@/kit/Avisos"
import { GraficoBarras } from "@/kit/GraficoBarras"
import { GraficoLinha } from "@/kit/GraficoLinha"
import { CarregaDados } from "@/kit/CarregaDados"
import { KpiCard } from "@/kit/KpiCard"
import { Tabela } from "@/kit/Tabela"
import type { Coluna, Valor } from "@/kit/Tabela"
import { TextoSimples } from "@/kit/TextoSimples"
import { percentual, percentualDeFracao } from "@/lib/format"
import { corDoTom } from "@/lib/tons"
import { salvarCarteiraPadraoB3 } from "@/telas/configuracoes/carteiraPadraoApi"
import { HistoricoCarteiraPadrao } from "@/telas/configuracoes/HistoricoCarteiraPadrao"
import { RecadoDoEditor } from "@/telas/investimentos/EditoresComum"
import { DetalhesTecnicos } from "@/kit/DetalhesTecnicos"
import { useAcaoEditor } from "@/telas/investimentos/useAcaoEditor"
import { TrajetoriaMacro } from "@/telas/empresas_americanas/TrajetoriaMacro"
import {
  buscarCriacaoB3, buscarEstadoCriacaoB3, buscarTrajetoriaLiderB3, rodarCriacaoB3, rodarCriacaoB3ComPortao,
} from "./api"
import type {
  CartaoRotaB3, CelulaB3, CriacaoSpecB3, EstadoCriacaoB3, ExpectativaSafrasB3, GraficoSafrasB3, LiderB3, NotaFatoresB3,
  ParametroCriacaoB3, ResultadoCriacaoB3, RotaValorB3, SafrasB3, SalvarLiderB3, TopoSafrasB3, ValorControleB3,
} from "./tipos"

// Aba 🚀 Criação de Portfólio de Empresas B3 (etapas 6c1 e 3b). Monta a
// configuração e gera o portfólio no servidor. Selo do perfil,
// quadro de aprovação e a seleção são regra da API (core/criacao_portfolio_b3,
// core/b3_geracao_runner); o desempenho safra a safra vem pronto de
// api/empresas_b3_safras, com a expectativa das safras (Bloco 3). A líder de
// cada segmento vem de core/b3_lider_selecao; com a caixa do parecer da IA
// marcada, Gerar vai pela rota de escrita rodar-com-portao, com token. O botão
// 💾 Salvar portfólio padrão da Líder reenvia só o id da geração: a API grava a
// carteira que ela guardou (api/b3_gravacao, core/b3_carteira_gravacao).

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
  // Filtro por IA: fora dos controles da consulta, porque liga a IA paga e muda a rota (POST com token).
  const [portao, setPortao] = useState(false)
  // Salvar troca a versão ativa: o histórico da carteira-modelo relê.
  const [salvas, setSalvas] = useState(0)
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
  const mudarPortao = (ligado: boolean) => {
    rodada.current += 1
    setExecucao({ tipo: "ocioso" })
    setPortao(ligado)
  }

  const rodar = () => {
    const n = ++rodada.current
    setExecucao({ tipo: "rodando" })
    const gerar = portao && spec.gate_quali.disponivel ? rodarCriacaoB3ComPortao : rodarCriacaoB3
    gerar(valores).then(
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
          <Parametros spec={spec} valores={valores} estado={estado} mudar={mudar}
                      portao={portao} mudarPortao={mudarPortao} />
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
              <Resultado r={execucao.r} textos={t} estrategia={estrategia} escolher={setEstrategia}
                         aoSalvar={() => setSalvas((n) => n + 1)} />
            )}
          </div>
        </>
      )}
      <DetalhesTecnicos detalhes={[...spec.detalhes, ...estado.aprovacao.detalhes]} />
      <HistoricoCarteiraPadrao key={salvas} classe="b3" />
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

function Parametros({ spec, valores, estado, mudar, portao, mudarPortao }: {
  spec: CriacaoSpecB3; valores: Valores; estado: EstadoCriacaoB3; mudar: (chave: string, v: ValorControleB3) => void
  portao: boolean; mudarPortao: (ligado: boolean) => void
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
                    <input type="checkbox" checked={portao && spec.gate_quali.disponivel}
                           disabled={!spec.gate_quali.disponivel}
                           onChange={(e) => mudarPortao(e.target.checked)} className="mt-1" />
                    <span style={spec.gate_quali.disponivel ? undefined : suave}>{spec.gate_quali.rotulo}</span>
                  </label>
                  <p className="mt-1 pl-6 text-xs" style={{ color: "var(--cor-alerta)" }}>{spec.gate_quali.aviso}</p>
                </div>
              )}
              {spec.filtro_nf.grupo === g && (
                <div className="sm:col-span-2">
                  <label className="flex items-start gap-2 text-sm" title={spec.filtro_nf.ajuda}>
                    <input type="checkbox" checked={valores[spec.filtro_nf.chave] === true}
                           onChange={(e) => mudar(spec.filtro_nf.chave, e.target.checked)} className="mt-1" />
                    <span>{spec.filtro_nf.rotulo}</span>
                  </label>
                  <p className="mt-1 pl-6 text-xs" style={suave} data-testid="filtro-nf-medicao">
                    <TextoSimples texto={spec.filtro_nf.medicao} />
                  </p>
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

function Resultado({ r, textos, estrategia, escolher, aoSalvar }: {
  r: ResultadoCriacaoB3
  textos: CriacaoSpecB3["textos"]
  estrategia: string
  escolher: (chave: string) => void
  aoSalvar: () => void
}) {
  return (
    <section aria-label="Resultado da geração" data-testid="resultado-b3">
      <Avisos avisos={r.avisos} />
      {r.erro && <p role="alert" className="mt-3" style={{ color: "var(--cor-negativo)" }}>{r.erro}</p>}
      {r.vazio && <p className="mt-3" style={suave}>{r.vazio}</p>}
      {!r.erro && !r.vazio && (
        <p className="mt-3 text-xs" style={suave}>Segmentos avaliados: {r.n_segmentos} · gerado em {r.gerado_em}</p>
      )}
      {(r.rota_valor || r.nota_fatores || r.lider) && (
        <SeletorEstrategia textos={textos} estrategia={estrategia} escolher={escolher} />
      )}
      {estrategia === "rota_valor" && r.rota_valor && <SecaoRotaValor s={r.rota_valor} />}
      {estrategia === "nota_fatores" && r.nota_fatores && <SecaoNotaFatores s={r.nota_fatores} />}
      {estrategia === "lider" && r.lider && <SecaoLider s={r.lider} aoSalvar={aoSalvar} />}
      {r.safras && <SecaoSafras s={r.safras} estrategia={estrategia} />}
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

/** O seletor do Streamlit (st.radio horizontal): troca a seção sem nova chamada. */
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
        {textos.estrategias.map((e) => (
          <label key={e.chave} className="flex items-center gap-2">
            <input type="radio" name="estrategia-b3" value={e.chave} checked={estrategia === e.chave}
                   onChange={() => escolher(e.chave)} />
            {e.rotulo}
          </label>
        ))}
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

function Cartoes({ cartoes, prefixo, quatro = false }: { cartoes: CartaoRotaB3[]; prefixo: string; quatro?: boolean }) {
  if (cartoes.length === 0) return null
  return (
    <div className={`mt-3 grid gap-3 sm:grid-cols-2 ${quatro ? "lg:grid-cols-4" : "lg:grid-cols-3"}`}>
      {cartoes.map((c, i) => (
        <div key={c.titulo} title={c.ajuda}>
          <KpiCard id={`${prefixo}-${i}`} titulo={c.titulo} valor={c.valor} quebraValor detalhe={c.delta ?? ""}
                   tom={c.positivo === true ? "positivo" : c.positivo === false ? "negativo" : "info"} />
        </div>
      ))}
    </div>
  )
}

/** "Empresas líderes para o próximo ano", com a negociabilidade e a
 *  diversificação por correlação logo abaixo, na ordem do Streamlit. */
function SecaoLider({ s, aoSalvar }: { s: LiderB3; aoSalvar: () => void }) {
  const corr = s.correlacao
  return (
    <section className="mt-6" aria-label={s.titulo}>
      <h3 className="text-sm font-bold">{s.titulo}</h3>
      <p className="mt-1 text-xs" style={suave}>{s.legenda}</p>
      <Avisos avisos={s.avisos} />
      {s.vazio && <p className="mt-3 text-sm" style={suave}><TextoSimples texto={s.vazio} /></p>}
      {s.macro && <p className="mt-3 text-xs" style={suave} data-testid="lider-macro">{s.macro.contexto}</p>}
      {s.macro?.trajetoria && (
        // Logo abaixo do aviso da camada macro, como o expander do Streamlit; a
        // chave reinicia o expander quando a carteira mostrada muda.
        <TrajetoriaMacro key={s.macro.trajetoria.execucao} textos={s.macro.trajetoria}
                         buscar={() => buscarTrajetoriaLiderB3(s.macro!.trajetoria!.execucao)} />
      )}
      {s.quali && <PortaoQuali q={s.quali} />}
      {s.filtro_nf && <TrocasFiltroNf f={s.filtro_nf} />}
      {s.cartoes.length > 0 && (
        <ul className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {s.cartoes.map((c) => (
            <li key={c.ticker} data-testid={`lider-${c.ticker}`} className="rounded-md border p-3" style={caixa}>
              <div className="flex items-baseline justify-between gap-2">
                <span className="font-bold">{c.ticker}</span>
                {c.peso !== null && <span className="text-xs" style={suave}>{percentualDeFracao(c.peso)}</span>}
              </div>
              <div className="text-sm">{c.nome}</div>
              {(c.setor || c.segmento) && (
                <div className="text-xs" style={suave}>{[c.setor, c.segmento].filter(Boolean).join(" · ")}</div>
              )}
              {c.quali && (
                <div className="mt-1 text-xs font-semibold" data-testid={`lider-quali-${c.ticker}`}
                     style={{ color: c.quali.classificacao === "aprovar" ? "var(--cor-positivo)" : "var(--cor-alerta)" }}>
                  Parecer da IA: {ROTULO_PARECER[c.quali.classificacao] ?? c.quali.classificacao}
                </div>
              )}
              <ul className="mt-2 text-xs">
                {c.motivos.map((m, i) => <li key={i}>• {m}</li>)}
              </ul>
              {s.macro && c.peso_fundamental !== null && (
                <div className="mt-2 text-xs" style={suave} data-testid={`lider-fundamental-${c.ticker}`}>
                  Sem o ajuste da economia: {percentualDeFracao(c.peso_fundamental)}
                </div>
              )}
              <div className="mt-2 text-xs" style={suave}>Para compra em {s.ano}</div>
            </li>
          ))}
        </ul>
      )}
      {s.liquidez && (
        <div className="mt-6 border-t pt-4" style={borda} aria-label={s.liquidez.titulo} role="group">
          <h4 className="text-sm font-bold">{s.liquidez.titulo}</h4>
          <p className="mt-1 text-xs" style={suave}>{s.liquidez.legenda}</p>
          <Cartoes cartoes={s.liquidez.cartoes} prefixo="liq" />
          <p className="mt-2 text-xs" style={suave}>{s.liquidez.rodape}</p>
        </div>
      )}
      {corr && (
        <div className="mt-6 border-t pt-4" style={borda} aria-label={corr.titulo} role="group">
          <h4 className="text-sm font-bold">{corr.titulo}</h4>
          {corr.aviso && <Avisos avisos={[corr.aviso]} />}
          {corr.legenda && <p className="mt-1 text-xs" style={suave}>{corr.legenda}</p>}
          <Cartoes cartoes={corr.cartoes} prefixo="corr" />
          {corr.trocas.length > 0 && (
            <ul className="mt-3 text-sm">{corr.trocas.map((t, i) => <li key={i}>{t}</li>)}</ul>
          )}
          {corr.sem_trocas && <p className="mt-3 text-sm">{corr.sem_trocas}</p>}
          {corr.pares && (
            <details className="mt-3 rounded-md border p-2 text-sm" style={caixa}>
              <summary className="cursor-pointer">{corr.pares.titulo}</summary>
              <p className="mt-2 text-xs" style={suave}>{corr.pares.legenda}</p>
              <ul className="mt-2">{corr.pares.linhas.map((l, i) => <li key={i}>{l}</li>)}</ul>
            </details>
          )}
          <DetalhesTecnicos detalhes={corr.detalhes} />
        </div>
      )}
      {s.salvar && <SalvarLider s={s.salvar} aoSalvar={aoSalvar} />}
    </section>
  )
}

const ROTULO_PARECER: Record<string, string> = {
  aprovar: "aprovada",
  aprovar_com_ressalvas: "aprovada com ressalva",
  vetar: "vetada",
  nao_avaliado: "não avaliada",
}

/** O filtro por IA: vetos, quem entrou no lugar, ressalvas e quem ficou sem parecer,
 *  na ordem da tela antiga. Os textos vêm prontos da API. */
function PortaoQuali({ q }: { q: NonNullable<LiderB3["quali"]> }) {
  return (
    <div className="mt-4 rounded-md border p-3 text-sm" style={caixa} role="group" aria-label={q.titulo}
         data-testid="lider-quali">
      <h4 className="font-bold">{q.titulo}</h4>
      <p className="mt-1 text-xs" style={suave}>{q.legenda}</p>
      {q.aviso_nao_avaliados && (
        <p className="mt-2 text-xs" style={{ color: "var(--cor-alerta)" }}>{q.aviso_nao_avaliados}</p>
      )}
      {q.sem_veto && <p className="mt-2">{q.sem_veto}</p>}
      {q.vetados.length > 0 && (
        <ul className="mt-2">
          {q.vetados.map((v) => (
            <li key={v.ticker}>❌ <b>{v.ticker}</b>{v.segmento ? ` (${v.segmento})` : ""} — vetada: {v.motivo}</li>
          ))}
        </ul>
      )}
      {q.substituicoes.length > 0 && (
        <ul className="mt-2">
          {q.substituicoes.map((s) => (
            <li key={`${s.sai}-${s.entra}`}>🔁 <b>{s.entra}</b> herda a vaga de <b>{s.sai}</b>{s.segmento ? ` (${s.segmento})` : ""}</li>
          ))}
        </ul>
      )}
      {q.titulo_ressalvas && (
        <details className="mt-2 rounded-md border p-2" style={caixa}>
          <summary className="cursor-pointer">{q.titulo_ressalvas}</summary>
          <ul className="mt-2">
            {q.ressalvas.map((r) => <li key={r.ticker}>• <b>{r.ticker}</b>: {r.motivo}</li>)}
          </ul>
        </details>
      )}
    </div>
  )
}

/** O que o filtro nota + fatores tirou da Líder e quem entrou no lugar, como o expansor
 *  do Streamlit; sem trocas, a frase de que ninguém estava entre os piores. */
function TrocasFiltroNf({ f }: { f: NonNullable<LiderB3["filtro_nf"]> }) {
  return (
    <div className="mt-3 text-sm" data-testid="lider-filtro-nf">
      {f.sem_trocas && <p>{f.sem_trocas}</p>}
      {f.titulo && (
        <details className="rounded-md border p-2" style={caixa}>
          <summary className="cursor-pointer">{f.titulo}</summary>
          <ul className="mt-2">
            {f.trocas.map((t, i) => (
              <li key={i}>
                {t.sai} → {t.entra ?? "ninguém (o segmento perde a vaga)"}
                {t.segmento ? ` · ${t.segmento}` : ""}
              </li>
            ))}
          </ul>
        </details>
      )}
      <p className="mt-1 text-xs" style={suave}><TextoSimples texto={f.medicao} /></p>
    </div>
  )
}

/** 💾 Salvar como portfólio padrão: os cartões e a regra do botão vêm da API; o clique só
 *  reenvia o id da geração. Desligado com o motivo quando a carteira é inviável ou relaxada. */
function SalvarLider({ s, aoSalvar }: { s: SalvarLiderB3; aoSalvar: () => void }) {
  const salvar = useAcaoEditor(aoSalvar)
  return (
    <div className="mt-6 border-t pt-4" style={borda} aria-label={s.titulo} role="group"
         data-testid="salvar-carteira-b3">
      <h4 className="text-sm font-bold">{s.titulo}</h4>
      <p className="mt-1 text-xs" style={suave}>{s.legenda}</p>
      <Cartoes cartoes={s.cartoes} prefixo="salvar" />
      <div className="mt-3 space-y-2">
        <button type="button" disabled={salvar.ocupado || !s.pode_salvar}
                title={s.motivo ?? undefined}
                onClick={() => { void salvar.rodar(() => salvarCarteiraPadraoB3(s.execucao)) }}
                className="rounded-md px-4 py-2 text-sm font-semibold disabled:cursor-not-allowed disabled:opacity-50"
                style={{ background: "var(--cor-info)", color: "var(--cartao)" }}>
          {s.rotulo}
        </button>
        {!s.pode_salvar && s.motivo && <p className="text-xs" style={suave}>{s.motivo}</p>}
        <RecadoDoEditor recado={salvar.recado} />
      </div>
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

const formatarPct = (v: number | null) => percentual(v)
const eixoPct = (v: number) => `${v}%`
const eixoReais = (v: number) => `R$ ${v.toFixed(2)}`
const formatarReais = (v: number | null) => (v === null || Number.isNaN(v) ? SEM_DADO : `R$ ${formatoCasas(2).format(v)}`)

/** Pontos longos (categoria, série, valor) viram uma linha por categoria. */
function pivotar<K extends string>(pontos: ({ serie: string; valor: number } & Record<K, string | number>)[], chave: K) {
  const linhas = new Map<string | number, Record<string, number | string | null>>()
  for (const p of pontos) {
    const cat = p[chave]
    const linha = linhas.get(cat) ?? { [chave]: cat }
    linha[p.serie] = p.valor
    linhas.set(cat, linha)
  }
  return [...linhas.values()]
}

function seriesDe(ordem: string[], cores: Record<string, string>, pontos: { serie: string }[]) {
  const presentes = new Set(pontos.map((p) => p.serie))
  return ordem.filter((s) => presentes.has(s)).map((s) => ({ chave: s, nome: s, cor: cores[s] }))
}

/** O gráfico do Streamlit: ano a ano (barras) ou o R$ 1 encadeado (linha). */
function GraficoSafras({ g }: { g: GraficoSafrasB3 }) {
  const [visao, setVisao] = useState<"ano" | "acumulado">("ano")
  const acumulado = visao === "acumulado" ? g.acumulado : null
  const opcoes: ["ano" | "acumulado", string][] = [["ano", g.rotulo_ano], ...(g.acumulado ? [["acumulado", g.rotulo_acumulado] as ["acumulado", string]] : [])]
  return (
    <div className="mt-4">
      <div role="radiogroup" aria-label="Ver o desempenho" className="flex flex-wrap gap-2 text-sm">
        {opcoes.map(([chave, rotulo]) => (
          <button key={chave} type="button" role="radio" aria-checked={visao === chave} onClick={() => setVisao(chave)}
                  className="rounded-md border px-3 py-1" style={visao === chave ? { ...caixa, fontWeight: 600 } : { ...borda, ...suave }}>
            {rotulo}
          </button>
        ))}
      </div>
      {(g.barras.medidas || acumulado) && <Avisos avisos={g.avisos} />}
      {acumulado ? (
        <>
          <div className="mt-3">
            <GraficoLinha rotulo={g.rotulo_acumulado} dados={pivotar(acumulado.pontos, "data")} categoria="data"
                          series={seriesDe(acumulado.ordem, acumulado.cores, acumulado.pontos)}
                          formatar={formatarReais} formatarEixo={eixoReais} altura={380} />
          </div>
          <p className="mt-2 text-xs" style={suave}>{acumulado.legenda_linha}</p>
          <Cartoes cartoes={acumulado.cartoes} prefixo="safras-acum" />
          <p className="mt-2 text-xs" style={suave}><TextoSimples texto={acumulado.legenda} /></p>
        </>
      ) : (
        <>
          <div className="mt-3">
            <GraficoBarras rotulo={g.rotulo_ano} dados={pivotar(g.barras.pontos, "safra")} categoria="safra"
                           series={seriesDe(g.barras.ordem, g.barras.cores, g.barras.pontos)}
                           formatar={formatarPct} formatarEixo={eixoPct} altura={380} />
          </div>
          <p className="mt-2 text-xs" style={suave}><TextoSimples texto={g.barras.legenda} /></p>
        </>
      )}
    </div>
  )
}

function TopoSafras({ topo }: { topo: TopoSafrasB3 }) {
  const tabela = topo.tabela
  return (
    <>
      {topo.aviso && <Avisos avisos={[topo.aviso]} />}
      <p className="mt-1 text-xs" style={suave}><TextoSimples texto={topo.legenda} /></p>
      <Cartoes cartoes={topo.cartoes} prefixo="safras" />
      {tabela && tabela.linhas.length > 0 && (
        <div className="mt-3">
          <Tabela rotulo="Desempenho safra a safra" colunas={colunasDaSecao(tabela)} linhas={tabela.linhas}
                  idLinha={(l) => String(l["Safra"] ?? Object.values(l)[0])} />
        </div>
      )}
      {topo.rodape.map((r, i) => <p key={i} className="mt-2 text-xs" style={suave}><TextoSimples texto={r} /></p>)}
    </>
  )
}

/** Bloco 3, "🎯 O que esperar da safra vigente": Ordena? e Supera? são
 *  perguntas diferentes; o texto e a conta vêm prontos do core. */
function ExpectativaSafras({ e }: { e: ExpectativaSafrasB3 }) {
  return (
    <section className="mt-5" aria-label={e.titulo} data-testid="expectativa-safras">
      <h4 className="text-sm font-bold">{e.titulo}</h4>
      <Cartoes cartoes={e.cartoes} prefixo="expectativa" quatro />
      <div className="mt-3 text-xs [&_div]:text-xs" style={suave}><TextoSimples texto={e.legenda} /></div>
      <div className="mt-1 text-xs [&_div]:text-xs" style={suave}><TextoSimples texto={e.fonte} /></div>
      {e.leitura && <div className="mt-1 text-xs [&_div]:text-xs" style={suave}><TextoSimples texto={`🧭 ${e.leitura}`} /></div>}
      <details className="mt-3 rounded-md border p-2 text-sm" style={borda}>
        <summary className="cursor-pointer">ℹ️ O que é Rank-IC — e como ler este número</summary>
        <div className="mt-2"><TextoSimples texto={e.explicacao} /></div>
      </details>
      <DetalhesTecnicos detalhes={e.detalhes.map((d) => d.texto)} />
    </section>
  )
}

/** Seção "🗂️ Desempenho safra a safra" (Blocos 1 e 3). O topo segue a estratégia
 *  escolhida: a rota mede a rota; a nota + fatores, como no Streamlit, mede a líder. */
function SecaoSafras({ s, estrategia }: { s: SafrasB3; estrategia: string }) {
  const topo = estrategia === "rota_valor" ? s.topo_rota : s.topo_lider
  const detalhes = [topo?.detalhe, topo?.detalhe_peso].filter((d): d is string => !!d)
  return (
    <section className="mt-6 border-t pt-4" style={borda} aria-label={s.titulo} data-testid="secao-safras">
      <h3 className="text-sm font-bold">{s.titulo}</h3>
      {s.aviso_base && <Avisos avisos={[s.aviso_base]} />}
      {s.vazio && <p className="mt-2 text-sm" style={suave}>{s.vazio}</p>}
      {topo && <TopoSafras topo={topo} />}
      {topo?.com_grafico && s.grafico && <GraficoSafras g={s.grafico} />}
      {s.expectativa && <ExpectativaSafras e={s.expectativa} />}
      {topo?.aviso_peso && <Avisos avisos={[topo.aviso_peso]} />}
      <DetalhesTecnicos detalhes={detalhes} />
    </section>
  )
}
