import type { Imovel, Numero, Pagos } from "@/telas/investimentos/imoveis/tipos"

/** Uma parcela aberta no que ela pagou. `outros` nulo é valor que falta, nunca zero. */
export interface Parcela { em: string; amortizacao: number; juros: number; outros: number | null; pago: number }
export interface AnoDoContrato { ano: number; juros: number; amortizacao: number; previsto: boolean }

export interface Casa extends Pick<Imovel, "id" | "nome" | "tipo" | "area_m2" | "compra" | "custo" | "custo_partes" | "destino"> {
  saldo: Numero
  restantes: Numero & { fim: string | null; pagas: number | null; total: number | null }
  abatido: Numero & { pct: number | null }
  financiado: Numero
  /** O saldo depois de cada parcela do contrato, até o fim. */
  saldos: { em: string; valor: number; previsto: boolean }[]
  /** As últimas doze. */
  parcelas: Parcela[]
  aviso_parcelas: string
  ja_feito: { abatido: number; juros: number; correcao: number; aviso: string } | null
  por_ano: AnoDoContrato[]
  pagos: Pagos
  valor: Numero
  /** Uma por ponta da faixa de valor. Vazia sem avaliação ou sem saldo. */
  partes: { valor: number; divida: number; sua: number }[]
  lembretes: string[]
}
export interface CasaFinanciada { aviso: string; avisos: string[]; casas: Casa[] }
