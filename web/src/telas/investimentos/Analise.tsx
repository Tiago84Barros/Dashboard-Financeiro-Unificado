import { Abas } from "@/kit/Abas"
import { AnaliseAlertas } from "./AnaliseAlertas"
import { AnaliseExterior } from "./AnaliseExterior"
import { AnaliseAcoes, AnaliseFiis } from "./AnaliseFundamentos"
import { AnaliseStress } from "./AnaliseStress"
import { AnaliseTesouro } from "./AnaliseTesouro"
import { AnaliseVisaoGeral } from "./AnaliseVisaoGeral"
import type { AbaInvest } from "./tipos"

/** Subabas já migradas para a web; as outras mostram a nota da API. */
function conteudoSubaba(sub: AbaInvest, nota: string) {
  if (sub.disponivel && sub.id === "visao_geral") return <AnaliseVisaoGeral />
  if (sub.disponivel && sub.id === "acoes") return <AnaliseAcoes />
  if (sub.disponivel && sub.id === "fiis") return <AnaliseFiis />
  if (sub.disponivel && sub.id === "tesouro") return <AnaliseTesouro />
  if (sub.disponivel && sub.id === "exterior") return <AnaliseExterior />
  if (sub.disponivel && sub.id === "alertas") return <AnaliseAlertas />
  if (sub.disponivel && sub.id === "stress") return <AnaliseStress />
  return <p style={{ color: "var(--texto-suave)" }}>{nota}</p>
}

/** Aba "🔍 Análise": título e as sete subabas do Streamlit, na mesma ordem (escolha em `?subaba=`). */
export function Analise({ aba }: { aba: AbaInvest }) {
  const nota = aba.nota_subaba ?? ""
  return (
    <>
      <h3 className="text-lg font-semibold">🔍 Análise do Portfólio</h3>
      <div className="mt-2">
        <Abas rotulo="Análise do Portfólio" nome="subaba"
              abas={(aba.subabas ?? []).map((s) => ({ id: s.id, rotulo: s.rotulo, conteudo: conteudoSubaba(s, nota) }))} />
      </div>
    </>
  )
}
