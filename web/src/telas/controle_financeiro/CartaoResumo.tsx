import { KpiCard } from "@/kit/KpiCard"
import { moeda } from "@/lib/format"
import type { Cartao } from "./tipos"

type Kpis = NonNullable<Cartao["kpis"]>

/** Os 8 indicadores do resumo da fatura: valor formatado aqui; texto e tom vêm da API. */
export function CartaoResumo({ kpis }: { kpis: Kpis }) {
  return (
    <div role="group" aria-label="Indicadores da fatura" className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
      <KpiCard id="total-compras" titulo="Total de compras reais" valor={moeda(kpis.total_compras.valor)}
               detalhe={kpis.total_compras.descricao} tom={kpis.total_compras.tom} />
      <KpiCard id="total-liquido" titulo="Total líquido da fatura" valor={moeda(kpis.total_liquido.valor)}
               detalhe={kpis.total_liquido.descricao} tom={kpis.total_liquido.tom} />
      <KpiCard id="ticket-medio" titulo="Ticket médio" valor={moeda(kpis.ticket_medio.valor)}
               detalhe={kpis.ticket_medio.descricao} tom={kpis.ticket_medio.tom} />
      <KpiCard id="maior-compra" titulo="Maior compra" valor={moeda(kpis.maior_compra.valor)}
               detalhe={kpis.maior_compra.descricao} tom={kpis.maior_compra.tom} />
      <KpiCard id="parceladas" titulo="Compras parceladas" valor={moeda(kpis.parceladas.valor)}
               detalhe={kpis.parceladas.descricao} tom={kpis.parceladas.tom} />
      <KpiCard id="tarifas" titulo="Tarifas e encargos" valor={moeda(kpis.tarifas.valor)}
               detalhe={kpis.tarifas.descricao} tom={kpis.tarifas.tom} />
      <KpiCard id="estornos" titulo="Estornos" valor={moeda(kpis.estornos.valor)}
               detalhe={kpis.estornos.descricao} tom={kpis.estornos.tom} />
      <KpiCard id="categoria-dominante" titulo="Categoria dominante" valor={kpis.categoria_dominante.valor || "N/D"}
               detalhe={kpis.categoria_dominante.descricao} tom={kpis.categoria_dominante.tom} quebraValor />
    </div>
  )
}
