import type { ParamsCartao } from "./api"

/** Teto do texto na API (acima disso ela recusa com 422). */
const TAMANHO_MAX = 200
/** Chaves da URL dos filtros da aba (prefixo `c_`): a única lista, usada para ler, desenhar e limpar os filtros. */
export const FILTRO_CARTAO = {
  ano: "c_ano", mes: "c_mes", final: "c_final", categoria: "c_cat", tipo: "c_tipo",
  busca: "c_busca", parceladas: "c_parc", minimo: "c_min",
} as const
export const CHAVES_FILTROS_CARTAO: string[] = Object.values(FILTRO_CARTAO)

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
  return {
    ref_ano: ano,
    ref_mes: mes,
    ano: lerPeriodo(p.get(FILTRO_CARTAO.ano), 2000, 2100),
    mes: lerPeriodo(p.get(FILTRO_CARTAO.mes), 1, 12),
    final: p.get(FILTRO_CARTAO.final)?.slice(0, TAMANHO_MAX) ?? undefined,
    categoria: p.get(FILTRO_CARTAO.categoria)?.slice(0, TAMANHO_MAX) ?? undefined,
    tipo: p.get(FILTRO_CARTAO.tipo) ?? undefined, // a API trata tipo desconhecido como "Todos"
    texto: p.get(FILTRO_CARTAO.busca)?.slice(0, TAMANHO_MAX) ?? undefined,
    parceladas: p.get(FILTRO_CARTAO.parceladas) === "1",
    valor_minimo: lerPositivo(p.get(FILTRO_CARTAO.minimo)),
  }
}
