import { Fragment, useCallback, useState } from "react"
import { Avisos } from "@/kit/Avisos"
import { CarregaDados } from "@/kit/CarregaDados"
import { Cartao } from "@/kit/Cartao"
import { GraficoBarras } from "@/kit/GraficoBarras"
import { GraficoLinha } from "@/kit/GraficoLinha"
import { KpiCard } from "@/kit/KpiCard"
import { Recolhivel } from "@/kit/Recolhivel"
import { Secao } from "@/kit/Secao"
import { SeloFonte } from "@/kit/SeloFonte"
import { Tabela, type Coluna, type Valor } from "@/kit/Tabela"
import { dataCurta, moeda, percentual, percentualDeFracao } from "@/lib/format"
import { buscarDashboard } from "./api"
import { EditarLancamento } from "./EditarLancamento"
import { corLancamento, valorLancamento } from "./lancamento"
import type { Dashboard as Dados } from "./tipos"

const TAMANHO_DESCRICAO = 38

const mudo = { color: "var(--texto-suave)" } as const

const celulaMoeda = (v: Valor): string => moeda(typeof v === "number" ? v : null)
const celulaPct = (v: Valor): string => percentual(typeof v === "number" ? v : null)

type Categoria = Dados["categorias"]["itens"][number]
type Mes = Dados["historico_12m"][number]

const colunasMes: Coluna<Mes>[] = [
  { chave: "rotulo", rotulo: "Mês", valor: (m) => m.rotulo },
  { chave: "receitas", rotulo: "Receitas", valor: (m) => m.receitas, formatar: celulaMoeda },
  { chave: "despesas", rotulo: "Despesas", valor: (m) => m.despesas, formatar: celulaMoeda },
  { chave: "investimentos", rotulo: "Investimentos", valor: (m) => m.investimentos, formatar: celulaMoeda },
]

function Categorias({ categorias }: { categorias: Dados["categorias"] }) {
  if (categorias.itens.length === 0) return <p style={mudo}>Sem despesas registradas neste mês.</p>
  const colunas: Coluna<Categoria>[] = [
    { chave: "nome", rotulo: "Categoria", valor: (c) => c.nome },
    { chave: "gasto", rotulo: "Gasto", valor: (c) => c.gasto, formatar: celulaMoeda },
    ...(categorias.mostrar_pct_renda
      ? [{ chave: "pct_renda", rotulo: "% renda", valor: (c: Categoria) => c.pct_renda, formatar: celulaPct }]
      : []),
  ]
  return (
    <div className="grid gap-4 md:grid-cols-2">
      <GraficoBarras rotulo="Despesas por categoria" dados={categorias.itens.map((c) => ({ nome: c.nome, gasto: c.gasto }))}
                     categoria="nome" series={[{ chave: "gasto", nome: "Gasto", cor: "var(--cor-negativo)" }]} />
      <Tabela rotulo="Despesas por categoria" colunas={colunas} linhas={categorias.itens}
              idLinha={(c) => c.nome} ordemInicial={{ chave: "gasto", sentido: "desc" }} />
    </div>
  )
}

function Historico({ historico }: { historico: Dados["historico_12m"] }) {
  if (historico.length === 0) return <p style={mudo}>Histórico não disponível.</p>
  return (
    <>
      <GraficoLinha rotulo="Últimos 12 meses" dados={historico.map((m) => ({ ...m }))} categoria="rotulo"
                    series={[{ chave: "receitas", nome: "Receitas", cor: "var(--cor-positivo)" },
                             { chave: "despesas", nome: "Despesas", cor: "var(--cor-negativo)" },
                             { chave: "investimentos", nome: "Investimentos", cor: "var(--cor-info)" }]} />
      <Recolhivel>
        <Tabela rotulo="Últimos 12 meses" colunas={colunasMes} linhas={historico} idLinha={(m) => `${m.ano}-${m.mes}`} />
      </Recolhivel>
    </>
  )
}

interface Edicao { ano: number; mes: number; aoGravar: (mensagem: string) => void; reabrir: boolean }

/** Escondidos até o usuário pedir. Mostram tudo o que os cartões do mês somam, de
 * qualquer origem; o lançamento manual abre o mesmo editor da aba Tabelas. */
function Lancamentos({ lancamentos, edicao }: { lancamentos: Dados["lancamentos"]; edicao: Edicao }) {
  const [editando, setEditando] = useState<string | null>(null)
  if (lancamentos.total === 0 && lancamentos.linhas.length === 0) {
    return <p style={mudo}>Nenhum lançamento neste mês.</p>
  }
  return (
    <Recolhivel mostrar={`Mostrar lançamentos (${lancamentos.linhas.length})`} esconder="Esconder lançamentos"
                abertoInicial={edicao.reabrir}>
      <div className="overflow-x-auto">
        <table aria-label="Últimos lançamentos" className="w-full text-sm">
          <thead>
            <tr>
              {["Data", "Descrição", "Categoria", "Tipo", "Valor", "Conta", "Origem", "Ações"].map((r) => (
                <th key={r} scope="col" className={`px-2 py-1 ${r === "Valor" ? "text-right" : "text-left"} font-semibold`}>{r}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {lancamentos.linhas.map((l) => (
              <Fragment key={l.id}>
              <tr data-testid={`linha-${l.id}`} className="border-t" style={{ borderColor: "var(--borda)" }}>
                <td className="px-2 py-1">{l.data ? dataCurta(l.data) : "N/D"}</td>
                <td className="px-2 py-1" title={l.descricao}>{l.descricao.slice(0, TAMANHO_DESCRICAO)}</td>
                <td className="px-2 py-1">{l.categoria}</td>
                <td className="px-2 py-1">{l.tipo}</td>
                <td className="whitespace-nowrap px-2 py-1 text-right font-semibold" style={{ color: corLancamento(l.tom) }}>{valorLancamento(l)}</td>
                <td className="px-2 py-1">{l.conta}</td>
                <td className="px-2 py-1">{l.origem}</td>
                <td className="px-2 py-1">
                  {l.editavel ? (
                  <button type="button" className="text-xs underline" aria-expanded={editando === String(l.id)}
                          aria-label={`Editar o lançamento de ${l.data ? dataCurta(l.data) : "data N/D"}: ${l.descricao || "sem descrição"}`}
                          onClick={() => setEditando(editando === String(l.id) ? null : String(l.id))}>
                    {editando === String(l.id) ? "Fechar" : "Editar"}
                  </button>
                  ) : (
                    <span className="text-xs" style={mudo} title="Veio do banco ou do extrato: a próxima sincronização grava de novo.">—</span>
                  )}
                </td>
              </tr>
              {editando === String(l.id) && l.editavel && (
                <tr>
                  <td colSpan={8} className="px-2 py-3">
                    <EditarLancamento l={l} ano={edicao.ano} mes={edicao.mes} aoGravar={edicao.aoGravar} aoFechar={() => setEditando(null)} />
                  </td>
                </tr>
              )}
              </Fragment>
            ))}
          </tbody>
        </table>
      </div>
      {lancamentos.total > lancamentos.limite && (
        <p className="mt-2 text-xs" style={mudo}>Exibindo {lancamentos.limite} de {lancamentos.total} lançamentos.</p>
      )}
    </Recolhivel>
  )
}

export function Dashboard({ ano, mes }: { ano: number; mes: number }) {
  // Cada gravação relê o painel (renda, saldo e histórico mudam com o lançamento editado).
  const [gravacoes, setGravacoes] = useState(0)
  const [gravado, setGravado] = useState<string | null>(null)
  const aoGravar = useCallback((mensagem: string) => {
    setGravado(mensagem)
    setGravacoes((n) => n + 1)
  }, [])
  return (
    <CarregaDados chave={`${ano}-${mes}#${gravacoes}`} buscar={() => buscarDashboard(ano, mes)}>
      {(d) => {
        const k = d.kpis
        return (
          <>
            <p className="mb-3 flex flex-wrap items-center gap-2 text-sm">
              <SeloFonte rotulo={d.meta.fonte_rotulo} tom={d.meta.fonte_tom} />
            </p>
            {d.meta.aviso_periodo && (
              <p className="mb-3 rounded-md border border-l-4 p-3 text-sm"
                 style={{ borderColor: "var(--borda)", borderLeftColor: "var(--cor-alerta)", background: "var(--cartao)" }}>
                {d.meta.aviso_periodo}
              </p>
            )}
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <KpiCard id="renda" titulo="Renda" valor={moeda(k.renda.valor)} detalhe={k.renda.descricao} tom="positivo" />
              <KpiCard id="despesas" titulo="Despesas" valor={moeda(k.despesas.valor)} detalhe={k.despesas.descricao} tom="negativo" />
              <KpiCard id="saldo" titulo="Saldo do mês" valor={moeda(k.saldo.valor)} detalhe={k.saldo.descricao} tom={k.saldo.tom} />
              <KpiCard id="comprometido" titulo="Renda comprometida" valor={percentualDeFracao(k.comprometido.valor == null ? null : k.comprometido.valor / 100, 2)}
                       detalhe={k.comprometido.descricao} tom={k.comprometido.tom} />
            </div>
            <Secao titulo="Despesas por categoria">
              <Cartao><Categorias categorias={d.categorias} /></Cartao>
            </Secao>
            <Secao titulo="Últimos 12 meses">
              <Cartao><Historico historico={d.historico_12m} /></Cartao>
            </Secao>
            <Secao titulo="Últimos lançamentos" subtitulo="Abra a lista para ver e editar os lançamentos mais recentes.">
              {gravado && <p role="status" className="mb-3 text-sm" style={{ color: "var(--cor-positivo)" }}>{gravado}</p>}
              <Cartao><Lancamentos lancamentos={d.lancamentos} edicao={{ ano, mes, aoGravar, reabrir: gravacoes > 0 }} /></Cartao>
            </Secao>
            <Avisos avisos={d.avisos} />
          </>
        )
      }}
    </CarregaDados>
  )
}
