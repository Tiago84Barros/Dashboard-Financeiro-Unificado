import { useCallback, useEffect, useRef, useState } from "react"
import { Avisos } from "@/kit/Avisos"
import { CarregaDados } from "@/kit/CarregaDados"
import { Secao } from "@/kit/Secao"
import { SeloFonte } from "@/kit/SeloFonte"
import { useRota } from "@/lib/rota"
import { buscarCartao } from "./api"
import { paramsCartaoDaUrl } from "./cartaoParams"
import { CartaoFiltros } from "./CartaoFiltros"
import { CartaoForaConsumo } from "./CartaoForaConsumo"
import { CartaoGraficos } from "./CartaoGraficos"
import { CartaoEvolucao, CartaoInsights, CartaoTabelaLancamentos } from "./CartaoLancamentos"
import { CartaoParcelas } from "./CartaoParcelas"
import { CartaoSemFatura, CartaoSemResultado } from "./CartaoVazio"
import { CartaoResumo } from "./CartaoResumo"
import type { Cartao as Dados } from "./tipos"

const mudo = { color: "var(--texto-suave)" } as const
const rotuloPeriodo = (v: number | null): string => (v === null ? "todos" : String(v))

/** Padrões de ano e mês que a API aplica com a URL limpa (dependem do mês do topo, `ref`). */
type Padroes = { ref: string; ano?: string; mes?: string }

function Corpo({ d }: { d: Dados }) {
  const k = d.kpis
  if (d.sem_resultado || k === null) {
    return <CartaoSemResultado />
  }
  return (
    <>
      <Secao titulo="Resumo executivo da fatura">
        <CartaoResumo kpis={k} />
        <div className="mt-4"><CartaoInsights insights={d.insights} /></div>
      </Secao>
      <Secao titulo="Gráficos principais"><CartaoGraficos categorias={d.categorias} estabelecimentos={d.estabelecimentos} /></Secao>
      <Secao titulo="Compras parceladas"><CartaoParcelas parcelas={d.parcelas} /></Secao>
      <Secao titulo="Tarifas, estornos e pagamentos"><CartaoForaConsumo fora={d.fora_do_consumo} /></Secao>
      <Secao titulo="Evolução mensal dos gastos no cartão"><CartaoEvolucao evolucao={d.evolucao} /></Secao>
      <Secao titulo="Tabela detalhada de lançamentos"><CartaoTabelaLancamentos lancamentos={d.lancamentos} /></Secao>
    </>
  )
}

function Resultado({ d, semAno, semMes, aoCarregar }: {
  d: Dados; semAno: boolean; semMes: boolean; aoCarregar: (d: Dados, semAno: boolean, semMes: boolean) => void
}) {
  useEffect(() => { aoCarregar(d, semAno, semMes) }, [d, semAno, semMes, aoCarregar])
  return (
    <>
      <p className="mb-3 flex flex-wrap items-center gap-2 text-sm"><SeloFonte rotulo={d.meta.fonte_rotulo} tom={d.meta.fonte_tom} /></p>
      <p className="mb-3 text-xs" style={mudo}>
        Categorizar lançamentos, editar e o chat do cartão continuam no Streamlit.
        {d.a_revisar > 0 && ` ${d.a_revisar} lançamento(s) a categorizar (feito no Streamlit).`}
      </p>
      {d.vazio
        ? <CartaoSemFatura />
        : <Corpo d={d} />}
      <Avisos avisos={d.avisos} />
    </>
  )
}

/** Aba Cartão de Crédito: resumo da fatura, categorias, parcelas, estornos e lançamentos. Só leitura. */
export function Cartao({ ano, mes }: { ano: number; mes: number }) {
  const { params } = useRota()
  const p = paramsCartaoDaUrl(params, ano, mes)
  const ref = `${ano}-${mes}`
  // Última resposta: os filtros ficam montados enquanto uma nova busca roda (senão o campo de busca perde o foco).
  const [ultima, setUltima] = useState<Dados | null>(null)
  const [padroes, setPadroes] = useState<Padroes>({ ref })
  const aoCarregar = useCallback((d: Dados, semAno: boolean, semMes: boolean) => {
    setUltima(d)
    // Resposta com a URL sem ano (ou mês): o que a API aplicou é o padrão dele.
    setPadroes((atual) => {
      const base = atual.ref === ref ? atual : { ref }
      const novo: Padroes = { ...base }
      if (semAno) novo.ano = rotuloPeriodo(d.filtros.ano)
      if (semMes) novo.mes = rotuloPeriodo(d.filtros.mes)
      return novo.ano === base.ano && novo.mes === base.mes && base === atual ? atual : novo
    })
  }, [ref])

  // Link com ano ou mês na URL: a resposta não mostra o padrão. Uma busca extra, só com o mês do topo, o revela.
  const pediu = useRef<string | null>(null)
  const faltaAno = p.ano !== undefined && padroes.ano === undefined
  const faltaMes = p.mes !== undefined && padroes.mes === undefined
  useEffect(() => {
    if (padroes.ref !== ref || !(faltaAno || faltaMes) || pediu.current === ref) return
    pediu.current = ref
    let vivo = true
    buscarCartao({ ref_ano: ano, ref_mes: mes })
      .then((d) => {
        if (!vivo) return
        setPadroes((atual) => (atual.ref === ref
          ? { ...atual, ano: atual.ano ?? rotuloPeriodo(d.filtros.ano), mes: atual.mes ?? rotuloPeriodo(d.filtros.mes) }
          : atual))
      })
      .catch(() => { /* sem o padrão vale "todos"; a consulta principal já mostra o erro, se houver */ })
    return () => { vivo = false }
  }, [padroes.ref, ref, faltaAno, faltaMes, ano, mes])

  return (
    <>
      <header className="mb-3">
        <h2 className="text-lg font-semibold">Cartão de Crédito</h2>
        <p className="text-xs" style={mudo}>Controle mensal da fatura, categorias de consumo, parcelas, estornos e tarifas.</p>
      </header>
      {ultima && !ultima.vazio && (
        <CartaoFiltros opcoes={ultima.opcoes} anoPadrao={padroes.ref === ref ? padroes.ano ?? "todos" : "todos"}
                       mesPadrao={padroes.ref === ref ? padroes.mes ?? "todos" : "todos"} />
      )}
      <CarregaDados chave={JSON.stringify(p)} buscar={() => buscarCartao(p)}>
        {(d) => <Resultado d={d} semAno={p.ano === undefined} semMes={p.mes === undefined} aoCarregar={aoCarregar} />}
      </CarregaDados>
    </>
  )
}
