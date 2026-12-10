import { Cartao } from "@/kit/Cartao"
import { CarregaDados } from "@/kit/CarregaDados"
import { FiltroSelecao } from "@/kit/Filtros"
import { Secao } from "@/kit/Secao"
import { Tabela, type Coluna, type Valor } from "@/kit/Tabela"
import { dataCompleta, moeda } from "@/lib/format"
import { useRota } from "@/lib/rota"
import { buscarExtratos } from "./api"
import type { Extratos as Dados, LinhaExtrato } from "./tipos"

const mudo = { color: "var(--texto-suave)" } as const
const STATUS = ["Todos", "pendente", "sugerida", "confirmada"]

/** Status da URL só vale se for um dos quatro; outro texto cai no padrão (a API recusaria com 422). */
const statusValido = (bruto: string | null): string | undefined => (bruto !== null && STATUS.includes(bruto) ? bruto : undefined)

const comTodos = (todos: string, itens: string[]) => [todos, ...itens].map((v) => ({ valor: v, rotulo: v }))

const celulaMoeda = (v: Valor): string => moeda(typeof v === "number" ? v : null)

type Linha = LinhaExtrato & { chave: string }

const colunas: Coluna<Linha>[] = [
  { chave: "data", rotulo: "Data", valor: (l) => l.data, formatar: (v) => (typeof v === "string" ? dataCompleta(v) : "N/D") },
  { chave: "banco", rotulo: "Banco", valor: (l) => l.banco },
  { chave: "descricao", rotulo: "Descrição", valor: (l) => l.descricao },
  { chave: "direcao", rotulo: "Direção", valor: (l) => l.direcao },
  { chave: "categoria", rotulo: "Categoria", valor: (l) => l.categoria },
  { chave: "status", rotulo: "Status", valor: (l) => l.status },
  { chave: "valor", rotulo: "Valor (R$)", valor: (l) => l.valor, formatar: celulaMoeda },
]

function Conteudo({ d }: { d: Dados }) {
  if (!d.disponivel) return <p style={mudo}>{d.aviso ?? "Os extratos bancários não estão disponíveis no momento."}</p>
  return (
    <>
      <div className="mb-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <FiltroSelecao nome="x_status" rotulo="Status do extrato" opcoes={comTodos("Todos", STATUS.slice(1))} padrao="Todos" />
        <FiltroSelecao nome="x_banco" rotulo="Banco" opcoes={comTodos("Todos", d.opcoes.bancos)} padrao="Todos" />
        <FiltroSelecao nome="x_dir" rotulo="Direção" opcoes={comTodos("Todos", d.opcoes.direcoes)} padrao="Todos" />
        <FiltroSelecao nome="x_cat" rotulo="Categoria do extrato" opcoes={comTodos("Todas", d.opcoes.categorias)} padrao="Todas" />
      </div>
      {d.linhas.length === 0 ? (
        <p style={mudo}>Nenhuma movimentação bancária importada para os filtros atuais.</p>
      ) : (
        <>
          <Tabela rotulo="Extratos bancários importados" colunas={colunas} linhas={d.linhas.map((l, i) => ({ ...l, chave: String(l.id ?? `sem-id-${i}`) }))}
                  idLinha={(l) => `extrato-${l.chave}`} />
          {/* `total` da API é o tamanho da leitura limitada, não o de movimentos: só se conta o que veio. */}
          <p className="mt-2 text-xs" style={mudo}>{d.linhas.length} movimentação(ões) listada(s).</p>
        </>
      )}
    </>
  )
}

/** Extratos importados, para o ano/mês da consulta de lançamentos (`undefined` = sem filtro). Só leitura. */
export function Extratos({ ano, mes }: { ano?: number; mes?: number }) {
  const { params } = useRota()
  const p = {
    status: statusValido(params.get("x_status")),
    banco: params.get("x_banco")?.slice(0, 200) ?? undefined,
    direcao: params.get("x_dir")?.slice(0, 200) ?? undefined,
    categoria: params.get("x_cat")?.slice(0, 200) ?? undefined,
    ano,
    mes,
  }
  return (
    <Secao titulo="Extratos bancários importados"
           subtitulo="O upload, a edição e a confirmação seguem no app Streamlit. Aqui entram conferência e filtros.">
      <CarregaDados chave={JSON.stringify(p)} buscar={() => buscarExtratos(p)}>
        {(d) => <Cartao><Conteudo d={d} /></Cartao>}
      </CarregaDados>
    </Secao>
  )
}
