import { Cartao as Bloco } from "@/kit/Cartao"
import { FiltroBusca, FiltroMarca, FiltroNumero, FiltroSelecao } from "@/kit/Filtros"
import { FILTRO_CARTAO as F } from "./cartaoParams"
import type { Cartao as Dados } from "./tipos"

const lista = (itens: (string | number)[]) => itens.map((v) => ({ valor: String(v), rotulo: String(v) }))

const rotuloPeriodo = (v: number | null): string => (v === null ? "todos" : String(v))

/** Filtros da aba. Ano e mês abrem no padrão que a API devolve (`padroes`); `null` é "Todos". */
export function CartaoFiltros({ opcoes, padroes }: { opcoes: Dados["opcoes"]; padroes: Dados["padroes"] }) {
  const anoPadrao = rotuloPeriodo(padroes.ano)
  const mesPadrao = rotuloPeriodo(padroes.mes)
  const todos = { valor: "todos", rotulo: "Todos" }
  return (
    <div role="group" aria-label="Filtros do cartão" className="mb-4">
    <Bloco><div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
      <FiltroSelecao nome={F.ano} rotulo="Ano" opcoes={[todos, ...lista(opcoes.anos)]} padrao={anoPadrao} />
      <FiltroSelecao nome={F.mes} rotulo="Mês de referência"
                     opcoes={[todos, ...opcoes.meses.map((m) => ({ valor: String(m.valor), rotulo: m.rotulo }))]} padrao={mesPadrao} />
      <FiltroSelecao nome={F.final} rotulo="Final do cartão" opcoes={lista(["Todos", ...opcoes.finais])} padrao="Todos" />
      <FiltroSelecao nome={F.categoria} rotulo="Categoria" opcoes={lista(["Todas", ...opcoes.categorias])} padrao="Todas" />
      <FiltroSelecao nome={F.tipo} rotulo="Tipo de lançamento" opcoes={lista(opcoes.tipos)} padrao="Todos" />
      <FiltroBusca nome={F.busca} rotulo="Buscar por descrição" />
      <FiltroNumero nome={F.minimo} rotulo="Valor mínimo" passo={50} />
      <div className="flex items-end pb-1.5">
        <FiltroMarca nome={F.parceladas} rotulo="Apenas parceladas" />
      </div>
    </div></Bloco></div>
  )
}
