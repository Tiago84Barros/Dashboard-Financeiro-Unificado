import { GraficoBarras } from "@/kit/GraficoBarras"
import { Tabela, type Coluna, type Valor } from "@/kit/Tabela"
import { dataCompleta, moeda } from "@/lib/format"
import type { Cartao, LinhaForaConsumo } from "./tipos"

type Linha = LinhaForaConsumo & { chave: string }

const colunas: Coluna<Linha>[] = [
  { chave: "data", rotulo: "Data", valor: (l) => l.data, formatar: (v) => dataCompleta(typeof v === "string" ? v : null) },
  { chave: "tipo", rotulo: "Tipo", valor: (l) => l.tipo },
  { chave: "descricao", rotulo: "Descrição", valor: (l) => l.descricao },
  { chave: "categoria", rotulo: "Categoria", valor: (l) => l.categoria },
  { chave: "valor", rotulo: "Valor (R$)", valor: (l) => l.valor, formatar: (v: Valor) => moeda(typeof v === "number" ? v : null) },
]

/** Tarifas, estornos, pagamentos e ajustes: total por tipo em barras e as maiores linhas em tabela. */
export function CartaoForaConsumo({ fora }: { fora: Cartao["fora_do_consumo"] }) {
  if (fora.linhas.length === 0) {
    return <p style={{ color: "var(--texto-suave)" }}>Nenhuma tarifa, estorno, pagamento ou ajuste no filtro atual.</p>
  }
  return (
    <div className="grid gap-4 md:grid-cols-2">
      <GraficoBarras rotulo="Total por tipo de lançamento" dados={fora.por_tipo.map((t) => ({ ...t }))} categoria="tipo"
                     series={[{ chave: "total", nome: "Total", cor: "var(--cor-alerta)" }]} />
      <Tabela rotulo="Tarifas, estornos e pagamentos" colunas={colunas}
              linhas={fora.linhas.map((l, i) => ({ ...l, chave: String(i) }))} idLinha={(l) => l.chave} />
    </div>
  )
}
