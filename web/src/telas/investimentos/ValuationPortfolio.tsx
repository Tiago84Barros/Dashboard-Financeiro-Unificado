import { Avisos } from "@/kit/Avisos"
import { CarregaDados } from "@/kit/CarregaDados"
import { KpiCard } from "@/kit/KpiCard"
import { Secao } from "@/kit/Secao"
import { buscarValuationPortfolio } from "./api"
import { DetalhesTecnicos } from "@/kit/DetalhesTecnicos"
import type { ValuationPortfolioPayload } from "./tipos"

function Conteudo({ p }: { p: ValuationPortfolioPayload }) {
  return (
    <Secao titulo={p.titulo}>
      {p.info && <p className="text-sm" style={{ color: "var(--cor-info)" }}>{p.info}</p>}
      {p.cards.length > 0 && (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {p.cards.map((c, i) => (
            <KpiCard key={c.chave} id={`valuation-${c.chave}`} titulo={c.rotulo} valor={c.valor} detalhe={c.sub}
                     tom="texto" atrasoMs={i * 40} />
          ))}
        </div>
      )}
      <Avisos avisos={p.avisos} />
      {p.legenda && <p className="mt-2 text-xs" style={{ color: "var(--texto-suave)" }}>{p.legenda}</p>}
      <DetalhesTecnicos detalhes={p.detalhes} />
    </Secao>
  )
}

/**
 * Valuation médio da carteira inteira, abaixo das posições da Visão Geral (como no Streamlit).
 * Rota própria: a busca de fundamentos é lenta e não atrasa o resto da Visão Geral.
 */
export function ValuationPortfolio() {
  return (
    <div className="mt-8" aria-label="Valuation médio do portfólio">
      <CarregaDados buscar={buscarValuationPortfolio}>{(p) => <Conteudo p={p} />}</CarregaDados>
    </div>
  )
}
