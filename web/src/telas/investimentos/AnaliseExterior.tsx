import { Avisos } from "@/kit/Avisos"
import { CarregaDados } from "@/kit/CarregaDados"
import { KpiCard } from "@/kit/KpiCard"
import { Secao } from "@/kit/Secao"
import { AnaliseDesempenho } from "./AnaliseDesempenho"
import { buscarAnaliseExterior } from "./api"
import { Confronto, Info, Medias } from "./BlocosClasse"
import { CardDoAtivo } from "./CardDoAtivo"
import { ChatCarteira } from "./ChatCarteira"
import { DetalhesTecnicos } from "@/kit/DetalhesTecnicos"
import type { AnaliseExteriorPayload } from "./tipos"

function Conteudo({ p }: { p: AnaliseExteriorPayload }) {
  if (!p.tem_posicoes) {
    return (
      <>
        <Info>{p.mensagem}</Info>
        <Avisos avisos={p.avisos} />
        <DetalhesTecnicos detalhes={p.detalhes} />
      </>
    )
  }
  return (
    <>
      <Secao titulo={p.titulo} subtitulo={p.subtitulo}>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-6">
          {p.kpis.map((k, i) => <KpiCard key={k.id} id={k.id} titulo={k.titulo} valor={k.valor} detalhe={k.detalhe} tom={k.tom} atrasoMs={i * 40} />)}
        </div>
      </Secao>
      <Secao titulo={p.titulo_posicoes}>
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3">
          {p.cards.map((c) => <CardDoAtivo key={c.ticker} c={c} />)}
        </div>
      </Secao>
      <AnaliseDesempenho subaba="exterior" />
      {p.valuations && <Medias v={p.valuations} />}
      {p.confronto && <Confronto c={p.confronto} />}
      <Avisos avisos={p.avisos} />
      <DetalhesTecnicos detalhes={p.detalhes} />
      <ChatCarteira classe="exterior" />
    </>
  )
}

/** Análise › Exterior (`views/investimentos.py`): KPIs, cards, médias de valuation e confronto com o universo dos EUA. */
export function AnaliseExterior() {
  return <CarregaDados buscar={buscarAnaliseExterior}>{(p) => <Conteudo p={p} />}</CarregaDados>
}
