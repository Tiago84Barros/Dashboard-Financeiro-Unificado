import { useRef, useState } from "react"
import { Avisos } from "@/kit/Avisos"
import { CarregaDados } from "@/kit/CarregaDados"
import { Tabela, type Coluna } from "@/kit/Tabela"
import { TextoSimples } from "@/kit/TextoSimples"
import { casasFixas, moeda, valido } from "@/lib/format"
import { DetalhesTecnicos } from "@/telas/investimentos/Risco"
import { buscarAporteLiquidez, buscarCarteiraSpec, montarCarteiraLiquidez } from "./api"
import type {
  AporteLiquidez, CarteiraSpec, CompraAporte, ControleCarteira, ExcluidoCarteira, FundoCarteira,
  MontagemLiquidez, PuladoPorTeto,
} from "./tipos"

// Aba 💼 Carteira-modelo, modo "Diversificada por liquidez" (etapa 7c1). Só leitura: os
// critérios vão na URL de um GET, a API monta com a mesma regra do Streamlit e devolve tudo
// pronto. Nada é salvo; a seleção integrada e salvar a carteira seguem no Streamlit.

type Campo = number | ""
type Valores = Record<string, Campo>

const suave = { color: "var(--texto-suave)" }
const borda = { borderColor: "var(--borda)" }
const caixa = { ...borda, background: "var(--cartao)" }
const campo = { ...borda, background: "var(--cartao)", color: "var(--texto)" } as const
const botao = { background: "var(--cor-info)", color: "var(--cartao)" }

const CRITERIOS: { chave: string; rotulo: string; passo: number; ajuda?: string }[] = [
  { chave: "n_alvo", rotulo: "Quantidade-alvo de fundos", passo: 1,
    ajuda: "Pesos-alvo iguais: cada fundo recebe 1/N da carteira." },
  { chave: "liquidez_mi", rotulo: "Liquidez mínima (R$ milhões por dia)", passo: 0.1 },
  { chave: "historico", rotulo: "Histórico mínimo (meses)", passo: 1 },
]

const COR_STATUS: Record<string, string> = {
  completa: "var(--cor-positivo)", incompleta: "var(--cor-alerta)", inviavel: "var(--cor-negativo)",
}

/** Fração como "12%" (meio-par, como o `:.0f` do Streamlit); null vira "—". */
const pctInteiro = (v: number | null | undefined) => (valido(v) ? `${casasFixas(100 * v, 0)}%` : "—")
const pct1 = (v: number | null | undefined) => (valido(v) ? `${casasFixas(100 * v, 1)}%` : "N/D")

const assinatura = (v: Valores) => JSON.stringify(Object.entries(v).sort(([a], [b]) => a.localeCompare(b)))

function Entrada({ rotulo, valor, min, max, passo, ajuda, mudar }: {
  rotulo: string; valor: Campo; min: number; max: number; passo: number; ajuda?: string
  mudar: (v: Campo) => void
}) {
  return (
    <label className="flex flex-col gap-1 text-sm" title={ajuda}>
      <span style={suave}>{rotulo}</span>
      <input type="number" value={valor} min={min} max={max} step={passo}
             onChange={(e) => mudar(e.target.value === "" ? "" : Number(e.target.value))}
             className="rounded-md border px-2 py-1.5 text-sm" style={campo} />
    </label>
  )
}

type Execucao =
  | { tipo: "ocioso" }
  | { tipo: "rodando" }
  | { tipo: "pronto"; m: MontagemLiquidez; enviados: string }
  | { tipo: "erro"; mensagem: string }

const mensagemDe = (e: unknown) => (e instanceof Error ? e.message : String(e))

function Carteira({ spec }: { spec: CarteiraSpec }) {
  const [valores, setValores] = useState<Valores>(() => ({ ...spec.padrao }))
  const [execucao, setExecucao] = useState<Execucao>({ tipo: "ocioso" })
  const rodada = useRef(0)
  const mudar = (chave: string, v: Campo) => setValores((atual) => ({ ...atual, [chave]: v }))
  const incompletos = Object.values(valores).some((v) => v === "")

  const montar = () => {
    if (incompletos) return
    const n = ++rodada.current
    const enviados = assinatura(valores)
    setExecucao({ tipo: "rodando" })
    montarCarteiraLiquidez(valores as Record<string, number>).then(
      (m) => { if (n === rodada.current) setExecucao({ tipo: "pronto", m, enviados }) },
      (e: unknown) => { if (n === rodada.current) setExecucao({ tipo: "erro", mensagem: mensagemDe(e) }) },
    )
  }
  const alterados = execucao.tipo === "pronto" && execucao.enviados !== assinatura(valores)
  const [tetoMin, tetoMax] = spec.limites.teto

  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-xl font-semibold">Carteira {spec.metodo_nome.toLowerCase()}</h2>
        <p className="mt-1 text-sm" style={suave}>{spec.nota}</p>
        <p className="mt-1 text-xs" style={suave}>
          Modos da aba: {spec.modos.join(" · ")}. Aqui: <strong>{spec.modo_web}</strong>. {spec.nota_integrada}
        </p>
      </div>
      <div className="rounded-lg border p-4" style={{ ...caixa, borderLeft: "4px solid #00C896" }}>
        <h3 className="mb-2 font-semibold">{spec.metodo_nome}</h3>
        <TextoSimples texto={spec.texto_metodo} />
      </div>
      <div className="rounded-lg border p-3" style={{ ...caixa, color: "var(--cor-info)" }}>
        <TextoSimples texto={spec.o_que_nao_faz} />
      </div>

      <fieldset className="rounded-lg border p-4" style={caixa}>
        <legend className="px-1 text-sm">
          <strong>Critérios operacionais</strong> <span style={suave}>(decidem quem pode entrar, não o retorno)</span>
        </legend>
        <div className="grid gap-3 sm:grid-cols-3">
          {CRITERIOS.map((c) => {
            const [min, max] = spec.limites[c.chave]
            return <Entrada key={c.chave} rotulo={c.rotulo} valor={valores[c.chave]} min={min} max={max}
                            passo={c.passo} ajuda={c.ajuda} mudar={(v) => mudar(c.chave, v)} />
          })}
        </div>
        <p className="mt-4 text-sm"><strong>Tetos de concentração</strong> <span style={suave}>(% da carteira)</span></p>
        <div className="mt-2 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
          {spec.tetos.map((t) => (
            <Entrada key={t.campo} rotulo={t.rotulo} valor={valores[t.campo]} min={tetoMin} max={tetoMax}
                     passo={1} mudar={(v) => mudar(t.campo, v)} />
          ))}
        </div>
      </fieldset>

      <button type="button" onClick={montar} disabled={incompletos || execucao.tipo === "rodando"}
              className="rounded-md px-4 py-2 text-sm font-semibold disabled:opacity-60" style={botao}>
        🚀 Montar carteira por liquidez
      </button>
      {incompletos && <p className="text-sm" style={{ color: "var(--cor-alerta)" }}>Preencha todos os critérios para montar.</p>}
      {alterados && (
        <p className="text-sm" style={{ color: "var(--cor-alerta)" }}>
          Os critérios mudaram desde a última montagem. A carteira abaixo ainda é a anterior; clique no botão para atualizá-la.
        </p>
      )}
      <div>
        {execucao.tipo === "ocioso" && (
          <div style={suave}><TextoSimples texto="Ajuste os critérios acima e clique **🚀 Montar carteira por liquidez**." /></div>
        )}
        {execucao.tipo === "rodando" && <p role="status" className="text-sm" style={suave}>Montando a carteira…</p>}
        {execucao.tipo === "erro" && <p role="alert" style={{ color: "var(--cor-negativo)" }}>{execucao.mensagem}</p>}
        {execucao.tipo === "pronto" && <Resultado m={execucao.m} />}
      </div>
    </div>
  )
}

const colunasCarteira: Coluna<FundoCarteira>[] = [
  { chave: "posicao", rotulo: "Posição na fila", valor: (l) => l.posicao, formatar: (v) => String(v) },
  { chave: "ticker", rotulo: "Ticker", valor: (l) => l.ticker },
  { chave: "nome", rotulo: "Nome", valor: (l) => l.nome || "—" },
  { chave: "tipo", rotulo: "Tipo", valor: (l) => l.tipo || "sem dado" },
  { chave: "segmento", rotulo: "Segmento", valor: (l) => l.segmento || "sem dado" },
  { chave: "administrador", rotulo: "Administrador", valor: (l) => l.administrador || "sem dado" },
  { chave: "liquidez", rotulo: "Liquidez (R$ mi/dia)", valor: (l) => l.liquidez / 1e6,
    formatar: (v) => (typeof v === "number" ? casasFixas(v, 2) : "N/D") },
  { chave: "origem", rotulo: "Origem da liquidez", valor: (l) => l.origem_liquidez || "não informada" },
  { chave: "peso", rotulo: "Peso-alvo (%)", valor: (l) => l.peso, formatar: (v) => pct1(typeof v === "number" ? v : null) },
]

const colunasControles: Coluna<ControleCarteira>[] = [
  { chave: "controle", rotulo: "Controle", valor: (l) => l.rotulo },
  { chave: "teto", rotulo: "Teto", valor: (l) => pctInteiro(l.teto), alinhar: "dir" },
  { chave: "situacao", rotulo: "Situação", valor: (l) => l.situacao },
  { chave: "cobertura", rotulo: "Cobertura", valor: (l) => pctInteiro(l.cobertura), alinhar: "dir" },
  { chave: "cobertura_carteira", rotulo: "Cobertura na carteira", valor: (l) => pctInteiro(l.cobertura_carteira),
    alinhar: "dir" },
  { chave: "observacao", rotulo: "Observação", valor: (l) => l.motivo || "" },
]

const colunasPulados: Coluna<PuladoPorTeto>[] = [
  { chave: "ticker", rotulo: "Ticker", valor: (l) => l.ticker },
  { chave: "motivo", rotulo: "Motivo", valor: (l) => l.motivo },
  { chave: "liquidez", rotulo: "Liquidez (R$ mi/dia)", valor: (l) => l.liquidez / 1e6,
    formatar: (v) => (typeof v === "number" ? casasFixas(v, 2) : "N/D") },
]

const colunasExcluidos: Coluna<ExcluidoCarteira>[] = [
  { chave: "ticker", rotulo: "Ticker", valor: (l) => l.ticker },
  { chave: "motivo", rotulo: "Motivo", valor: (l) => l.motivo },
]

function Resultado({ m }: { m: MontagemLiquidez }) {
  const r = m.resultado
  const t = m.textos
  return (
    <div className="space-y-4">
      {m.falha && (
        <div role="alert" className="rounded-lg border p-3" style={{ ...caixa, color: "var(--cor-negativo)" }}>
          <p className="font-semibold">{m.falha.titulo}</p>
          <TextoSimples texto={m.falha.texto} />
        </div>
      )}
      <Avisos avisos={m.avisos} />
      {r && t && (
        <>
          <h3 className="text-lg font-semibold">Resultado</h3>
          <div style={suave}><TextoSimples texto={t.cabecalho} /></div>
          {t.aviso_medida && <p className="text-sm" style={{ color: "var(--cor-alerta)" }}>⚠️ {t.aviso_medida}</p>}
          <div className="rounded-lg border p-3 text-sm" data-testid="status-carteira"
               style={{ ...caixa, borderLeft: `4px solid ${COR_STATUS[t.status] ?? "var(--borda)"}` }}>
            <p><strong style={{ color: COR_STATUS[t.status] }}>{t.rotulo_status}</strong>
              {t.texto_status && <>{t.status === "completa" ? ": " : ". "}{t.texto_status}</>}</p>
            {t.lista_status.length > 0 && (
              <ul className="mt-2 list-disc pl-5">{t.lista_status.map((x, i) => <li key={i}>{x}</li>)}</ul>
            )}
            {t.rodape_status && <p className="mt-2">{t.rodape_status}</p>}
          </div>
          <Avisos avisos={t.outros_avisos} />
          {r.carteira.length > 0 && (
            <>
              <Tabela rotulo="Carteira por liquidez" colunas={colunasCarteira} linhas={r.carteira}
                      idLinha={(l) => l.ticker} />
              {t.revisao && <div style={suave}><TextoSimples texto={t.revisao} /></div>}
              <p className="text-xs" style={suave}>{m.nota_salvar}</p>
            </>
          )}
          <h4 className="font-semibold">Controles de concentração</h4>
          <Tabela rotulo="Controles de concentração" colunas={colunasControles} linhas={r.controles}
                  idLinha={(l) => l.chave} />
          {t.sem_dados && <p className="text-xs" style={suave}>{t.sem_dados}</p>}
          {r.pulados_por_teto.length > 0 && (
            <details className="rounded-lg border p-3" style={caixa}>
              <summary className="cursor-pointer text-sm">Pulados por teto ({r.pulados_por_teto.length})</summary>
              <div className="mt-2">
                <Tabela rotulo="Pulados por teto" colunas={colunasPulados} linhas={r.pulados_por_teto}
                        idLinha={(l) => l.ticker} />
              </div>
            </details>
          )}
          {r.excluidos.length > 0 && (
            <details className="rounded-lg border p-3" style={caixa}>
              <summary className="cursor-pointer text-sm">Fora dos critérios operacionais ({r.excluidos.length})</summary>
              <div className="mt-2">
                <Tabela rotulo="Fora dos critérios operacionais" colunas={colunasExcluidos} linhas={r.excluidos}
                        idLinha={(l) => l.ticker} />
              </div>
            </details>
          )}
          {Object.keys(r.pesos).length > 0 && <Aporte key={JSON.stringify(r.pesos)} pesos={r.pesos} />}
        </>
      )}
      <DetalhesTecnicos detalhes={m.detalhes} />
    </div>
  )
}

const colunasAporte: Coluna<CompraAporte>[] = [
  { chave: "ticker", rotulo: "Ticker", valor: (l) => l.ticker },
  { chave: "valor", rotulo: "Comprar (R$)", valor: (l) => l.valor, formatar: (v) => moeda(typeof v === "number" ? v : null) },
  { chave: "posicao_atual", rotulo: "Posição atual (R$)", valor: (l) => l.posicao_atual,
    formatar: (v) => moeda(typeof v === "number" ? v : null) },
  { chave: "preco", rotulo: "Preço da posição", valor: (l) => l.preco_da_posicao },
  { chave: "peso_atual", rotulo: "Peso atual (%)", valor: (l) => l.peso_atual, formatar: (v) => pct1(typeof v === "number" ? v : null) },
  { chave: "peso_depois", rotulo: "Peso depois (%)", valor: (l) => l.peso_depois, formatar: (v) => pct1(typeof v === "number" ? v : null) },
  { chave: "peso_alvo", rotulo: "Peso-alvo (%)", valor: (l) => l.peso_alvo, formatar: (v) => pct1(typeof v === "number" ? v : null) },
]

type EstadoAporte =
  | { tipo: "ocioso" }
  | { tipo: "rodando" }
  | { tipo: "pronto"; a: AporteLiquidez; valor: number }
  | { tipo: "erro"; mensagem: string }

/** Sugestão de aporte para a lista-alvo desta montagem: só compras, nada é vendido. */
function Aporte({ pesos }: { pesos: Record<string, number> }) {
  const [valor, setValor] = useState<Campo>(0)
  const [estado, setEstado] = useState<EstadoAporte>({ tipo: "ocioso" })
  const rodada = useRef(0)
  const sugerir = () => {
    if (valor === "") return
    const n = ++rodada.current
    const enviado = valor
    setEstado({ tipo: "rodando" })
    buscarAporteLiquidez(pesos, enviado).then(
      (a) => { if (n === rodada.current) setEstado({ tipo: "pronto", a, valor: enviado }) },
      (e: unknown) => { if (n === rodada.current) setEstado({ tipo: "erro", mensagem: mensagemDe(e) }) },
    )
  }
  return (
    <section className="space-y-3 border-t pt-4" style={borda}>
      <p className="text-sm"><strong>Sugestão de aporte</strong> <span style={suave}>(só compras; nada é vendido)</span></p>
      <div className="flex flex-wrap items-end gap-3">
        <Entrada rotulo="Valor do aporte (R$)" valor={valor} min={0} max={1e12} passo={100} mudar={setValor} />
        <button type="button" onClick={sugerir} disabled={valor === "" || estado.tipo === "rodando"}
                className="rounded-md px-4 py-2 text-sm font-semibold disabled:opacity-60" style={botao}>
          Sugerir aporte
        </button>
      </div>
      {estado.tipo === "pronto" && estado.valor !== valor && (
        <p className="text-sm" style={{ color: "var(--cor-alerta)" }}>
          O valor mudou desde a última sugestão; clique no botão para atualizá-la.
        </p>
      )}
      {estado.tipo === "ocioso" && (
        <p className="text-xs" style={suave}>Informe um valor e clique em Sugerir aporte para ver como reparti-lo.</p>
      )}
      {estado.tipo === "rodando" && <p role="status" className="text-sm" style={suave}>Calculando o aporte…</p>}
      {estado.tipo === "erro" && <p role="alert" style={{ color: "var(--cor-negativo)" }}>{estado.mensagem}</p>}
      {estado.tipo === "pronto" && <ResultadoAporte a={estado.a} />}
    </section>
  )
}

function ResultadoAporte({ a }: { a: AporteLiquidez }) {
  return (
    <div className="space-y-2">
      {a.motivo && <p className="text-sm" style={{ color: "var(--cor-alerta)" }}>{a.motivo}</p>}
      {a.avisos.map((x, i) => <p key={i} className="text-xs" style={suave}>{x}</p>)}
      {a.aviso_cotacao && <div style={{ color: "var(--cor-alerta)" }}><TextoSimples texto={a.aviso_cotacao} /></div>}
      {a.compras.length > 0 && (
        <Tabela rotulo="Sugestão de aporte" colunas={colunasAporte} linhas={a.compras} idLinha={(l) => l.ticker} />
      )}
      {a.mantidos_fora && <p className="text-xs" style={suave}>{a.mantidos_fora}</p>}
    </div>
  )
}

/** Aba 💼 Carteira-modelo da Seleção de FIIs. */
export function AbaCarteiraFii() {
  return <CarregaDados buscar={buscarCarteiraSpec}>{(spec) => <Carteira spec={spec} />}</CarregaDados>
}
