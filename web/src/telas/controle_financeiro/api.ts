import { buscarJson } from "@/lib/api"
import type { Analises, Base, Dashboard } from "./tipos"

const RAIZ = "/api/controle-financeiro"

export const buscarBase = () => buscarJson<Base>(`${RAIZ}/base`)
export const buscarDashboard = (ano: number, mes: number) =>
  buscarJson<Dashboard>(`${RAIZ}/dashboard?ano=${ano}&mes=${mes}`)

/** Anos opcionais: ausentes, a API escolhe o padrão de cada seção. */
export function buscarAnalises(ano: number, mes: number, anoCategorias?: number, anoCartao?: number) {
  const params = new URLSearchParams({ ano: String(ano), mes: String(mes) })
  if (anoCategorias !== undefined) params.set("ano_categorias", String(anoCategorias))
  if (anoCartao !== undefined) params.set("ano_cartao", String(anoCartao))
  return buscarJson<Analises>(`${RAIZ}/analises?${params.toString()}`)
}
