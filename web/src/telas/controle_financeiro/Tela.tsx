import { useState } from "react"
import { Abas } from "@/kit/Abas"
import { Avisos } from "@/kit/Avisos"
import { CarregaDados } from "@/kit/CarregaDados"
import { FiltroSelecao, useFiltroUrl } from "@/kit/Filtros"
import { buscarBase } from "./api"
import { Analises } from "./Analises"
import { Cartao } from "./Cartao"
import { CasaFinanciada } from "./casa/CasaFinanciada"
import { Dashboard } from "./Dashboard"
import { IpcaPessoalV2 } from "./IpcaPessoalV2"
import { NovoLancamento } from "./NovoLancamento"
import { Tabelas } from "./Tabelas"
import type { Base, Secao } from "./tipos"

const AVISO_ESCRITA =
  "Lançamentos manuais: crie no botão abaixo e edite na aba Tabelas, onde também se revisam os extratos importados. A fatura do cartão se categoriza e edita na aba Cartão de Crédito."

/** Mês na URL: "AAAA-MM". */
const valorMes = (ano: number, mes: number): string => `${ano}-${String(mes).padStart(2, "0")}`

function lerMes(valor: string): { ano: number; mes: number } {
  const [ano, mes] = valor.split("-").map(Number)
  return { ano, mes }
}

/** `versao` muda a cada lançamento novo: Dashboard, Análises e Casa remontam (relendo), Tabelas relê sem perder os filtros. */
function conteudoSecao(secao: Secao, ano: number, mes: number, versao: number) {
  if (secao.disponivel && secao.id === "dashboard") return <Dashboard key={versao} ano={ano} mes={mes} />
  if (secao.disponivel && secao.id === "analises") return <Analises key={versao} ano={ano} mes={mes} />
  if (secao.disponivel && secao.id === "tabelas") return <Tabelas ano={ano} mes={mes} versao={versao} />
  if (secao.disponivel && secao.id === "cartao_credito") return <Cartao ano={ano} mes={mes} />
  if (secao.disponivel && secao.id === "ipca_pessoal_v2") return <IpcaPessoalV2 />
  if (secao.disponivel && secao.id === "casa_financiada") return <CasaFinanciada key={versao} />
  return <p style={{ color: "var(--texto-suave)" }}>Esta seção não está disponível nesta versão.</p>
}

function Corpo({ base }: { base: Base }) {
  const opcoes = base.opcoes_mes.map((o) => ({ valor: valorMes(o.ano, o.mes), rotulo: o.rotulo }))
  const valores = opcoes.map((o) => o.valor)
  const padrao = valorMes(base.mes_padrao.ano, base.mes_padrao.mes)
  const padraoValido = valores.includes(padrao) ? padrao : (valores[0] ?? padrao)
  const [valor] = useFiltroUrl("mes", padraoValido, valores)
  const { ano, mes } = lerMes(valor)
  const [versao, setVersao] = useState(0)

  return (
    <>
      <div className="mb-4">
        <FiltroSelecao nome="mes" rotulo="Mês" opcoes={opcoes} padrao={padraoValido} />
      </div>
      <NovoLancamento ano={ano} mes={mes} aoGravar={() => setVersao((v) => v + 1)} />
      <Abas rotulo="Controle Financeiro" abas={base.secoes.map((s) => ({
        id: s.id,
        rotulo: s.rotulo,
        conteudo: conteudoSecao(s, ano, mes, versao),
      }))} />
      <Avisos avisos={base.avisos} />
    </>
  )
}

export function TelaControleFinanceiro() {
  return (
    <>
      <header className="mb-4">
        <h2 className="text-2xl font-semibold">Controle Financeiro</h2>
        <p className="mt-1 text-xs" style={{ color: "var(--texto-suave)" }}>{AVISO_ESCRITA}</p>
      </header>
      <CarregaDados buscar={buscarBase}>{(base) => <Corpo base={base} />}</CarregaDados>
    </>
  )
}
