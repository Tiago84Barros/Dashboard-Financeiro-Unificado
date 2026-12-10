const BRL = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" })
const BRL_INT = new Intl.NumberFormat("pt-BR", {
  style: "currency", currency: "BRL", maximumFractionDigits: 0,
})
const BRL_COMPACTO = new Intl.NumberFormat("pt-BR", {
  style: "currency", currency: "BRL", notation: "compact", maximumFractionDigits: 1,
})
const PCT = new Intl.NumberFormat("pt-BR", { minimumFractionDigits: 1, maximumFractionDigits: 1 })

const DEC1 = new Intl.NumberFormat("pt-BR", { minimumFractionDigits: 1, maximumFractionDigits: 1 })

const ND = "N/D"
export const valido = (v: number | null | undefined): v is number =>
  v !== null && v !== undefined && Number.isFinite(v)

export function moeda(v: number | null | undefined): string {
  return valido(v) ? BRL.format(v) : ND
}

export function moedaCompacta(v: number | null | undefined): string {
  if (!valido(v)) return ND
  return Math.abs(v) >= 1000 ? BRL_COMPACTO.format(v) : BRL_INT.format(v)
}

export function percentual(v: number | null | undefined, sinal = false): string {
  if (!valido(v)) return ND
  const texto = `${PCT.format(v)}%`
  return sinal && v > 0 ? `+${texto}` : texto
}

export function decimal(v: number | null | undefined): string {
  return valido(v) ? DEC1.format(v) : ND
}

export function dataCurta(iso: string): string {
  const [, mes, dia] = iso.split("-")
  return `${dia}/${mes}`
}

/** Fração (0,0603) em percentual pt-BR com `casas` decimais ("6,03%"). */
export function percentualDeFracao(v: number | null | undefined, casas = 1): string {
  if (!valido(v)) return ND
  return `${new Intl.NumberFormat("pt-BR", { minimumFractionDigits: casas, maximumFractionDigits: casas }).format(v * 100)}%`
}

/** Data ISO (AAAA-MM-DD) como DD/MM/AAAA. */
export function dataCompleta(iso: string | null | undefined): string {
  if (!iso) return ND
  const [ano, mes, dia] = iso.split("-")
  return `${dia}/${mes}/${ano}`
}

/** Data ISO (AAAA-MM-DD) como MM/AAAA. */
export function mesAno(iso: string | null | undefined): string {
  if (!iso) return ND
  const [ano, mes] = iso.split("-")
  return `${mes}/${ano}`
}

/** Fração (0,012 = 1,2%) como diferença em pontos percentuais: "+1,20 p.p.". */
export function pontosPercentuais(v: number | null | undefined): string {
  if (!valido(v)) return ND
  return `${new Intl.NumberFormat("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 2, signDisplay: "always" }).format(v * 100)} p.p.`
}
