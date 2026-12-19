import { Abas } from "@/kit/Abas"
import { Avisos } from "@/kit/Avisos"
import { CarregaDados } from "@/kit/CarregaDados"
import { Analise } from "./Analise"
import { buscarBase } from "./api"
import { Dashboard } from "./Dashboard"
import { Historico } from "./Historico"
import { ImpostoRenda } from "./ImpostoRenda"
import { Inteligencia } from "./Inteligencia"
import type { AbaInvest, BaseInvest } from "./tipos"

function conteudoAba(aba: AbaInvest) {
  if (aba.disponivel && aba.id === "dashboard") return <Dashboard />
  if (aba.disponivel && aba.id === "historico") return <Historico />
  if (aba.disponivel && aba.id === "analise") return <Analise aba={aba} />
  if (aba.disponivel && aba.id === "imposto_renda") return <ImpostoRenda />
  if (aba.disponivel && aba.id === "inteligencia") return <Inteligencia />
  return <p style={{ color: "var(--texto-suave)" }}>Esta aba ainda está no modo legado (Streamlit).</p>
}

function Corpo({ base }: { base: BaseInvest }) {
  return (
    <>
      <Abas rotulo="Investimentos" abas={base.abas.map((a) => ({ id: a.id, rotulo: a.rotulo, conteudo: conteudoAba(a) }))} />
      <Avisos avisos={base.avisos} />
    </>
  )
}

export function TelaInvestimentos() {
  return (
    <>
      <header className="mb-3">
        <h2 className="text-2xl font-semibold">📈 Investimentos</h2>
      </header>
      <CarregaDados buscar={buscarBase}>{(base) => <Corpo base={base} />}</CarregaDados>
    </>
  )
}
