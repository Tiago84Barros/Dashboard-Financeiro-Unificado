const BRL = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" })
const BRL_INT = new Intl.NumberFormat("pt-BR", {
  style: "currency", currency: "BRL", maximumFractionDigits: 0,
})
const BRL_COMPACTO = new Intl.NumberFormat("pt-BR", {
  style: "currency", currency: "BRL", notation: "compact", maximumFractionDigits: 1,
})
const PCT = new Intl.NumberFormat("pt-BR", { minimumFractionDigits: 1, maximumFractionDigits: 1 })

const DEC1 = new Intl.NumberFormat("pt-BR", { minimumFractionDigits: 1, maximumFractionDigits: 1 })

const AREA = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 2 })

const ND = "N/D"
export const valido = (v: number | null | undefined): v is number =>
  v !== null && v !== undefined && Number.isFinite(v)

export function moeda(v: number | null | undefined): string {
  return valido(v) ? BRL.format(v) : ND
}

/** Reais sem centavos: "R$ 1.234". */
export function moedaInteira(v: number | null | undefined): string {
  return valido(v) ? BRL_INT.format(v) : ND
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

/** Área em metros quadrados: "300 m²". */
export function areaM2(v: number | null | undefined): string {
  return valido(v) ? `${AREA.format(v)} m²` : ND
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

// Meio-par ("halfEven") arredonda o empate exato como o format do Python:
// 130,25 -> "130,2". O Intl enxerga o decimal curto (5.12345) e o trata como
// empate; o Python usa o valor binario exato (5.1235). Por isso o Intl recebe os
// digitos exatos do double (toPrecision(21)), e o resultado bate com o Python.
const meioPar = (casas: number) => {
  const f = new Intl.NumberFormat("pt-BR", {
    minimumFractionDigits: casas, maximumFractionDigits: casas, roundingMode: "halfEven",
  } as Intl.NumberFormatOptions)
  return (v: number) => f.format(v.toPrecision(21) as unknown as number)
}
const CAMBIO = meioPar(4)
const MILHARES = meioPar(1)
const CASAS = new Map<number, (v: number) => string>()

/** Cambio com quatro casas: "R$ 5,1234". */
export function cambio(v: number | null | undefined): string {
  return valido(v) ? `R$ ${CAMBIO(v)}` : ND
}

/** Pontos de indice em milhares, uma casa: 130250 -> "130,2k". */
export function milhares(v: number | null | undefined): string {
  return valido(v) ? `${MILHARES(v / 1000)}k` : ND
}

/** Numero com `casas` decimais fixas, meio-par: (3, 2) -> "3,00". */
export function casasFixas(v: number | null | undefined, casas: number): string {
  if (!valido(v)) return ND
  let f = CASAS.get(casas)
  if (!f) {
    f = meioPar(casas)
    CASAS.set(casas, f)
  }
  return f(v)
}

/** Percentual (0 a 100) sempre com uma casa: "30,0%". */
export function percentualFixo(v: number | null | undefined): string {
  return valido(v) ? `${casasFixas(v, 1)}%` : ND
}
