import { Abas } from "@/kit/Abas"
import { Avisos } from "@/kit/Avisos"
import { CarregaDados } from "@/kit/CarregaDados"
import { SeloFonte } from "@/kit/SeloFonte"
import { dataCompleta } from "@/lib/format"
import { Analise } from "./Analise"
import { buscarBase } from "./api"
import { Dashboard } from "./Dashboard"
import { Historico } from "./Historico"
import { ImpostoRenda } from "./ImpostoRenda"
import { Inteligencia } from "./Inteligencia"
import type { AbaInvest, BaseInvest } from "./tipos"

const AVISO_LEITURA = "Para importar arquivos de investimentos, use ⚙️ Configurações → Atualização de dados."

function conteudoAba(aba: AbaInvest) {
  if (aba.disponivel && aba.id === "dashboard") return <Dashboard />
  if (aba.disponivel && aba.id === "historico") return <Historico />
  if (aba.disponivel && aba.id === "analise") return <Analise aba={aba} />
  if (aba.disponivel && aba.id === "imposto_renda") return <ImpostoRenda />
  if (aba.disponivel && aba.id === "inteligencia") return <Inteligencia />
  return <p style={{ color: "var(--texto-suave)" }}>Esta aba ainda está no modo legado (Streamlit).</p>
}

function Corpo({ base }: { base: BaseInvest }) {
  const { meta } = base
  const referencia = meta.referencia ? dataCompleta(meta.referencia) : "Não informada"
  return (
    <>
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <span className="text-xs" style={{ color: "var(--texto-suave)" }}>
          Referência: {referencia} · Cotações: {meta.cotacoes} · Fonte: {meta.fonte_rotulo}
        </span>
        {base.selos.map((s) => <SeloFonte key={s.rotulo} rotulo={s.rotulo} tom={s.tom ?? undefined} />)}
      </div>
      <Abas rotulo="Investimentos" abas={base.abas.map((a) => ({ id: a.id, rotulo: a.rotulo, conteudo: conteudoAba(a) }))} />
      <Avisos avisos={base.avisos} />
    </>
  )
}

export function TelaInvestimentos() {
  return (
    <>
      <header className="mb-3">
        <h2 className="text-xl font-semibold">📈 Investimentos</h2>
        <p className="mt-1 text-sm" style={{ color: "var(--texto-suave)" }}>
          Carteira consolidada, proventos, risco e evolução patrimonial.
        </p>
        <p className="mt-1 text-xs" style={{ color: "var(--texto-suave)" }}>{AVISO_LEITURA}</p>
      </header>
      <CarregaDados buscar={buscarBase}>{(base) => <Corpo base={base} />}</CarregaDados>
    </>
  )
}
