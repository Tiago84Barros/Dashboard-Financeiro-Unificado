import { Avisos } from "@/kit/Avisos"
import { CarregaDados } from "@/kit/CarregaDados"
import { KpiCard } from "@/kit/KpiCard"
import { Secao } from "@/kit/Secao"
import { buscarAnaliseExterior } from "./api"
import { Confronto, Info, Medias } from "./BlocosClasse"
import { suave } from "./estilosClasse"
import { CardDoAtivo } from "./CardDoAtivo"
import { DetalhesTecnicos } from "./Risco"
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
      {p.valuations && <Medias v={p.valuations} />}
      {p.confronto && <Confronto c={p.confronto} />}
      <p data-testid="nota-chat" className="mt-6 text-sm" style={suave}>{p.nota_chat}</p>
      <Avisos avisos={p.avisos} />
      <DetalhesTecnicos detalhes={p.detalhes} />
    </>
  )
}

/** Análise › Exterior (`views/investimentos.py`): KPIs, cards, médias de valuation e confronto com o universo dos EUA. */
export function AnaliseExterior() {
  return <CarregaDados buscar={buscarAnaliseExterior}>{(p) => <Conteudo p={p} />}</CarregaDados>
}
