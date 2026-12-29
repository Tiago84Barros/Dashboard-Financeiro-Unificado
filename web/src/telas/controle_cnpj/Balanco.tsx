import { useState } from "react"
import { Avisos } from "@/kit/Avisos"
import { CarregaDados } from "@/kit/CarregaDados"
import { FiltroSelecao, useFiltroUrl } from "@/kit/Filtros"
import { KpiCard } from "@/kit/KpiCard"
import { moeda } from "@/lib/format"
import { buscarBalanco } from "./api"
import { TabelaValores, type LinhaValor } from "./TabelaValores"
import type { Balanco as Dados, ItemBalanco } from "./tipos"

const itens = (prefixo: string, lista: ItemBalanco[]): LinhaValor[] =>
  lista.map((x, i) => ({ chave: `${prefixo}-${i}`, rotulo: x.nome, valor: x.valor, recuo: true }))

/** AAAA-MM-DD que existe no calendário (2026-02-30 não existe). */
function dataValida(texto: string): boolean {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(texto)) return false
  const [a, m, d] = texto.split("-").map(Number)
  const dt = new Date(Date.UTC(a, m - 1, d))
  return dt.getUTCFullYear() === a && dt.getUTCMonth() === m - 1 && dt.getUTCDate() === d
}

export function Balanco() {
  const [data] = useFiltroUrl("data", "")
  // As datas vêm da própria resposta; o seletor fica fora do CarregaDados para não sumir durante a busca.
  const [datas, setDatas] = useState<Dados["datas"]>([])
  // Data da URL que não existe no calendário (a API devolveria 422 e a tela travaria) ou que a API
  // não oferece (link velho) cai em "hoje", que é o padrão da API.
  const efetiva = !dataValida(data) || (datas.length > 0 && !datas.some((x) => x.valor === data)) ? "" : data

  return (
    <>
      {datas.length > 0 && (
        <div className="mb-4">
          <FiltroSelecao nome="data" rotulo="Data do balanço" opcoes={datas} padrao={datas[0].valor} />
        </div>
      )}
      <CarregaDados chave={efetiva} buscar={() => buscarBalanco(efetiva).then((d) => { setDatas(d.datas); return d })}>
        {(d) => {
          const b = d.balanco
          if (b === null) {
            return (
              <>
                {(d.notas.length ? d.notas : ["Sem dados para mostrar agora."]).map((nota, i) => <p key={i} style={{ color: "var(--texto-suave)" }}>{nota}</p>)}
                <Avisos avisos={d.avisos} />
              </>
            )
          }
          return (
            <>
              <div className="grid gap-4 sm:grid-cols-3">
                <KpiCard id="ativo" titulo="Ativo" valor={moeda(b.total_ativo)} detalhe="o que a empresa tem" tom="info" />
                <KpiCard id="passivo" titulo="Passivo" valor={moeda(b.total_passivo)} detalhe="o que a empresa deve" tom="info" />
                <KpiCard id="pl" titulo="Patrimônio líquido" valor={moeda(b.total_pl)} detalhe="ativo − passivo" tom={d.balanco_tom ?? "info"} />
              </div>
              <div className="mt-4 grid gap-4 md:grid-cols-2">
                <TabelaValores rotulo="Ativo" cabecalho={["Ativo", "Valor"]} prefixo="balanco"
                               linhas={[...itens("ativo", b.ativo), { chave: "total-ativo", rotulo: "Total do ativo", valor: b.total_ativo, destaque: true }]} />
                <TabelaValores rotulo="Passivo e patrimônio líquido" cabecalho={["Passivo", "Valor"]} prefixo="balanco"
                               linhas={[
                                 ...itens("passivo", b.passivo),
                                 { chave: "total-passivo", rotulo: "Total do passivo", valor: b.total_passivo, destaque: true },
                                 { chave: "titulo-pl", rotulo: "Patrimônio líquido", titulo: true },
                                 ...itens("pl", b.patrimonio_liquido),
                                 { chave: "total-pl", rotulo: "Total do patrimônio líquido", valor: b.total_pl, destaque: true },
                                 { chave: "passivo-mais-pl", rotulo: "Passivo + patrimônio líquido", valor: b.total_passivo_mais_pl, destaque: true },
                               ]} />
              </div>
              {d.notas.map((nota, i) => <p key={i} className="mt-2 text-xs" style={{ color: "var(--texto-suave)" }}>{nota}</p>)}
              <Avisos avisos={d.avisos} />
            </>
          )
        }}
      </CarregaDados>
    </>
  )
}
