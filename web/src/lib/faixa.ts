/** Número de um texto (da URL) dentro de [min, max]; vazio, texto ou fora da faixa dão null. */
export function numeroNaFaixa(bruto: string, min: number, max: number): number | null {
  const n = bruto.trim() === "" ? NaN : Number(bruto)
  return Number.isFinite(n) && n >= min && n <= max ? n : null
}
