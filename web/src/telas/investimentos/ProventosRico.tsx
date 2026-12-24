import { CarregaDados } from "@/kit/CarregaDados"
import { GraficoBarras } from "@/kit/GraficoBarras"
import { KpiCard } from "@/kit/KpiCard"
import { Secao } from "@/kit/Secao"
import { Tabela, type Coluna } from "@/kit/Tabela"
import { dataCompleta, moeda } from "@/lib/format"
import { buscarProventosRico } from "./api"
import type { LinhaProventoRico, ProventosRicoPayload } from "./tipos"

const suave = { color: "var(--texto-suave)" }

const COLUNAS: Coluna<LinhaProventoRico>[] = [
  { chave: "data", rotulo: "Data", valor: (l) => l.data, formatar: (v) => dataCompleta(v as string) },
  { chave: "ticker", rotulo: "Ativo", valor: (l) => l.ticker },
  { chave: "tipo", rotulo: "Tipo", valor: (l) => l.tipo },
  { chave: "quantidade", rotulo: "Quantidade", valor: (l) => l.quantidade, alinhar: "dir",
    formatar: (v) => (v === null ? "—" : (v as number).toLocaleString("pt-BR")) },
  { chave: "total", rotulo: "Valor", valor: (l) => l.total, alinhar: "dir", formatar: (v) => moeda(v as number) },
  { chave: "situacao", rotulo: "Situação", valor: (l) => l.situacao,
    ajuda: "Se o app já tinha o pagamento por outra fonte ou se ele entrou pela Rico." },
]

function Conteudo({ d }: { d: ProventosRicoPayload }) {
  const r = d.resumo
  if (!r) return <Secao titulo="🏦 Proventos Rico" subtitulo={d.subtitulo}><p style={suave}>{d.vazio}</p></Secao>
  return (
    <>
      <Secao titulo="🏦 Proventos Rico" subtitulo={d.subtitulo}>
        <div className="mb-4 grid gap-3 grid-cols-[repeat(auto-fit,minmax(13rem,1fr))]">
          <KpiCard id="rico-total" titulo="Total recebido" valor={moeda(r.total)} detalhe={`Desde ${dataCompleta(r.desde)}`} tom="positivo" />
          <KpiCard id="rico-mes" titulo="Neste mês" valor={moeda(r.total_mes)} detalhe="Créditos do mês atual" tom="texto" />
          <KpiCard id="rico-pagamentos" titulo="Pagamentos" valor={String(r.pagamentos)} detalhe={`${r.incluidos} entraram no app pela Rico`} tom="texto" />
          <KpiCard id="rico-ativos" titulo="Ativos pagadores" valor={String(r.ativos)} detalhe="Com ao menos um crédito" tom="texto" />
        </div>
        <GraficoBarras rotulo="Proventos da Rico por mês" dados={d.mensal.map((m) => ({ ...m }))} categoria="rotulo"
                       series={[{ chave: "total", nome: "Proventos", cor: "var(--cor-alerta)" }]} />
      </Secao>
      <Secao titulo="Pagamentos">
        <Tabela rotulo="Pagamentos da Rico" colunas={COLUNAS} linhas={d.linhas} idLinha={(l) => l.id} alturaMax={520} />
        {r.atualizado_em && <p className="mt-2 text-xs" style={suave}>Última leitura na Rico: {dataCompleta(r.atualizado_em)}.</p>}
      </Secao>
    </>
  )
}

/** Proventos que a Rico informou pelo Open Finance, já montados pela API. */
export function ProventosRico() {
  return <CarregaDados buscar={buscarProventosRico}>{(d) => <Conteudo d={d} />}</CarregaDados>
}
