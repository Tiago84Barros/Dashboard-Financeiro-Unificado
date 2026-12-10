import { Cartao as Bloco } from "@/kit/Cartao"
import { GraficoBarras } from "@/kit/GraficoBarras"
import { Tabela, type Coluna, type Valor } from "@/kit/Tabela"
import { moeda } from "@/lib/format"
import type { Cartao, ParcelaCartao, ProjecaoCartao } from "./tipos"

const mudo = { color: "var(--texto-suave)" } as const
const celulaMoeda = (v: Valor): string => moeda(typeof v === "number" ? v : null)

type Linha<T> = T & { chave: string }
const comChave = <T,>(itens: T[]): Linha<T>[] => itens.map((x, i) => ({ ...x, chave: String(i) }))

const colunasParcelas: Coluna<Linha<ParcelaCartao>>[] = [
  { chave: "estabelecimento", rotulo: "Estabelecimento", valor: (p) => p.estabelecimento },
  { chave: "categoria", rotulo: "Categoria", valor: (p) => p.categoria },
  { chave: "final", rotulo: "Final", valor: (p) => p.final },
  { chave: "parcela_atual", rotulo: "Parcela atual", valor: (p) => p.parcela_atual, formatar: (v) => String(v) },
  { chave: "total_parcelas", rotulo: "Total parcelas", valor: (p) => p.total_parcelas, formatar: (v) => String(v) },
  { chave: "valor_mes", rotulo: "Valor no mês", valor: (p) => p.valor_mes, formatar: celulaMoeda },
  { chave: "restantes", rotulo: "Restantes", valor: (p) => p.restantes, formatar: (v) => String(v) },
  { chave: "pendente", rotulo: "Pendente estimado", valor: (p) => p.pendente, formatar: celulaMoeda },
]

const colunasProjecao: Coluna<Linha<ProjecaoCartao>>[] = [
  { chave: "mes", rotulo: "Mês", valor: (p) => p.mes },
  { chave: "valor", rotulo: "Valor projetado", valor: (p) => p.valor, formatar: celulaMoeda },
  { chave: "parcelas", rotulo: "Parcelas futuras", valor: (p) => p.parcelas, formatar: (v) => String(v) },
]

function Projecao({ projecao }: { projecao: ProjecaoCartao[] }) {
  if (projecao.length === 0) return <p style={mudo}>Não há parcelas futuras a projetar no filtro atual.</p>
  return (
    <div className="grid gap-4 md:grid-cols-2">
      <GraficoBarras rotulo="Projeção de faturas futuras" dados={projecao.map((p) => ({ mes: p.mes, valor: p.valor }))} categoria="mes"
                     series={[{ chave: "valor", nome: "Valor projetado", cor: "var(--cor-alerta)" }]} />
      <Tabela rotulo="Projeção de faturas futuras" colunas={colunasProjecao} linhas={comChave(projecao)} idLinha={(p) => p.chave} />
    </div>
  )
}

/** Compras parceladas: pendente por estabelecimento, tabela das parcelas e projeção das faturas futuras. */
export function CartaoParcelas({ parcelas }: { parcelas: Cartao["parcelas"] }) {
  if (parcelas.linhas.length === 0) return <p style={mudo}>Nenhuma compra parcelada no filtro atual.</p>
  return (
    <div className="grid gap-4">
      <div className="grid gap-4 md:grid-cols-2">
        <Bloco titulo="Pendente estimado por estabelecimento">
          <GraficoBarras rotulo="Pendente estimado por estabelecimento" dados={parcelas.grafico.map((g) => ({ ...g }))}
                         categoria="estabelecimento" series={[{ chave: "pendente", nome: "Pendente estimado", cor: "var(--cor-info)" }]} horizontal />
        </Bloco>
        <Tabela rotulo="Compras parceladas" colunas={colunasParcelas} linhas={comChave(parcelas.linhas)} idLinha={(p) => p.chave} />
      </div>
      <h3 className="text-sm font-semibold">Projeção de faturas futuras pelas parcelas restantes</h3>
      <Projecao projecao={parcelas.projecao} />
    </div>
  )
}
