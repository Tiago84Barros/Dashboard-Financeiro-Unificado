import { useEffect, useState } from "react"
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
function Corpo({ d }: { d: Dados }) {
  const k = d.kpis
  if (d.sem_resultado || k === null) {
    return <CartaoSemResultado />
  }
  return (
    <>
      <Secao titulo="Resumo executivo da fatura">
        <CartaoResumo kpis={k} />
      </Secao>
      <Secao titulo="Insights automáticos"><CartaoInsights insights={d.insights} /></Secao>
      <Secao titulo="Gráficos principais"><CartaoGraficos categorias={d.categorias} estabelecimentos={d.estabelecimentos} /></Secao>
      <Secao titulo="Compras parceladas"><CartaoParcelas parcelas={d.parcelas} /></Secao>
      <Secao titulo="Tarifas, estornos e pagamentos"><CartaoForaConsumo fora={d.fora_do_consumo} /></Secao>
      <Secao titulo="Evolução mensal dos gastos no cartão"><CartaoEvolucao evolucao={d.evolucao} /></Secao>
      <Secao titulo="Tabela detalhada de lançamentos"><CartaoTabelaLancamentos lancamentos={d.lancamentos} /></Secao>
    </>
  )
}

function Resultado({ d, aoCarregar }: { d: Dados; aoCarregar: (d: Dados) => void }) {
  useEffect(() => { aoCarregar(d) }, [d, aoCarregar])
  return (
    <>
      <p className="mb-3 flex flex-wrap items-center gap-2 text-sm"><SeloFonte rotulo={d.meta.fonte_rotulo} tom={d.meta.fonte_tom} /></p>
      {d.a_revisar > 0 && (
        <p className="mb-3 text-xs" style={mudo}>{d.a_revisar} lançamento(s) a categorizar (feito no Streamlit).</p>
      )}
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
  // Última resposta: os filtros ficam montados enquanto uma nova busca roda (senão o campo de busca perde o foco).
  const [ultima, setUltima] = useState<Dados | null>(null)

  return (
    <>
      <header className="mb-3">
        <h2 className="text-lg font-semibold">Cartão de Crédito</h2>
        <p className="text-xs" style={mudo}>Controle mensal da fatura, categorias de consumo, parcelas, estornos e tarifas.</p>
        <p className="mt-1 text-xs" style={mudo}>Categorizar lançamentos, editar e o chat do cartão continuam no Streamlit.</p>
      </header>
      {ultima && !ultima.vazio && <CartaoFiltros opcoes={ultima.opcoes} padroes={ultima.padroes} />}
      <CarregaDados chave={JSON.stringify(p)} buscar={() => buscarCartao(p)}>
        {(d) => <Resultado d={d} aoCarregar={setUltima} />}
      </CarregaDados>
    </>
  )
}
