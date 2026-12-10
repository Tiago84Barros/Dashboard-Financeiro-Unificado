import { Cartao as Bloco } from "@/kit/Cartao"
import { GraficoBarras } from "@/kit/GraficoBarras"
import { GraficoPizza } from "@/kit/GraficoPizza"
import { fatiasRosca } from "./cartaoRosca"
import type { Cartao } from "./tipos"

const mudo = { color: "var(--texto-suave)" } as const

const top10 = <T,>(itens: T[]): T[] => itens.slice(0, 10)

function Vazio({ texto }: { texto: string }) {
  return <p className="text-sm" style={mudo}>{texto}</p>
}

/** Rosca de categorias, barras das categorias e barras dos estabelecimentos (top 10). */
export function CartaoGraficos({ categorias, estabelecimentos }: Pick<Cartao, "categorias" | "estabelecimentos">) {
  const barrasCategoria = top10(categorias).map((c) => ({ categoria: c.categoria, total: c.total }))
  const barrasLoja = top10(estabelecimentos).map((e) => ({ estabelecimento: e.estabelecimento, total: e.total }))
  return (
    <div className="grid gap-4">
      <div className="grid gap-4 md:grid-cols-2">
        <Bloco titulo="Distribuição dos gastos por categoria">
          {categorias.length === 0 ? <Vazio texto="Sem compras reais no filtro atual." />
            : <GraficoPizza rotulo="Distribuição dos gastos por categoria" dados={fatiasRosca(categorias)} />}
        </Bloco>
        <Bloco titulo="Categorias que mais pesaram na fatura">
          {categorias.length === 0 ? <Vazio texto="Sem categorias de consumo para exibir." />
            : <GraficoBarras rotulo="Categorias que mais pesaram na fatura" dados={barrasCategoria} categoria="categoria"
                             series={[{ chave: "total", nome: "Total", cor: "var(--cor-negativo)" }]} />}
        </Bloco>
      </div>
      <Bloco titulo="Maiores gastos por estabelecimento">
        {estabelecimentos.length === 0 ? <Vazio texto="Sem estabelecimentos de compra para exibir." />
          : <GraficoBarras rotulo="Maiores gastos por estabelecimento" dados={barrasLoja} categoria="estabelecimento"
                           series={[{ chave: "total", nome: "Total", cor: "var(--cor-info)" }]} altura={360} horizontal />}
      </Bloco>
    </div>
  )
}
