import { Cartao as Bloco } from "@/kit/Cartao"
import { FiltroBusca, FiltroMarca, FiltroNumero, FiltroSelecao } from "@/kit/Filtros"
import type { Cartao as Dados } from "./tipos"

const lista = (itens: (string | number)[]) => itens.map((v) => ({ valor: String(v), rotulo: String(v) }))

/** Filtros da aba. Ano e mês começam no que a API aplicou com a URL limpa (`anoPadrao`, `mesPadrao`). */
export function CartaoFiltros({ opcoes, anoPadrao, mesPadrao }: { opcoes: Dados["opcoes"]; anoPadrao: string; mesPadrao: string }) {
  const todos = { valor: "todos", rotulo: "Todos" }
  return (
    <div role="group" aria-label="Filtros do cartão" className="mb-4">
    <Bloco><div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
      <FiltroSelecao nome="c_ano" rotulo="Ano" opcoes={[todos, ...lista(opcoes.anos)]} padrao={anoPadrao} />
      <FiltroSelecao nome="c_mes" rotulo="Mês de referência"
                     opcoes={[todos, ...opcoes.meses.map((m) => ({ valor: String(m.valor), rotulo: m.rotulo }))]} padrao={mesPadrao} />
      <FiltroSelecao nome="c_final" rotulo="Final do cartão" opcoes={lista(["Todos", ...opcoes.finais])} padrao="Todos" />
      <FiltroSelecao nome="c_cat" rotulo="Categoria" opcoes={lista(["Todas", ...opcoes.categorias])} padrao="Todas" />
      <FiltroSelecao nome="c_tipo" rotulo="Tipo de lançamento" opcoes={lista(opcoes.tipos)} padrao="Todos" />
      <FiltroBusca nome="c_busca" rotulo="Buscar por descrição" />
      <FiltroNumero nome="c_min" rotulo="Valor mínimo" passo={50} />
      <div className="flex items-end pb-1.5">
        <FiltroMarca nome="c_parc" rotulo="Apenas parceladas" />
      </div>
    </div></Bloco></div>
  )
}
