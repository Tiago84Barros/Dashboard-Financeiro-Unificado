import type { ParamsCartao } from "./api"

/** Teto do texto na API (acima disso ela recusa com 422). */
const TAMANHO_MAX = 200
/** Tipos que a API aceita (outro valor é 422): o mesmo conjunto de `core.cartao_credito.TIPOS_LANCAMENTO`. */
export const TIPOS_CARTAO = ["Todos", "compra", "tarifa", "estorno", "pagamento", "ajuste"]

function lerInteiro(bruto: string | null, min: number, max: number): number | undefined {
  if (bruto === null || !/^\d{1,4}$/.test(bruto)) return undefined
  const n = Number(bruto)
  return n >= min && n <= max ? n : undefined
}

/** Ano ou mês da URL: "todos", inteiro na faixa aceita ou nada (vale o padrão da API). */
function lerPeriodo(bruto: string | null, min: number, max: number): number | "todos" | undefined {
  return bruto === "todos" ? "todos" : lerInteiro(bruto, min, max)
}

function lerPositivo(bruto: string | null): number | undefined {
  if (bruto === null) return undefined
  const n = Number(bruto)
  return Number.isFinite(n) && n > 0 ? n : undefined
}

/** O que o usuário mudou na URL (prefixo `c_`), no formato da API. O que não veio fica de fora: vale o padrão da API. */
export function paramsCartaoDaUrl(p: URLSearchParams, ano: number, mes: number): ParamsCartao {
  const tipo = p.get("c_tipo")
  return {
    ref_ano: ano,
    ref_mes: mes,
    ano: lerPeriodo(p.get("c_ano"), 2000, 2100),
    mes: lerPeriodo(p.get("c_mes"), 1, 12),
    final: p.get("c_final")?.slice(0, TAMANHO_MAX) ?? undefined,
    categoria: p.get("c_cat")?.slice(0, TAMANHO_MAX) ?? undefined,
    tipo: tipo !== null && TIPOS_CARTAO.includes(tipo) ? tipo : undefined,
    texto: p.get("c_busca")?.slice(0, TAMANHO_MAX) ?? undefined,
    parceladas: p.get("c_parc") === "1",
    valor_minimo: lerPositivo(p.get("c_min")),
  }
}
