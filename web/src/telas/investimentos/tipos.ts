import type { Tom } from "@/types"

// Espelha api/investimentos_payload.py. Só números e textos crus: sem regra financeira no front.
export type FormatoKpi = "moeda" | "moeda_sinal" | "percentual" | "inteiro"
export interface KpiInvest { id: string; titulo: string; valor: number | null; formato: FormatoKpi; detalhe: string; tom: Tom }
export interface Selo { rotulo: string; tom: Tom | null }
export interface AbaInvest { id: string; rotulo: string; disponivel: boolean }
export interface BaseInvest {
  meta: { referencia: string | null; cotacoes: string; fonte_rotulo: string; fonte_tom: Tom }
  selos: Selo[]; abas: AbaInvest[]; avisos: string[]
}
export interface ItemEstado { tipo: "positivo" | "info" | "alerta" | "negativo"; titulo: string; texto: string }
export interface PontoSnapshot { rotulo: string; mercado: number; investido: number | null; proventos: number | null }
export interface PontoFluxo { rotulo: string; valor: number }
export type Evolucao =
  | { tipo: "snapshots"; nota: string; serie: PontoSnapshot[] }
  | { tipo: "fluxo"; nota: string; serie: PontoFluxo[] }
  | { tipo: "vazio"; nota: string; serie: [] }
export interface Acao { tag: string; titulo: string; texto: string; tom: Tom }
export interface DashboardInvest {
  kpis: KpiInvest[]
  estado: { itens: ItemEstado[]; aviso: string | null }
  evolucao: Evolucao
  radar: { eixos: { rotulo: string; nota: number }[]; legenda: string }
  acoes: Acao[]
  distribuicao: { nome: string; valor: number; cor: string | null }[]
  nota: string
  avisos: string[]
}
