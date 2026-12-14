import { Avisos } from "@/kit/Avisos"
import { CarregaDados } from "@/kit/CarregaDados"
import { FiltroSelecao, useFiltroUrl } from "@/kit/Filtros"
import { KpiCard } from "@/kit/KpiCard"
import { moeda, percentualDeFracao } from "@/lib/format"
import { buscarImpostos } from "./api"
import { DadosEmpresa } from "./DadosEmpresa"
import type { AoGravar } from "./gravacao"
import type { Periodo } from "./tipos"
import { lerPeriodo, opcoesPeriodos } from "./util"

export function Impostos({ periodos, aoGravar }: { periodos: Periodo[]; aoGravar: AoGravar }) {
  const opcoes = opcoesPeriodos(periodos)
  const padrao = opcoes[0]?.valor ?? ""
  const [mes] = useFiltroUrl("imp_mes", padrao, opcoes.map((o) => o.valor))

  return (
    <>
      <div className="mb-4"><DadosEmpresa aoGravar={aoGravar} /></div>
      {opcoes.length > 0 && (
        <div className="mb-4">
          <FiltroSelecao nome="imp_mes" rotulo="Mês" opcoes={opcoes} padrao={padrao} />
        </div>
      )}
      <CarregaDados chave={mes} buscar={() => buscarImpostos(lerPeriodo(mes))}>
        {(d) => {
          const k = d.kpis
          return (
            <>
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                <KpiCard id="receita-mes" titulo="Receita do mês" valor={moeda(k.receita_mes)} detalhe={d.periodo_rotulo} tom="info" />
                <KpiCard id="rbt12" titulo="RBT12" valor={moeda(k.rbt12)} tom="info"
                         detalhe={k.rbt12_detalhe} />
                <KpiCard id="aliquota" titulo="Alíquota efetiva" valor={percentualDeFracao(k.aliquota_efetiva, 2)} tom="info"
                         detalhe={k.faixa !== null ? `Anexo ${k.anexo_aplicado}, faixa ${k.faixa}` : "fora do Simples"} />
                <KpiCard id="das" titulo="DAS estimado" valor={moeda(k.das_estimado)} tom="info"
                         detalhe={`vence em ${k.vencimento_rotulo}`} />
              </div>
              {d.aviso_estimativa && (
                <p className="mt-4 rounded-md border p-3 text-sm" style={{ borderColor: "var(--cor-alerta)", color: "var(--cor-alerta)" }}>
                  {d.aviso_estimativa}
                </p>
              )}
              {d.nota_fator_r && <p className="mt-3 text-sm">{d.nota_fator_r}</p>}
              {d.nota_das_pago && <p className="mt-2 text-sm">{d.nota_das_pago}</p>}
              <p className="mt-3 text-xs" style={{ color: "var(--texto-suave)" }}>{d.nota_estimativa}</p>
              <Avisos avisos={d.avisos} />
            </>
          )
        }}
      </CarregaDados>
    </>
  )
}
