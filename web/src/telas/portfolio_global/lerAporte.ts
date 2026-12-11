/** Campo do plano de aporte: texto digitado → valor aceito; vazio, negativo, texto ou acima do teto viram null (fica o anterior). */
export function lerAporte(texto: string, maximo: number): number | null {
  const limpo = texto.trim().replace(",", ".")
  if (limpo === "") return 0
  const n = Number(limpo)
  return Number.isFinite(n) && n >= 0 && n <= maximo ? n : null
}
