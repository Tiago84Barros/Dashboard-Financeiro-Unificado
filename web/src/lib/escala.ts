export type Escala = [number, string][]
export interface EscalasMapa { claro: Escala; escuro: Escala }

const hex = (n: number) => Math.round(n).toString(16).padStart(2, "0")
const rgb = (cor: string): [number, number, number] => [
  parseInt(cor.slice(1, 3), 16), parseInt(cor.slice(3, 5), 16), parseInt(cor.slice(5, 7), 16),
]

/** Cor `#rrggbb` da escala na posição `pos` (0 a 1), interpolada em RGB entre as duas paradas vizinhas. */
export function corNaEscala(escala: Escala, pos: number): string {
  const p = Math.min(1, Math.max(0, pos))
  const ult = escala.length - 1
  if (p <= escala[0][0]) return escala[0][1]
  if (p >= escala[ult][0]) return escala[ult][1]
  const i = escala.findIndex(([x]) => x >= p)
  const [x0, c0] = escala[i - 1]
  const [x1, c1] = escala[i]
  const t = x1 === x0 ? 0 : (p - x0) / (x1 - x0)
  const a = rgb(c0)
  const b = rgb(c1)
  return `#${[0, 1, 2].map((k) => hex(a[k] + (b[k] - a[k]) * t)).join("")}`
}

export const rgbDe = rgb
