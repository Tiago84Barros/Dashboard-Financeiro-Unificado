import { Fragment, useCallback, useEffect, useState } from "react"
import { Avisos } from "@/kit/Avisos"
import { CarregaDados } from "@/kit/CarregaDados"
import { Cartao } from "@/kit/Cartao"
import { FiltroBusca, FiltroMarca, FiltroSelecao } from "@/kit/Filtros"
import { KpiCard } from "@/kit/KpiCard"
import { Secao } from "@/kit/Secao"
import { SeloFonte } from "@/kit/SeloFonte"
import { dataCompleta, moeda } from "@/lib/format"
import { useRota } from "@/lib/rota"
import { buscarTabelas, type ParamsTabelas } from "./api"
import { Conciliacao } from "./Conciliacao"
import { Extratos } from "./Extratos"
import { EditarLancamento } from "./EditarLancamento"
import { corLancamento, valorLancamento } from "./lancamento"
import type { Tabelas as Dados } from "./tipos"

const mudo = { color: "var(--texto-suave)" } as const

/** Teto da busca na API (acima disso ela recusa com 422). */
const TAMANHO_BUSCA = 200
const TIPOS = ["Todos", "Receitas", "Despesas", "Investimentos"]
const NOMES_MES = ["Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro"]
const OPCOES_MES = [
  { valor: "todos", rotulo: "Todos" },
  ...NOMES_MES.map((nome, i) => ({ valor: String(i + 1), rotulo: `${String(i + 1).padStart(2, "0")} - ${nome}` })),
]

/** Inteiro da URL dentro da faixa que a API aceita; outra coisa cai no padrão (a API recusaria com 422). */
function lerInteiro(bruto: string | null, min: number, max: number): number | undefined {
  if (bruto === null || !/^\d{1,4}$/.test(bruto)) return undefined
  const n = Number(bruto)
  return n >= min && n <= max ? n : undefined
}

/** O que o usuário mudou na URL, no formato da API. O que não veio fica de fora: vale o padrão da API. */
function paramsDaUrl(p: URLSearchParams): ParamsTabelas {
  const ano = p.get("t_ano")
  const tipo = p.get("t_tipo")
  return {
    tipo: tipo !== null && TIPOS.includes(tipo) ? tipo : undefined,
    categoria: p.get("t_cat")?.slice(0, TAMANHO_BUSCA) ?? undefined,
    ano: ano === "todos" ? "todos" : lerInteiro(ano, 2000, 2100),
    mes: lerInteiro(p.get("t_mes"), 1, 12),
    dia: lerInteiro(p.get("t_dia"), 1, 31),
    texto: p.get("t_busca")?.slice(0, TAMANHO_BUSCA) ?? undefined,
    incluir_fatura: p.get("t_fatura") === "1",
  }
}

/** Sem filtro nenhum na URL, a tabela abre só com as linhas mais recentes; o resto aparece no botão ou ao filtrar. */
const LINHAS_SEM_FILTRO = 10

/** Algum filtro da consulta saiu do padrão (a URL guarda só o que o usuário mudou). */
const temFiltro = (p: URLSearchParams) => [...p.keys()].some((k) => k.startsWith("t_"))

const listaOpcoes = (itens: (string | number)[]) => itens.map((v) => ({ valor: String(v), rotulo: String(v) }))

function Filtros({ d }: { d: Dados }) {
  // O padrão do ano é o mais recente (primeiro da lista, que a API manda do mais novo ao mais antigo): com a URL
  // limpa é o ano que a API aplica. A URL guarda só o que o usuário mudou.
  const anoPadrao = d.opcoes.anos.length > 0 ? String(d.opcoes.anos[0]) : "todos"
  const comDia = d.filtros.ano !== null && d.filtros.mes !== null
  return (
    <div className="mb-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
      <FiltroSelecao nome="t_tipo" rotulo="Tipo" opcoes={listaOpcoes(TIPOS)} padrao="Todos" />
      <FiltroSelecao nome="t_cat" rotulo="Categoria" opcoes={listaOpcoes(["Todas", ...d.opcoes.categorias])} padrao="Todas" />
      <FiltroSelecao nome="t_ano" rotulo="Ano" opcoes={[{ valor: "todos", rotulo: "Todos" }, ...listaOpcoes(d.opcoes.anos)]} padrao={anoPadrao} />
      <FiltroSelecao nome="t_mes" rotulo="Mês da consulta" opcoes={OPCOES_MES} padrao="todos" />
      {comDia && (
        <FiltroSelecao nome="t_dia" rotulo="Dia" opcoes={[{ valor: "todos", rotulo: "Todos" }, ...listaOpcoes(d.opcoes.dias)]} padrao="todos" />
      )}
      <FiltroBusca nome="t_busca" rotulo="Buscar na descrição" />
      <div className="flex items-end pb-1.5">
        <FiltroMarca nome="t_fatura" rotulo="Incluir fatura de cartão (fluxo futuro)" />
      </div>
    </div>
  )
}

interface Edicao { ano: number; mes: number; aoGravar: (mensagem: string) => void }
interface Corte { tudo: boolean; verTudo: () => void }

function TabelaLancamentos({ d, edicao, corte }: { d: Dados; edicao: Edicao; corte: Corte }) {
  const [editando, setEditando] = useState<string | null>(null)
  if (d.linhas.length === 0) return <p style={mudo}>Nenhum lançamento com os filtros aplicados.</p>
  const linhas = corte.tudo ? d.linhas : d.linhas.slice(0, LINHAS_SEM_FILTRO)
  const escondidas = d.linhas.length - linhas.length
  return (
    <>
      <div className="overflow-x-auto">
        <table aria-label="Lançamentos" className="w-full text-sm">
          <thead>
            <tr>
              {["Data", "Descrição", "Categoria", "Tipo", "Valor", "Conta", "Ações"].map((r) => (
                <th key={r} scope="col" className={`px-2 py-1 ${r === "Valor" ? "text-right" : "text-left"} font-semibold`}>{r}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {linhas.map((l) => (
              <Fragment key={l.id}>
              <tr data-testid={`linha-${l.id}`} className="border-t" style={{ borderColor: "var(--borda)" }}>
                <td className="whitespace-nowrap px-2 py-1">{l.data ? dataCompleta(l.data) : "N/D"}</td>
                <td className="max-w-[18rem] truncate px-2 py-1" title={l.descricao}>{l.descricao || "N/D"}</td>
                <td className="px-2 py-1">{l.categoria || "N/D"}</td>
                <td className="px-2 py-1 text-xs font-semibold" style={{ color: corLancamento(l.tom) }}>{l.tipo}</td>
                <td className="whitespace-nowrap px-2 py-1 text-right font-semibold" style={{ color: corLancamento(l.tom) }}>{valorLancamento(l)}</td>
                <td className="px-2 py-1">{l.conta || "N/D"}</td>
                <td className="px-2 py-1">
                  <button type="button" className="text-xs underline" aria-expanded={editando === String(l.id)}
                          aria-label={`Editar o lançamento de ${l.data ? dataCompleta(l.data) : "data N/D"}: ${l.descricao || "sem descrição"}`}
                          onClick={() => setEditando(editando === String(l.id) ? null : String(l.id))}>
                    {editando === String(l.id) ? "Fechar" : "Editar"}
                  </button>
                </td>
              </tr>
              {editando === String(l.id) && (
                <tr>
                  <td colSpan={7} className="px-2 py-3">
                    <EditarLancamento l={l} ano={edicao.ano} mes={edicao.mes} aoGravar={edicao.aoGravar} aoFechar={() => setEditando(null)} />
                  </td>
                </tr>
              )}
              </Fragment>
            ))}
          </tbody>
        </table>
      </div>
      {escondidas > 0 && (
        <p className="mt-2 flex flex-wrap items-center gap-2 text-xs" style={mudo}>
          <span>Mostrando os {linhas.length} lançamentos mais recentes. Use os filtros acima para achar outros.</span>
          <button type="button" className="underline" onClick={corte.verTudo}>Mostrar todos ({d.linhas.length})</button>
        </p>
      )}
      <p className="mt-2 text-xs" style={mudo}>
        {d.total >= d.limite ? `Exibindo ${d.limite} de ${d.total} registros.` : `${d.total} lançamento(s) encontrado(s).`}
      </p>
    </>
  )
}

function Resultado({ d, aoCarregar, edicao, corte }: { d: Dados; aoCarregar: (d: Dados) => void; edicao: Edicao; corte: Corte }) {
  useEffect(() => { aoCarregar(d) }, [d, aoCarregar])
  const k = d.kpis
  return (
    <>
      <p className="mb-3 flex flex-wrap items-center gap-2 text-sm">
        <SeloFonte rotulo={d.meta.fonte_rotulo} tom={d.meta.fonte_tom} />
      </p>
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <KpiCard id="total-filtrado" titulo="Total Filtrado" valor={moeda(k.total_filtrado.valor)}
                 detalhe={`${k.total_filtrado.quantidade} lançamento(s) selecionado(s)`} tom="info" />
        <KpiCard id="entradas" titulo="Entradas" valor={moeda(k.entradas)}
                 detalhe="Receitas no período, qualquer que seja o tipo marcado" tom="positivo" />
        <KpiCard id="saidas" titulo="Saídas" valor={moeda(k.saidas)}
                 detalhe="Despesas no período, qualquer que seja o tipo marcado" tom="negativo" />
        <KpiCard id="investimentos" titulo="Investimentos" valor={moeda(k.investimentos)}
                 detalhe="Aportes no período, qualquer que seja o tipo marcado" tom="info" />
      </div>
      <div className="mt-4">
        <Cartao><TabelaLancamentos d={d} edicao={edicao} corte={corte} /></Cartao>
      </div>
      <Avisos avisos={d.avisos} />
    </>
  )
}

/**
 * Aba Tabelas: conciliação do mês do topo, consulta de lançamentos (filtros, KPIs, tabela, edição por linha) e extratos.
 * `versao` muda a cada gravação (aqui ou no "Novo lançamento" do topo) e relê a consulta.
 */
export function Tabelas({ ano, mes, versao = 0 }: { ano: number; mes: number; versao?: number }) {
  const { params } = useRota()
  const p = paramsDaUrl(params)
  // Última resposta: os filtros ficam montados enquanto uma nova busca roda (senão o campo de busca perde o foco).
  const [ultima, setUltima] = useState<Dados | null>(null)
  const [gravacoes, setGravacoes] = useState(0)
  const [gravado, setGravado] = useState<string | null>(null)
  // "Mostrar todos" vale até a tela sair: sobrevive à releitura depois de uma gravação.
  const [verTudo, setVerTudo] = useState(false)
  const corte: Corte = { tudo: verTudo || temFiltro(params), verTudo: () => setVerTudo(true) }
  const aoGravar = useCallback((mensagem: string) => {
    setGravado(mensagem)
    setGravacoes((n) => n + 1)
  }, [])
  return (
    <>
      <Conciliacao ano={ano} mes={mes} revisao={gravacoes} />
      <Secao titulo="Consulta de lançamentos">
        {ultima && <Filtros d={ultima} />}
        {gravado && <p role="status" className="mb-3 text-sm" style={{ color: "var(--cor-positivo)" }}>{gravado}</p>}
        <CarregaDados chave={`${JSON.stringify(p)}#${versao}#${gravacoes}`} buscar={() => buscarTabelas(p)}>
          {(d) => <Resultado d={d} aoCarregar={setUltima} edicao={{ ano, mes, aoGravar }} corte={corte} />}
        </CarregaDados>
      </Secao>
      {/* Fora do bloco da consulta: só recarregam quando ano ou mês mudam e seguem na tela se a consulta falhar.
          Seguem o ano e o mês aplicados à consulta, não o mês do topo da tela. */}
      {ultima && <Extratos ano={ultima.filtros.ano ?? undefined} mes={ultima.filtros.mes ?? undefined} aoGravar={aoGravar} />}
      <p className="mt-8 text-sm" style={mudo}>
        Lançamentos: crie no botão "Novo lançamento" do topo e edite pelo "Editar" de cada linha. Os extratos importados se revisam no "Revisar um movimento" logo acima. A fatura do cartão se categoriza e edita na aba Cartão de Crédito.
      </p>
    </>
  )
}
