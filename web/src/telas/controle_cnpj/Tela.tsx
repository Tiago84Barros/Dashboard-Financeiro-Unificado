import { Abas } from "@/kit/Abas"
import { CarregaDados } from "@/kit/CarregaDados"
import { Avisos } from "@/kit/Avisos"
import { buscarBase } from "./api"
import { Balanco } from "./Balanco"
import { Dre } from "./Dre"
import { RecadoDaRecarga } from "./GravacaoComum"
import { useRecarga } from "./gravacao"
import { Impostos } from "./Impostos"
import { Lancamentos } from "./Lancamentos"
import { Previstos } from "./Previstos"
import { VisaoGeral } from "./VisaoGeral"

/**
 * Depois de qualquer gravação a tela inteira relê os dados, como o `st.rerun()` da view: cabeçalho,
 * meses e abas. O recado fica fora do CarregaDados, que some durante a releitura.
 */
export function TelaControleCnpj() {
  const { versao, recado, aoGravar } = useRecarga()
  return (
    <>
    <RecadoDaRecarga recado={recado} />
    <CarregaDados chave={String(versao)} buscar={buscarBase}>
      {(base) => (
        <>
          <header className="mb-4">
            <h2 className="text-2xl font-semibold">Controle CNPJ</h2>
            <p className="text-sm" style={{ color: "var(--texto-suave)" }}>
              <span>{base.empresa?.razao_social ?? "Financeiro da empresa"}</span>
              {base.empresa?.cnpj_formatado && <span> · CNPJ {base.empresa.cnpj_formatado}</span>}
            </p>
          </header>
          {base.n_lancamentos === 0 && (
            <p className="mb-4" style={{ color: "var(--texto-suave)" }}>
              {base.mensagem_sem_lancamentos ?? "Nenhum lançamento da empresa ainda."}
            </p>
          )}
          <Abas rotulo="Controle CNPJ" abas={[
            { id: "visao-geral", rotulo: "📊 Visão geral", conteudo: <VisaoGeral /> },
            { id: "lancamentos", rotulo: "🧾 Lançamentos", conteudo: <Lancamentos periodos={base.periodos} aoGravar={aoGravar} /> },
            { id: "previstos", rotulo: "📅 A pagar e receber", conteudo: <Previstos aoGravar={aoGravar} /> },
            { id: "dre", rotulo: "📈 DRE", conteudo: <Dre periodos={base.periodos} /> },
            { id: "balanco", rotulo: "⚖️ Balanço", conteudo: <Balanco /> },
            { id: "impostos", rotulo: "🧮 Impostos", conteudo: <Impostos periodos={base.periodos} aoGravar={aoGravar} /> },
          ]} />
          <Avisos avisos={base.avisos} />
        </>
      )}
    </CarregaDados>
    </>
  )
}
