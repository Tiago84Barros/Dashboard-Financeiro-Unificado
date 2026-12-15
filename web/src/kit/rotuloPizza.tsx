import type { PieLabelRenderProps } from "recharts"
import { percentual, valido } from "@/lib/format"

const RAD = Math.PI / 180
/** Fatia menor que isto (em %) não cabe o número: ele fica só na legenda ao lado. */
export const MENOR_FATIA_COM_ROTULO = 4

/**
 * Rótulo de uma fatia: o percentual escrito dentro dela, no meio do anel.
 * ``chave`` é o campo da linha de dados que já traz o percentual (0 a 100), o
 * mesmo número que a legenda mostra; sem ele, vale a fração que o Recharts
 * calcula. O gráfico só formata: nenhuma conta financeira aqui.
 */
export function rotuloPercentual(chave?: string) {
  return function Rotulo(p: PieLabelRenderProps) {
    const linha = (p as { payload?: Record<string, unknown> }).payload
    const doDado = chave ? linha?.[chave] : undefined
    const pct = typeof doDado === "number" ? doDado : Number(p.percent ?? 0) * 100
    if (!valido(pct) || pct < MENOR_FATIA_COM_ROTULO) return null
    const interno = Number(p.innerRadius ?? 0)
    const externo = Number(p.outerRadius ?? 0)
    const raio = interno > 0 ? (interno + externo) / 2 : externo * 0.62
    const angulo = -Number(p.midAngle ?? 0) * RAD
    return (
      <text x={Number(p.cx) + raio * Math.cos(angulo)} y={Number(p.cy) + raio * Math.sin(angulo)}
            textAnchor="middle" dominantBaseline="central" fill="#fff" fontSize={12} fontWeight={600}
            stroke="rgba(0,0,0,0.45)" strokeWidth={3} paintOrder="stroke" pointerEvents="none"
            className="rotulo-pizza">
        {percentual(pct)}
      </text>
    )
  }
}
