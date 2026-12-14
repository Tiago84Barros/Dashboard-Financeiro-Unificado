import { useState } from "react"
import { Avisos } from "@/kit/Avisos"
import { CarregaDados } from "@/kit/CarregaDados"
import { FiltroBusca, FiltroSelecao, useFiltroUrl } from "@/kit/Filtros"
import { Tabela, type Coluna } from "@/kit/Tabela"
import { moeda } from "@/lib/format"
import { buscarLancamentos } from "./api"
import type { AoGravar } from "./gravacao"
import { GravacoesLancamentos } from "./GravacoesLancamentos"
import type { Lancamento, Lancamentos as Dados, Periodo } from "./tipos"
import { celulaData, celulaMoeda, lerPeriodo, opcoesPeriodos } from "./util"

const colunas: Coluna<Lancamento>[] = [
  { chave: "data", rotulo: "Data", valor: (l) => l.data, formatar: celulaData },
  { chave: "descricao", rotulo: "Descrição", valor: (l) => l.descricao },
  { chave: "categoria", rotulo: "Categoria", valor: (l) => l.categoria_rotulo },
  { chave: "valor", rotulo: "Valor", valor: (l) => l.valor, formatar: celulaMoeda },
  { chave: "situacao", rotulo: "Situação", valor: (l) => l.situacao },
  { chave: "origem", rotulo: "Origem", valor: (l) => l.origem },
]

export function Lancamentos({ periodos, aoGravar }: { periodos: Periodo[]; aoGravar: AoGravar }) {
  const opcoes = [{ valor: "todos", rotulo: "Todos os meses" }, ...opcoesPeriodos(periodos)]
  const padrao = opcoes[1]?.valor ?? "todos"
  const [mes] = useFiltroUrl("mes", padrao, opcoes.map((o) => o.valor))
  const [cat, gravarCat] = useFiltroUrl("cat", "")
  const [busca] = useFiltroUrl("busca", "")
  // Os filtros ficam fora do CarregaDados (ele some durante a busca e o campo perderia o foco);
  // as opções de categoria vêm da própria resposta e ficam guardadas aqui.
  const [categorias, setCategorias] = useState<Dados["categorias_opcoes"]>([])

  const selecionadas = cat ? cat.split(",") : []
  const alternar = (codigo: string) => {
    const novo = selecionadas.includes(codigo) ? selecionadas.filter((c) => c !== codigo) : [...selecionadas, codigo]
    const ordem = categorias.map((c) => c.codigo)
    gravarCat(ordem.length ? ordem.filter((c) => novo.includes(c)).join(",") : novo.join(","))
  }

  return (
    <>
      <div className="mb-4 flex flex-wrap items-end gap-4">
        <FiltroSelecao nome="mes" rotulo="Mês" opcoes={opcoes} padrao={padrao} />
        <FiltroBusca nome="busca" rotulo="Buscar na descrição" />
        {categorias.length > 0 && (
          <details className="text-sm">
            <summary className="cursor-pointer text-xs" style={{ color: "var(--texto-suave)" }}>
              Categoria ({selecionadas.length ? `${selecionadas.length} escolhida(s)` : "todas"})
            </summary>
            <div className="mt-1 max-h-60 overflow-y-auto rounded-md border p-2" style={{ borderColor: "var(--borda)", background: "var(--cartao)" }}>
              {categorias.map((c) => (
                <label key={c.codigo} className="flex items-center gap-2 py-0.5">
                  <input type="checkbox" checked={selecionadas.includes(c.codigo)} onChange={() => alternar(c.codigo)} />
                  {c.nome}
                </label>
              ))}
            </div>
          </details>
        )}
      </div>
      <CarregaDados chave={`${mes}|${cat}|${busca}`}
                    buscar={() => buscarLancamentos(mes === "todos" ? null : lerPeriodo(mes), cat, busca)
                      .then((d) => { setCategorias(d.categorias_opcoes); return d })}>
        {(d) => (
          <>
            {d.resumo_filtro && (
              <p data-testid="resumo-filtro" className="mb-2 text-xs" style={{ color: "var(--texto-suave)" }}>
                {d.resumo_filtro.mostrados} de {d.resumo_filtro.total} lançamento(s) · entradas {moeda(d.resumo_filtro.entradas)} · saídas {moeda(d.resumo_filtro.saidas)}
              </p>
            )}
            {d.pendentes_n > 0 && (
              <p className="mb-2 text-xs" style={{ color: "var(--texto-suave)" }}>{d.pendentes_n} lançamento(s) sem categoria neste período.</p>
            )}
            {d.linhas.length === 0
              ? <p style={{ color: "var(--texto-suave)" }}>{d.mensagem_vazio ?? "Nenhum lançamento para mostrar."}</p>
              : <Tabela rotulo="Lançamentos" colunas={colunas} linhas={d.linhas} idLinha={(l) => String(l.id)}
                        ordemInicial={{ chave: "data", sentido: "desc" }} />}
            <Avisos avisos={d.avisos} />
            <GravacoesLancamentos d={d} aoGravar={aoGravar} />
          </>
        )}
      </CarregaDados>
    </>
  )
}
