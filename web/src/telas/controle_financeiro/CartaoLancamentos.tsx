import { GraficoLinha } from "@/kit/GraficoLinha"
import { Tabela, type Coluna, type Valor } from "@/kit/Tabela"
import { dataCompleta, moeda } from "@/lib/format"
import { corDoTom } from "@/lib/tons"
import type { Cartao, LancamentoCartao } from "./tipos"

const mudo = { color: "var(--texto-suave)" } as const
type Linha = LancamentoCartao & { chave: string }

const data = (v: Valor) => dataCompleta(typeof v === "string" ? v : null)
const texto = (v: Valor) => (typeof v === "string" && v !== "" ? v : "—")

const colunas: Coluna<Linha>[] = [
  { chave: "vencimento", rotulo: "Vencimento", valor: (l) => l.vencimento, formatar: data },
  { chave: "compra", rotulo: "Compra", valor: (l) => l.compra, formatar: data },
  { chave: "final", rotulo: "Final", valor: (l) => l.final },
  { chave: "tipo", rotulo: "Tipo", valor: (l) => l.tipo },
  { chave: "descricao", rotulo: "Descrição", valor: (l) => l.descricao },
  { chave: "categoria", rotulo: "Categoria", valor: (l) => l.categoria },
  { chave: "parcela", rotulo: "Parcela", valor: (l) => l.parcela, formatar: texto },
  { chave: "recorrencia", rotulo: "Recorrência", valor: (l) => l.recorrencia },
  { chave: "valor_fatura", rotulo: "Valor fatura", valor: (l) => l.valor_fatura, formatar: (v) => moeda(typeof v === "number" ? v : null) },
  { chave: "origem", rotulo: "Origem", valor: (l) => l.origem },
]

export function CartaoEvolucao({ evolucao }: { evolucao: Cartao["evolucao"] }) {
  if (evolucao.length < 2) return <p style={mudo}>Ainda não há meses suficientes para comparar a evolução.</p>
  return (
    <GraficoLinha rotulo="Evolução mensal dos gastos no cartão" dados={evolucao.map((e) => ({ rotulo: e.rotulo, total: e.total }))}
                  categoria="rotulo" series={[{ chave: "total", nome: "Compras", cor: "var(--cor-info)" }]} />
  )
}

/** Tabela detalhada (com a legenda de corte). Só leitura: a edição fica no painel "Editar lançamento da fatura" logo abaixo. */
export function CartaoTabelaLancamentos({ lancamentos }: { lancamentos: Cartao["lancamentos"] }) {
  const linhas = lancamentos.linhas.map((l, i) => ({ ...l, chave: String(i) }))
  return (
    <>
      <Tabela rotulo="Lançamentos do cartão" colunas={colunas} linhas={linhas} idLinha={(l) => l.chave} />
      {lancamentos.total > lancamentos.limite && (
        <p className="mt-2 text-xs" style={mudo}>Exibindo {lancamentos.limite} de {lancamentos.total} lançamentos.</p>
      )}
    </>
  )
}

export function CartaoInsights({ insights }: { insights: Cartao["insights"] }) {
  if (insights.length === 0) return <p style={mudo}>Sem insights para o filtro atual.</p>
  return (
    <ul aria-label="Insights automáticos" className="space-y-2 text-sm">
      {insights.map((i, k) => (
        <li key={k} data-tom={i.tom} className="rounded-md border-l-4 px-3 py-2"
            style={{ borderColor: corDoTom(i.tom), background: "var(--cartao)" }}>{i.texto}</li>
      ))}
    </ul>
  )
}
