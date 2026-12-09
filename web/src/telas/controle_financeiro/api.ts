import { buscarJson } from "@/lib/api"
import type { Base, Dashboard } from "./tipos"

const RAIZ = "/api/controle-financeiro"

export const buscarBase = () => buscarJson<Base>(`${RAIZ}/base`)
export const buscarDashboard = (ano: number, mes: number) =>
  buscarJson<Dashboard>(`${RAIZ}/dashboard?ano=${ano}&mes=${mes}`)
