import { moeda, percentual } from "@/lib/format"
import { KpiCard } from "@/kit/KpiCard"
import type { Dashboard, Kpis, Tom } from "@/types"

interface Cartao { id: string; titulo: string; valor: string; detalhe: string; tom: Tom }

function montar(kpis: Kpis, meta: Dashboard["meta"]): Cartao[] {
  const lista: Cartao[] = []
  if (meta.tem_carteira) {
    const p = kpis.patrimonio_investido
    lista.push({
      id: "patrimonio", titulo: "Patrimônio investido", valor: moeda(p.valor), tom: "info",
      detalhe: p.valor === null
        ? "Valor de mercado da carteira indisponível"
        : `Valor de mercado consolidado · ${p.num_ativos} ativos`,
    })
  }
  if (meta.tem_caixa) {
    const s = kpis.saldo_mes
    lista.push({
      id: "saldo", titulo: "Saldo líquido do mês", valor: moeda(s.valor), tom: s.tom,
      detalhe: `Receitas menos despesas (aportes não são despesa) · ${s.rotulo_status}`,
    })
    const t = kpis.taxa_poupanca
    lista.push({
      id: "taxa", titulo: "Taxa de poupança", valor: percentual(t.valor), tom: t.tom,
      detalhe: t.valor === null
        ? "Taxa indisponível: os aportes do mês não foram lidos"
        : `Sobra ${moeda(t.sobra)} + aportes ${moeda(t.aportes)}${t.no_teto ? " · no teto da renda" : ""} · meta ${t.meta}% · ${t.rotulo_status}`,
    })
  }
  if (meta.tem_carteira) {
    const r = kpis.rentabilidade
    lista.push({
      id: "rentabilidade", titulo: "Rentabilidade da carteira", valor: percentual(r.valor, true), tom: r.tom,
      detalhe: r.valor === null
        ? "Rentabilidade indisponível: a carteira não foi lida"
        : `Sobre o custo consolidado · ${r.tom === "positivo" ? "resultado positivo" : "resultado negativo"}`,
    })
    const v = kpis.proventos
    lista.push({
      id: "proventos", titulo: "Proventos recebidos", valor: moeda(v.mes), tom: "positivo",
      detalhe: v.mes === null || v.ano === null
        ? "Proventos da carteira indisponíveis"
        : `Pagos no mês · no ano: ${moeda(v.ano)}`,
    })
  }
  return lista
}

export function KpiGrid({ kpis, meta }: { kpis: Kpis; meta: Dashboard["meta"] }) {
  const cartoes = montar(kpis, meta)
  if (cartoes.length === 0) return null
  return (
    <div className="mt-6 grid gap-4" style={{ gridTemplateColumns: `repeat(auto-fit, minmax(210px, 1fr))` }}
         aria-label="Indicadores financeiros principais">
      {cartoes.map((c, i) => (
        <KpiCard key={c.id} id={c.id} titulo={c.titulo} valor={c.valor} detalhe={c.detalhe} tom={c.tom} atrasoMs={i * 60} />
      ))}
    </div>
  )
}
