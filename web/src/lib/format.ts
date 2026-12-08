const BRL = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" })
const BRL_INT = new Intl.NumberFormat("pt-BR", {
  style: "currency", currency: "BRL", maximumFractionDigits: 0,
})
const BRL_COMPACTO = new Intl.NumberFormat("pt-BR", {
  style: "currency", currency: "BRL", notation: "compact", maximumFractionDigits: 1,
})
const PCT = new Intl.NumberFormat("pt-BR", { minimumFractionDigits: 1, maximumFractionDigits: 1 })

export function moeda(v: number | null | undefined): string {
  return v === null || v === undefined ? "N/D" : BRL.format(v)
}

export function moedaCompacta(v: number): string {
  return Math.abs(v) >= 1000 ? BRL_COMPACTO.format(v) : BRL_INT.format(v)
}

export function percentual(v: number, sinal = false): string {
  const texto = `${PCT.format(v)}%`
  return sinal && v > 0 ? `+${texto}` : texto
}

export function dataCurta(iso: string): string {
  const [, mes, dia] = iso.split("-")
  return `${dia}/${mes}`
}
