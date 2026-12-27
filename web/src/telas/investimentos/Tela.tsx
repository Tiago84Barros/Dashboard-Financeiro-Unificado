import { useDados } from "@/hooks/useDados"
import { Abas } from "@/kit/Abas"
import { Avisos } from "@/kit/Avisos"
import { Carregando, FalhaAoCarregar } from "@/kit/CarregaDados"
import { SeloFonte } from "@/kit/SeloFonte"
import { dataCompleta } from "@/lib/format"
import { Analise } from "./Analise"
import { buscarBase } from "./api"
import { Dashboard } from "./Dashboard"
import { Historico } from "./Historico"
import { ImoveisDividas } from "./imoveis/ImoveisDividas"
import { ImpostoRenda } from "./ImpostoRenda"
import { Inteligencia } from "./Inteligencia"
import { ProventosRico } from "./ProventosRico"
import type { AbaInvest, BaseInvest } from "./tipos"

function conteudoAba(aba: AbaInvest) {
  if (aba.disponivel && aba.id === "dashboard") return <Dashboard />
  if (aba.disponivel && aba.id === "historico") return <Historico />
  if (aba.disponivel && aba.id === "proventos_rico") return <ProventosRico />
  if (aba.disponivel && aba.id === "analise") return <Analise aba={aba} />
  if (aba.disponivel && aba.id === "imposto_renda") return <ImpostoRenda />
  if (aba.disponivel && aba.id === "imoveis_dividas") return <ImoveisDividas />
  if (aba.disponivel && aba.id === "inteligencia") return <Inteligencia />
  return <p style={{ color: "var(--texto-suave)" }}>Esta aba não está disponível nesta versão.</p>
}

/** Origem e frescor do dado: fora do cabeçalho, mas sempre à vista no rodapé. */
function FonteDados({ base }: { base: BaseInvest }) {
  const { meta } = base
  const referencia = meta.referencia ? dataCompleta(meta.referencia) : "Não informada"
  return (
    <details data-testid="fonte-dados" className="mt-3 rounded-lg border text-xs" style={{ borderColor: "var(--borda)" }}>
      <summary className="cursor-pointer px-3 py-2" style={{ color: "var(--texto-suave)" }}>
        ℹ️ Fonte dos dados: {meta.fonte_rotulo}
      </summary>
      <div className="flex flex-wrap items-center gap-2 px-3 pb-3">
        <span style={{ color: "var(--texto-suave)" }}>Referência: {referencia} · Cotações: {meta.cotacoes}</span>
        {base.selos.map((s) => <SeloFonte key={s.rotulo} rotulo={s.rotulo} tom={s.tom ?? undefined} />)}
      </div>
    </details>
  )
}

function Corpo({ base }: { base: BaseInvest }) {
  return (
    <>
      <Abas rotulo="Investimentos" abas={base.abas.map((a) => ({ id: a.id, rotulo: a.rotulo, conteudo: conteudoAba(a) }))} />
      <Avisos avisos={base.avisos} />
      <FonteDados base={base} />
    </>
  )
}

/** Carteira fora do ar: os imóveis têm rota própria e continuam acessíveis. */
function SemCarteira({ mensagem, recarregar }: { mensagem: string; recarregar: () => void }) {
  return (
    <Abas rotulo="Investimentos" abas={[
      { id: "dashboard", rotulo: "📊 Dashboard", conteudo: <FalhaAoCarregar mensagem={mensagem} recarregar={recarregar} /> },
      { id: "imoveis_dividas", rotulo: "🏠 Imóveis e dívidas", conteudo: <ImoveisDividas /> },
    ]} />
  )
}

export function TelaInvestimentos() {
  const { estado, recarregar } = useDados(buscarBase)
  return (
    <>
      <header className="mb-3">
        <h2 className="text-2xl font-semibold">📈 Investimentos</h2>
      </header>
      {estado.tipo === "carregando" && <Carregando />}
      {estado.tipo === "erro" && <SemCarteira mensagem={estado.mensagem} recarregar={recarregar} />}
      {estado.tipo === "ok" && <Corpo base={estado.dados} />}
    </>
  )
}
