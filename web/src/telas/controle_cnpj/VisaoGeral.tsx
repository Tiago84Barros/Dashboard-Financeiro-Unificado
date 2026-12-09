import { Avisos } from "@/kit/Avisos"
import { CarregaDados } from "@/kit/CarregaDados"
import { Cartao } from "@/kit/Cartao"
import { GraficoBarras } from "@/kit/GraficoBarras"
import { GraficoLinha } from "@/kit/GraficoLinha"
import { KpiCard } from "@/kit/KpiCard"
import { moeda, percentualDeFracao } from "@/lib/format"
import { corDoTom } from "@/lib/tons"
import { buscarVisaoGeral } from "./api"

export function VisaoGeral() {
  return (
    <CarregaDados buscar={buscarVisaoGeral}>
      {(d) => {
        const k = d.kpis
        const serie = d.serie.map((s) => ({ ...s }))
        return (
          <>
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <KpiCard id="receita" titulo="Receita bruta no ano" valor={moeda(k.receita_bruta_ano)} detalhe={d.periodo_rotulo} tom="info" />
              <KpiCard id="resultado" titulo="Resultado no ano" valor={moeda(k.resultado_ano)} tom={d.kpis_tom.resultado_ano ?? "info"}
                       detalhe={k.margem !== null ? `margem ${percentualDeFracao(k.margem, 0)}` : "sem receita"} />
              <KpiCard id="saldo" titulo="Saldo em conta" valor={moeda(k.saldo)} tom="info"
                       detalhe={k.saldo !== null ? "calculado hoje" : "importe um extrato com saldo"} />
              <KpiCard id="sem-categoria" titulo="Sem categoria no ano" valor={String(k.sem_categoria_n)} tom={d.kpis_tom.sem_categoria ?? "info"}
                       detalhe={k.sem_categoria_n ? moeda(k.sem_categoria_total) : "tudo classificado"} />
            </div>
            {d.conferencia && (
              <p data-testid="conferencia" data-tom={d.conferencia.tom} className="mt-4 rounded-md border border-l-4 p-3 text-sm"
                 style={{ borderColor: "var(--borda)", borderLeftColor: corDoTom(d.conferencia.tom), background: "var(--cartao)" }}>
                {d.conferencia.texto}
              </p>
            )}
            {d.nota_sem_categoria && (
              <p className="mt-2 text-xs" style={{ color: "var(--texto-suave)" }}>{d.nota_sem_categoria}</p>
            )}
            <div className="mt-4 grid gap-4 md:grid-cols-2">
              <Cartao titulo="Entradas e saídas por mês">
                <GraficoBarras rotulo="Entradas e saídas por mês" dados={serie} categoria="rotulo"
                               series={[{ chave: "entradas", nome: "Entradas", cor: "var(--cor-positivo)" },
                                        { chave: "saidas", nome: "Saídas", cor: "var(--cor-negativo)" }]} />
              </Cartao>
              <Cartao titulo="Resultado (DRE) por mês">
                <GraficoLinha rotulo="Resultado por mês" dados={serie} categoria="rotulo"
                              series={[{ chave: "resultado", nome: "Resultado (DRE)", cor: "var(--cor-info)" }]} />
              </Cartao>
            </div>
            <Avisos avisos={d.avisos} />
          </>
        )
      }}
    </CarregaDados>
  )
}
