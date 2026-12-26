import { buscarDashboard } from "@/lib/api"
import { Avisos } from "@/kit/Avisos"
import { CarregaDados } from "@/kit/CarregaDados"
import { Cartao } from "@/kit/Cartao"
import { Secao } from "@/kit/Secao"
import { Cabecalho } from "./Cabecalho"
import { GraficoAnoAno } from "./GraficoAnoAno"
import { GraficoCategorias } from "./GraficoCategorias"
import { GraficoHistorico } from "./GraficoHistorico"
import { ImoveisDividas } from "./imoveis/ImoveisDividas"
import { KpiGrid } from "./KpiGrid"
import { RaioX } from "./RaioX"

export function TelaDashboardGeral() {
  return (
    <CarregaDados buscar={buscarDashboard}>
      {(dados) => (
        <>
          <Cabecalho meta={dados.meta} />
          <Avisos avisos={dados.alertas_open_finance} />
          <KpiGrid kpis={dados.kpis} meta={dados.meta} />
          {dados.leitura_mes && (
            <p className="mt-4 rounded-md border p-3 text-sm" style={{ borderColor: "var(--borda)", background: "var(--cartao)" }}>
              <strong>Leitura do mês.</strong> {dados.leitura_mes} Os valores acima são fatos do período.
            </p>
          )}
          {dados.meta.tem_caixa && (
            <Secao titulo="Evolução financeira"
                   subtitulo="Receitas, despesas e investimentos dos últimos 6 meses, as categorias que mais pesam no ano e o comparativo ano a ano.">
              <Cartao><GraficoHistorico dados={dados.historico_6m} /></Cartao>
              <div className="mt-4 grid gap-4 md:grid-cols-2">
                <Cartao titulo={`Despesas por categoria (${dados.categorias_ano.ano})`}>
                  <GraficoCategorias ano={dados.categorias_ano.ano} itens={dados.categorias_ano.itens} />
                </Cartao>
                <Cartao titulo="Comparativo ano a ano"><GraficoAnoAno dados={dados.ano_a_ano} /></Cartao>
              </div>
            </Secao>
          )}
          {dados.meta.tem_carteira && <RaioX dados={dados.raio_x} />}
          <ImoveisDividas />
          <Avisos avisos={dados.avisos.filter(aviso => !aviso.startsWith("Valor Investido sem linha em "))} />
        </>
      )}
    </CarregaDados>
  )
}
