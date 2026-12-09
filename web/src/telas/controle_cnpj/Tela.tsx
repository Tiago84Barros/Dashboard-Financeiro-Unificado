import { Abas } from "@/kit/Abas"
import { CarregaDados } from "@/kit/CarregaDados"
import { Avisos } from "@/kit/Avisos"
import { buscarBase } from "./api"
import { Balanco } from "./Balanco"
import { Dre } from "./Dre"
import { Impostos } from "./Impostos"
import { Lancamentos } from "./Lancamentos"
import { Previstos } from "./Previstos"
import { VisaoGeral } from "./VisaoGeral"

const AVISO_LEITURA =
  "Somente leitura. Para lançar, classificar ou dar baixa, use o app Streamlit (a escrita vem na etapa seguinte do projeto)."

export function TelaControleCnpj() {
  return (
    <CarregaDados buscar={buscarBase}>
      {(base) => (
        <>
          <header className="mb-4">
            <h2 className="text-xl font-semibold">Controle CNPJ</h2>
            <p className="text-sm" style={{ color: "var(--texto-suave)" }}>
              <span>{base.empresa?.razao_social ?? "Financeiro da empresa"}</span>
              {base.empresa?.cnpj_formatado && <span> · CNPJ {base.empresa.cnpj_formatado}</span>}
            </p>
            <p className="mt-1 text-xs" style={{ color: "var(--texto-suave)" }}>{AVISO_LEITURA}</p>
          </header>
          {base.n_lancamentos === 0 && (
            <p className="mb-4" style={{ color: "var(--texto-suave)" }}>
              {base.mensagem_sem_lancamentos ?? "Nenhum lançamento da empresa ainda."}
            </p>
          )}
          <Abas rotulo="Controle CNPJ" abas={[
            { id: "visao-geral", rotulo: "📊 Visão geral", conteudo: <VisaoGeral /> },
            { id: "lancamentos", rotulo: "🧾 Lançamentos", conteudo: <Lancamentos periodos={base.periodos} /> },
            { id: "previstos", rotulo: "📅 A pagar e receber", conteudo: <Previstos /> },
            { id: "dre", rotulo: "📈 DRE", conteudo: <Dre periodos={base.periodos} /> },
            { id: "balanco", rotulo: "⚖️ Balanço", conteudo: <Balanco /> },
            { id: "impostos", rotulo: "🧮 Impostos", conteudo: <Impostos periodos={base.periodos} /> },
          ]} />
          <Avisos avisos={base.avisos} />
        </>
      )}
    </CarregaDados>
  )
}
