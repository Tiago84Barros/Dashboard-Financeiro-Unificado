import { useEffect, useRef, useState } from "react"
import { Avisos } from "@/kit/Avisos"
import { GraficoCurvaCapital } from "@/kit/GraficoCurvaCapital"
import { TextoSimples } from "@/kit/TextoSimples"
import { DetalhesTecnicos } from "@/telas/investimentos/Risco"
import { buscarValidacao } from "./api"
import type { CartaoValidacao, ValidacaoHistorica } from "./tipos"

// Validação histórica (etapa 5c2b): o mesmo backtest PIT do expander "Validação
// histórica e benchmarks" do Streamlit. Só leitura: os três controles vão num GET e
// a API devolve cartões, textos e a curva prontos. Como no Streamlit, mudar um
// controle roda o teste de novo (aqui, depois que o controle para de mexer).

const suave = { color: "var(--texto-suave)" }
const campo = { borderColor: "var(--borda)", background: "var(--cartao)", color: "var(--texto)" } as const
const ESPERA_MS = 400

interface Valores { top_n: number; ponderacao: string; benchmark: string }

/** Cartões em grade de até quatro por linha, como `_cartoes_validacao` do Streamlit. */
function Cartoes({ cartoes, id }: { cartoes: CartaoValidacao[]; id: string }) {
  if (cartoes.length === 0) return null
  return (
    <div className="mt-2 grid grid-cols-2 gap-3 lg:grid-cols-4">
      {cartoes.map((c, i) => (
        <div key={`${id}-${i}`} data-testid={`validacao-${id}-${i}`} className="rounded-md border p-3"
             style={{ borderColor: "var(--borda)", background: "var(--cartao)" }}>
          <div className="flex items-start justify-between gap-2 text-xs uppercase tracking-wide" style={suave}>
            <span>{c.rotulo}</span>
            {c.ajuda && <span role="img" aria-label={`Ajuda: ${c.ajuda}`} title={c.ajuda} className="cursor-help normal-case">ⓘ</span>}
          </div>
          <div className="mt-1 text-xl font-bold whitespace-nowrap">{c.valor}</div>
          {c.delta && <div className="mt-0.5 text-xs" style={{ color: "var(--cor-info)" }}>{c.delta}</div>}
        </div>
      ))}
    </div>
  )
}

function Bloco({ titulo, children }: { titulo: string | null; children: React.ReactNode }) {
  return (
    <section className="mt-5">
      {titulo && <h4 className="text-sm font-semibold">{titulo}</h4>}
      {children}
    </section>
  )
}

const Legenda = ({ texto }: { texto: string | null }) =>
  texto ? <div className="mt-1 text-xs" style={suave}><TextoSimples texto={texto} /></div> : null

const Alerta = ({ texto }: { texto: string }) =>
  <p role="alert" className="mt-2 text-sm" style={{ color: "var(--cor-alerta)" }}>⚠️ {texto}</p>

function Resultado({ v }: { v: ValidacaoHistorica }) {
  if (v.vazio) return <p className="mt-4 text-sm" style={suave}>🧪 {v.vazio}</p>
  return (
    <>
      {v.rank_ic && (
        <Bloco titulo={`📐 ${v.rank_ic.titulo}`}>
          <Legenda texto={v.rank_ic.legenda} />
          <Cartoes cartoes={v.rank_ic.cartoes} id="ic" />
          <Legenda texto={v.rank_ic.leitura} />
          <Legenda texto={v.rank_ic.escala} />
        </Bloco>
      )}
      {v.liquido && !v.liquido.ok && v.liquido.aviso && <Alerta texto={v.liquido.aviso} />}
      {v.liquido?.ok && (
        <Bloco titulo={`🇧🇷 ${v.liquido.titulo ?? ""}`}>
          <Cartoes cartoes={v.liquido.cartoes} id="liquido" />
          <Cartoes cartoes={v.liquido.cartoes_indice} id="liquido-indice" />
          <Legenda texto={v.liquido.legenda} />
        </Bloco>
      )}
      {v.bruto && (
        <Bloco titulo={`📈 ${v.bruto.titulo}`}>
          <Legenda texto={v.bruto.legenda} />
          <Cartoes cartoes={v.bruto.cartoes} id="bruto" />
        </Bloco>
      )}
      {v.benchmark?.modo === "indice" && (
        <Bloco titulo={`📊 ${v.benchmark.titulo ?? ""}`}>
          <Cartoes cartoes={v.benchmark.cartoes} id="indice" />
        </Bloco>
      )}
      {v.benchmark?.modo === "erro" && v.benchmark.aviso && <Alerta texto={v.benchmark.aviso} />}
      {v.benchmark?.modo === "sem_indice" && <Legenda texto={v.benchmark.legenda} />}
      {v.alerta && <Alerta texto={v.alerta} />}
      {v.curva && (
        <Bloco titulo="📉 Curva de capital">
          <div className="mt-2">
            <GraficoCurvaCapital rotulo="Curva de capital" rotuloEixo="Capital (1 = valor inicial)"
                                 series={v.curva.series} pontos={v.curva.pontos} />
          </div>
          <Legenda texto={v.curva.legenda} />
        </Bloco>
      )}
    </>
  )
}

export function ValidacaoHistoricaEua() {
  const [v, setV] = useState<ValidacaoHistorica | null>(null)
  const [erro, setErro] = useState<string | null>(null)
  const [valores, setValores] = useState<Valores | null>(null)
  const [tentativa, setTentativa] = useState(0)
  const [calculando, setCalculando] = useState(false)
  const rodada = useRef(0)
  const enviados = useRef<string | null>(null)

  // Primeira carga sem parâmetros: a API devolve os controles com os padrões.
  // Depois, cada mudança dos controles pede o teste de novo; só a resposta mais nova vale.
  useEffect(() => {
    const chave = valores ? JSON.stringify(valores) : null
    // Toda mudança invalida o pedido em voo; voltar ao que já está na tela não pede de novo.
    const minha = ++rodada.current
    if (chave !== null && chave === enviados.current && tentativa === 0) {
      setCalculando(false)
      return
    }
    const pedir = () => {
      setCalculando(true)
      setErro(null)
      buscarValidacao(valores ?? undefined)
        .then((res) => {
          if (minha !== rodada.current) return
          const recebidos = { top_n: res.controles.top_n.valor, ponderacao: res.controles.ponderacao.valor, benchmark: res.controles.benchmark.valor }
          enviados.current = JSON.stringify(recebidos)
          setV(res)
          setTentativa(0)
          if (!valores) setValores(recebidos)
        })
        .catch((e: unknown) => {
          if (minha !== rodada.current) return
          enviados.current = null
          setErro(e instanceof Error ? e.message : String(e))
        })
        .finally(() => { if (minha === rodada.current) setCalculando(false) })
    }
    if (!valores) { pedir(); return }
    const espera = setTimeout(pedir, ESPERA_MS)
    return () => clearTimeout(espera)
  }, [valores, tentativa])

  const c = v?.controles

  return (
    <div data-testid="validacao-historica">
      {v && (
        <>
          <h4 className="text-sm font-semibold">🧪 {v.titulo}</h4>
          <Legenda texto={v.legenda} />
        </>
      )}
      {c && valores && (
        <div className="mt-3 grid gap-3 sm:grid-cols-3">
          <label className="text-sm">
            <span className="block text-xs" style={suave}>{c.top_n.rotulo}: <strong>{valores.top_n}</strong></span>
            <input type="range" aria-label={c.top_n.rotulo} min={c.top_n.min} max={c.top_n.max} step={1} value={valores.top_n}
                   onChange={(e) => setValores({ ...valores, top_n: Number(e.target.value) })} className="mt-2 w-full" />
          </label>
          <label className="text-sm">
            <span className="block text-xs" style={suave}>{c.ponderacao.rotulo}</span>
            <select aria-label={c.ponderacao.rotulo} value={valores.ponderacao} className="mt-1 w-full rounded-md border px-2 py-1.5" style={campo}
                    onChange={(e) => setValores({ ...valores, ponderacao: e.target.value })}>
              {c.ponderacao.opcoes.map((o) => <option key={o.valor} value={o.valor}>{o.rotulo}</option>)}
            </select>
          </label>
          <label className="text-sm">
            <span className="block text-xs" style={suave}>{c.benchmark.rotulo}</span>
            <select aria-label={c.benchmark.rotulo} value={valores.benchmark} className="mt-1 w-full rounded-md border px-2 py-1.5" style={campo}
                    onChange={(e) => setValores({ ...valores, benchmark: e.target.value })}>
              {c.benchmark.opcoes.map((o) => <option key={o} value={o}>{o}</option>)}
            </select>
          </label>
        </div>
      )}
      {calculando && <p role="status" className="mt-3 text-sm" style={suave}>Calculando o teste histórico…</p>}
      {!v && !erro && !calculando && <p role="status" className="mt-3 text-sm" style={suave}>Carregando…</p>}
      {erro && (
        <div role="alert" className="mt-3 text-sm" style={{ color: "var(--cor-negativo)" }}>
          <p>Não foi possível carregar: {erro}</p>
          <button type="button" onClick={() => setTentativa((n) => n + 1)} className="mt-2 rounded-md border px-3 py-1.5 text-sm" style={campo}>
            Tentar de novo
          </button>
        </div>
      )}
      {v && (
        <div style={{ opacity: calculando ? 0.5 : 1 }} aria-busy={calculando}>
          <Resultado v={v} />
          <Avisos avisos={v.avisos} />
          <DetalhesTecnicos detalhes={v.detalhes} />
        </div>
      )}
    </div>
  )
}
