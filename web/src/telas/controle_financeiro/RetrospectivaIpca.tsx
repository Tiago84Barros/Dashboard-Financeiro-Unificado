import { Avisos } from "@/kit/Avisos"
import { CarregaDados } from "@/kit/CarregaDados"
import { GraficoLinha } from "@/kit/GraficoLinha"
import { KpiCard } from "@/kit/KpiCard"
import { Secao } from "@/kit/Secao"
import { Tabela } from "@/kit/Tabela"
import { mesAno, percentualDeFracao, pontosPercentuais } from "@/lib/format"
import { buscarRetrospectivaIpca } from "./api"
import type { RetrospectivaIpca as Dados } from "./tipos"

const mudo = { color: "var(--texto-suave)" } as const

function Corpo({ d }: { d: Dados }) {
  if (d.estado !== "ok" || !d.janela) {
    return <p role="status" className="mt-2 text-sm" style={mudo}>{d.mensagem}</p>
  }
  const grupos = d.grupos ?? []
  const dados = (d.serie ?? []).map((p) => ({ mes: mesAno(p.competencia), pessoal: p.pessoal, oficial: p.oficial }))
  const tom = (d.diferenca ?? 0) > 0 ? "alerta" : "positivo"
  return (
    <>
      <div role="group" aria-label="Indicadores dos últimos 12 meses" className="mt-4 grid gap-4 sm:grid-cols-3">
        <KpiCard id="retro-pessoal" titulo="Sua inflação (12 meses)" valor={percentualDeFracao(d.pessoal, 2)}
                 detalhe="Pelos seus gastos reais" tom="info" />
        <KpiCard id="retro-oficial" titulo="IPCA oficial (12 meses)" valor={percentualDeFracao(d.oficial, 2)}
                 detalhe="Mesmos meses" tom="info" />
        <KpiCard id="retro-diferenca" titulo="Diferença" valor={pontosPercentuais(d.diferenca)}
                 detalhe="Sua inflação menos a oficial" tom={d.diferenca == null ? "info" : tom} />
      </div>
      <p className="mt-2 text-xs" style={mudo}>
        Preços de {mesAno(d.janela.inicio)} a {mesAno(d.janela.fim)}.
        {d.janela_gastos && <> Pesos pelos gastos de {mesAno(d.janela_gastos.inicio)} a {mesAno(d.janela_gastos.fim)}.</>}
      </p>
      <Secao titulo="Por grupo" subtitulo="Quanto cada grupo pesa nos seus gastos e quanto ele subiu no período.">
        <Tabela rotulo="Peso e alta de cada grupo do IPCA" linhas={grupos} idLinha={(g) => g.nome}
                ordemInicial={{ chave: "peso", sentido: "desc" }}
                colunas={[
                  { chave: "nome", rotulo: "Grupo", valor: (g) => g.nome },
                  { chave: "peso", rotulo: "Seu peso", alinhar: "dir", valor: (g) => g.peso, formatar: (v) => percentualDeFracao(v as number, 1) },
                  { chave: "variacao", rotulo: "Alta em 12 meses", alinhar: "dir", valor: (g) => g.variacao, formatar: (v) => percentualDeFracao(v as number | null, 2) },
                ]} />
      </Secao>
      <Secao titulo="Acumulado mês a mês" subtitulo="Sua inflação contra o IPCA oficial.">
        <GraficoLinha rotulo="Acumulado em 12 meses: sua inflação e o IPCA oficial" dados={dados} categoria="mes"
                      series={[{ chave: "pessoal", nome: "Sua inflação" }, { chave: "oficial", nome: "IPCA oficial" }]}
                      formatar={(v) => percentualDeFracao(v, 2)} formatarEixo={(v) => percentualDeFracao(v, 1)} />
      </Secao>
      <Avisos avisos={[d.aviso]} />
    </>
  )
}

/** Inflação pessoal olhando para trás: os gastos reais dos últimos 12 meses contra o IPCA oficial. */
export function RetrospectivaIpca() {
  return (
    <section aria-labelledby="retro-ipca" className="mt-8">
      <h3 id="retro-ipca" className="text-base font-semibold">Seus últimos 12 meses, pelos gastos reais</h3>
      <CarregaDados discreto buscar={buscarRetrospectivaIpca}>{(d) => <Corpo d={d} />}</CarregaDados>
    </section>
  )
}
